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

# VID de USB de placas Arduino y adaptadores serie habituales (CH340, FTDI, CP210x)
_KNOWN_VIDS = {0x2341, 0x2A03, 0x1A86, 0x0403, 0x10C4}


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
    def show(self, top: str, bottom: str) -> None:
        raise NotImplementedError

    def read_keys(self) -> list[str]:
        """Teclas pulsadas desde la ultima llamada."""
        return []

    def backlight(self, on: bool) -> None:
        pass

    def sleep(self) -> None:
        """Spotify se cerro: apagar la pantalla y soltar el puerto."""

    def close(self) -> None:
        pass


class ConsoleDisplay(Display):
    """Muestra la pantalla en la consola. En Windows, las teclas del teclado del PC
    hacen de teclado 4x4 (0-9, A-D, * y #)."""

    def __init__(self):
        self._last = None

    def show(self, top: str, bottom: str) -> None:
        if (top, bottom) == self._last:
            return
        self._last = (top, bottom)
        t, b = to_lcd(top).translate(_TO_CONSOLE), to_lcd(bottom).translate(_TO_CONSOLE)
        print(f"|{t:<16}|\n|{b:<16}|\n", flush=True)

    def read_keys(self) -> list[str]:
        if sys.platform != "win32":
            return []
        import msvcrt

        keys = []
        while msvcrt.kbhit():
            k = msvcrt.getwch().upper()
            if k in "0123456789ABCD*#":
                keys.append(k)
        return keys

    def backlight(self, on: bool) -> None:
        print(f"(luz {'encendida' if on else 'apagada'})\n", flush=True)

    def sleep(self) -> None:
        if self._last != "sleep":
            self._last = "sleep"
            print("(Spotify cerrado: pantalla apagada)\n", flush=True)


class SerialDisplay(Display):
    def __init__(self, port: str | None):
        self._port_arg = port
        self._ser: serial.Serial | None = None
        self._rows: list[str | None] = [None, None]
        self._retry_at = 0.0
        self._warned = False
        self._light = True
        self._inbuf = b""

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

    def show(self, top: str, bottom: str) -> None:
        for i, text in enumerate((to_lcd(top), to_lcd(bottom))):
            if self._rows[i] != text:
                if not self._write(str(i).encode() + encode_lcd(text) + b"\n"):
                    return
                self._rows[i] = text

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

    def read_keys(self) -> list[str]:
        keys = []
        for line in self.read_lines():
            if len(line) == 2 and line[0] == "K":
                keys.append(line[1])
            elif line.startswith("KEYPAD"):
                print(line, flush=True)
        return keys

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

    def sleep(self) -> None:
        if not self._ser:
            return
        try:
            self._ser.write(b"0Spotify cerrado\n1\nL0\n")
            self._ser.flush()
        except (serial.SerialException, OSError):
            pass
        print("Spotify cerrado: LCD apagado y puerto liberado", flush=True)
        self.close()

    def close(self) -> None:
        if self._ser:
            try:
                self._ser.close()
            finally:
                self._ser = None
