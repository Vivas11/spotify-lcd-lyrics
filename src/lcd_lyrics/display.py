"""Salida a la pantalla: Arduino por puerto serie o consola (--no-lcd)."""
from __future__ import annotations

import sys
import time
import unicodedata

import serial
from serial.tools import list_ports

from . import japanese

BAUD = 115200
MAX_TEXT = 96

# Caracteres propios del firmware (CGRAM) y el bloque lleno de la ROM del HD44780
ENYE, NOTE, ENYE_UPPER = "\x01", "\x02", "\x03"
BAR_PARTS = "\x04\x05\x06\x07"  # 1/5 .. 4/5 de caracter
BAR_FULL = "\xff"
_LCD_CODES = set(ENYE + NOTE + ENYE_UPPER + BAR_PARTS + BAR_FULL)

_MAP = {
    "ñ": ENYE, "Ñ": ENYE_UPPER, "♪": NOTE, "♫": NOTE, "█": BAR_FULL,
    "¿": "", "¡": "", "‘": "'", "’": "'", "“": '"', "”": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "…": "...", "\\": "/", "~": "-", "\t": " ",
}
_TO_CONSOLE = str.maketrans({ENYE: "ñ", ENYE_UPPER: "Ñ", NOTE: "♪", BAR_FULL: "█",
                             "\x04": "▏", "\x05": "▎", "\x06": "▌", "\x07": "▊"})

# Dibujo de los caracteres propios (igual que en el firmware), 8 filas de 5 bits
_SPECIAL_GLYPHS = {
    ENYE: bytes([0b01110, 0, 0b10110, 0b11001, 0b10001, 0b10001, 0b10001, 0]),
    NOTE: bytes([0b00011, 0b00010, 0b00010, 0b00010, 0b01110, 0b11110, 0b01100, 0]),
    ENYE_UPPER: bytes([0b01110, 0, 0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0]),
    **{BAR_PARTS[n - 1]: bytes([(0b11111 << (5 - n)) & 0b11111] * 8) for n in range(1, 5)},
}
# Lo que tiene cada hueco de la CGRAM al encender el Arduino
_BOOT_CGRAM = [None, *(_SPECIAL_GLYPHS[c] for c in ENYE + NOTE + ENYE_UPPER + BAR_PARTS)]

# VID de USB de placas Arduino y adaptadores serie habituales (CH340, FTDI, CP210x)
_KNOWN_VIDS = {0x2341, 0x2A03, 0x1A86, 0x0403, 0x10C4}

def glyph(ch: str) -> bytes:
    """Dibujo 5x8 de un caracter ya pasado por to_lcd()."""
    if ch in _SPECIAL_GLYPHS:
        return _SPECIAL_GLYPHS[ch]
    from .font_a00 import GLYPHS

    return GLYPHS[encode_lcd(ch)[0]]


def underlined(ch: str) -> bytes:
    g = glyph(ch)
    return g[:7] + bytes([0b11111])


class CharSlots:
    """Reparte los 8 huecos de caracteres propios del LCD entre lo que hace falta
    en cada pantalla: la ñ, la nota, la barra y las letras subrayadas."""

    def __init__(self):
        self.cgram: list[bytes | None] = list(_BOOT_CGRAM)

    def layout(self, rows: list[str], mark=None) -> tuple[list[tuple[int, bytes]], list[bytes]]:
        """Devuelve (huecos a redefinir [(n, dibujo)], bytes de cada fila)."""
        cells = []  # por celda: dibujo propio que necesita (o None) y si es subrayado
        for r, row in enumerate(rows):
            line = []
            for c, ch in enumerate(row):
                if mark and r == mark[0] and mark[1] <= c < mark[2] and ch != " ":
                    line.append((underlined(ch), True))
                elif ch in _SPECIAL_GLYPHS:
                    line.append((_SPECIAL_GLYPHS[ch], False))
                else:
                    line.append((None, False))
            cells.append(line)
        # Primero lo imprescindible (ñ, nota, barra) y luego el subrayado, en orden
        wanted: list[bytes] = []
        for need_ul in (False, True):
            for line in cells:
                for g, ul in line:
                    if g is not None and ul == need_ul and g not in wanted:
                        wanted.append(g)
        slot_of: dict[bytes, int] = {}
        for g in wanted:
            if g in self.cgram:
                slot_of[g] = self.cgram.index(g)
        changes = []
        for g in wanted:
            if g in slot_of:
                continue
            used = set(slot_of.values())
            free = [n for n in range(8) if n not in used]
            if not free:
                break  # no caben mas: el resto de la palabra va sin subrayar
            # mejor un hueco cuyo dibujo ya no se necesita para nada
            n = next((n for n in free if self.cgram[n] not in wanted), free[0])
            self.cgram[n] = g
            slot_of[g] = n
            changes.append((n, g))
        out = []
        for row, line in zip(rows, cells):
            b = bytearray()
            for ch, (g, ul) in zip(row, line):
                if g is not None and g in slot_of:
                    b.append(slot_of[g])
                elif ul:  # subrayado que no cupo: la letra normal
                    b += encode_lcd(ch)
                elif g is not None:  # especial sin hueco (no deberia pasar)
                    b += b"?"
                else:
                    b += encode_lcd(ch)
            out.append(bytes(b))
        return changes, out


def to_lcd(text: str) -> str:
    """Pasa texto Unicode al juego de caracteres del HD44780 (+ caracteres propios).
    El japones queda en katakana de media anchura (U+FF61..U+FF9F); encode_lcd()
    lo convierte a los bytes de la ROM A00."""
    out = []
    for ch in japanese.readings(text):
        if ch in _MAP:
            out.append(_MAP[ch])
        elif 32 <= ord(ch) < 127 or ch in _LCD_CODES or japanese.is_halfwidth_kana(ch):
            out.append(ch)
        elif (kana := japanese.kana_to_half(ch)) is not None:
            out.append(kana)
        else:
            base = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
            base = "".join(_MAP.get(c, c) for c in base)
            out.append(base if base else "?")
    return "".join(out).rstrip()[:MAX_TEXT]


def encode_lcd(text: str) -> bytes:
    """Texto ya pasado por to_lcd() -> bytes para el LCD."""
    out = bytearray()
    for ch in text:
        o = ord(ch)
        if 0xFF61 <= o <= 0xFF9F:  # katakana de media anchura -> 0xA1..0xDF de la ROM
            out.append(o - 0xFF61 + 0xA1)
        elif o < 256:
            out.append(o)
        else:
            out.append(ord("?"))
    return bytes(out)


def find_port() -> str | None:
    ports = list(list_ports.comports())
    for p in ports:
        if p.vid in _KNOWN_VIDS:
            return p.device
    return ports[0].device if len(ports) == 1 else None




class Display:
    def show(self, top: str, bottom: str, mark: tuple[int, int, int] | None = None) -> None:
        """Muestra dos filas. `mark` = (fila, col. inicial, col. final) de la palabra a subrayar."""
        raise NotImplementedError

    def read_events(self) -> list[tuple[str, str]]:
        """Eventos del teclado desde la ultima llamada: ('P'|'H'|'R', tecla)."""
        return []

    def backlight(self, on: bool) -> None:
        pass

    def release(self, message: str = "") -> None:
        """Apagar la pantalla y soltar el puerto (para usar el Arduino IDE)."""

    def close(self) -> None:
        pass


class ConsoleDisplay(Display):
    """Muestra la pantalla en la consola. En Windows, las teclas del teclado del PC
    hacen de teclado 4x4 (0-9, A-D, * y #; en mayuscula = mantener pulsada)."""

    def __init__(self):
        self._last = None

    def show(self, top: str, bottom: str, mark: tuple[int, int, int] | None = None) -> None:
        if (top, bottom, mark) == self._last:
            return
        self._last = (top, bottom, mark)
        rows = [to_lcd(top).translate(_TO_CONSOLE), to_lcd(bottom).translate(_TO_CONSOLE)]
        lines = [f"|{rows[0]:<16}|", f"|{rows[1]:<16}|"]
        if mark:  # la palabra subrayada, marcada debajo de su fila
            lines.insert(mark[0] + 1, " " + " " * mark[1] + "~" * (mark[2] - mark[1]))
        print("\n".join(lines) + "\n", flush=True)

    def read_events(self) -> list[tuple[str, str]]:
        if sys.platform != "win32":
            return []
        import msvcrt

        events = []
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            k = ch.upper()
            if k not in "0123456789ABCD*#":
                continue
            if ch.isupper():  # A-D en mayuscula: como mantener pulsada
                events += [("P", k), ("H", k), ("R", k)]
            else:
                events += [("P", k), ("R", k)]
        return events

    def backlight(self, on: bool) -> None:
        print(f"(luz {'encendida' if on else 'apagada'})\n", flush=True)

    def release(self, message: str = "") -> None:
        if self._last != "off":
            self._last = "off"
            print(f"(pantalla apagada{': ' + message if message else ''})\n", flush=True)


class SerialDisplay(Display):
    def __init__(self, port: str | None):
        self._port_arg = port
        self._ser: serial.Serial | None = None
        self._rows: list[bytes | None] = [None, None]
        self._slots = CharSlots()
        self._retry_at = 0.0
        self._warned = False
        self._light = True
        self._inbuf = b""

    @property
    def connected(self) -> bool:
        return self._ser is not None

    def connect(self) -> bool:
        if self._ser:
            return True
        if time.monotonic() < self._retry_at:
            return False
        port = self._port_arg or find_port()
        try:
            if not port:
                raise serial.SerialException("no se encontro ningun Arduino (usa --port)")
            ser = serial.Serial(port, BAUD, timeout=0.1, write_timeout=1)
            # Abrir el puerto reinicia el Arduino: esperar a que diga READY.
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                if b"READY" in ser.readline():
                    break
            else:
                ser.write(b"?\n")
                time.sleep(0.3)
            ser.reset_input_buffer()
            self._ser = ser
            self._rows = [None, None]
            self._slots = CharSlots()  # el Arduino se reinicio: sus caracteres de fabrica
            self._inbuf = b""
            self._warned = False
            if not self._light:
                ser.write(b"L0\n")
            print(f"Conectado al Arduino en {port}", flush=True)
            return True
        except (serial.SerialException, OSError) as e:
            if not self._warned:
                print(f"LCD no disponible ({e}); reintentando...", file=sys.stderr, flush=True)
                self._warned = True
            self._retry_at = time.monotonic() + 3
            return False

    def _write(self, data: bytes) -> bool:
        if not self.connect():
            return False
        try:
            self._ser.write(data)
            return True
        except (serial.SerialException, OSError):
            print("Se perdio la conexion con el Arduino", file=sys.stderr, flush=True)
            self.close()
            return False

    def show(self, top: str, bottom: str, mark: tuple[int, int, int] | None = None) -> None:
        if not self.connect():
            return
        changes, rows = self._slots.layout([to_lcd(top), to_lcd(bottom)], mark)
        for n, g in changes:  # primero los dibujos nuevos, luego las filas que los usan
            if not self._write(f"G{n}{g.hex()}\n".encode()):
                return
        for i, data in enumerate(rows):
            if self._rows[i] != data:
                if not self._write(str(i).encode() + data + b"\n"):
                    return
                self._rows[i] = data

    def read_lines(self) -> list[str]:
        """Lineas completas que mando el Arduino (sin bloquear)."""
        if not self._ser:
            return []
        try:
            n = self._ser.in_waiting
            if n:
                self._inbuf += self._ser.read(n)
        except (serial.SerialException, OSError):
            self.close()
            return []
        *lines, self._inbuf = self._inbuf.split(b"\n")
        return [l.strip().decode("ascii", "replace") for l in lines if l.strip()]

    def read_events(self) -> list[tuple[str, str]]:
        events = []
        for line in self.read_lines():
            if len(line) == 2 and line[0] in "PHR":
                events.append((line[0], line[1]))
            elif len(line) == 2 and line[0] == "K":  # firmware 0.2 (sin mantener pulsada)
                events += [("P", line[1]), ("R", line[1])]
            elif line.startswith("KEYPAD"):
                print(line, flush=True)
        return events

    def backlight(self, on: bool) -> None:
        self._light = on
        self._write(b"L1\n" if on else b"L0\n")

    def calibrate(self, timeout: float = 240) -> str | None:
        """Lanza la calibracion del teclado y espera el resultado del Arduino."""
        if not self._write(b"C\n"):
            return None
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for line in self.read_lines():
                if line.startswith("KEYPAD"):
                    return line
            time.sleep(0.05)
        return None

    def release(self, message: str = "") -> None:
        if not self._ser:
            return
        try:
            text = encode_lcd(to_lcd(message))
            self._ser.write(b"U-\n0" + text + b"\n1\nL0\n")
            self._ser.flush()
        except (serial.SerialException, OSError):
            pass
        print("LCD apagado y puerto liberado", flush=True)
        self.close()

    def close(self) -> None:
        if self._ser:
            try:
                self._ser.close()
            finally:
                self._ser = None
