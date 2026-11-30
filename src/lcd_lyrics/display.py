"""Salida a la pantalla: Arduino por puerto serie o consola (--no-lcd)."""
from __future__ import annotations

import sys
import time
import unicodedata

import serial
from serial.tools import list_ports

BAUD = 115200
MAX_TEXT = 96

ENYE, NOTE, ENYE_UPPER = "\x01", "\x02", "\x03"
_MAP = {
    "ñ": ENYE, "Ñ": ENYE_UPPER, "♪": NOTE, "♫": NOTE,
    "¿": "", "¡": "", "‘": "'", "’": "'", "“": '"', "”": '"', "«": '"', "»": '"',
    "–": "-", "—": "-", "…": "...", "\\": "/", "~": "-", "\t": " ",
}

# VID de USB de placas Arduino y adaptadores serie habituales (CH340, FTDI, CP210x)
_KNOWN_VIDS = {0x2341, 0x2A03, 0x1A86, 0x0403, 0x10C4}


def to_lcd(text: str) -> str:
    """Pasa texto Unicode al juego de caracteres del HD44780 (+ caracteres propios)."""
    out = []
    for ch in text:
        if ch in _MAP:
            out.append(_MAP[ch])
            continue
        if 32 <= ord(ch) < 127:
            out.append(ch)
            continue
        base = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
        out.append(base if base else "?")
    return "".join(out).rstrip()[:MAX_TEXT]


def find_port() -> str | None:
    ports = list(list_ports.comports())
    for p in ports:
        if p.vid in _KNOWN_VIDS:
            return p.device
    return ports[0].device if len(ports) == 1 else None


class Display:
    def show(self, top: str, bottom: str) -> None:
        raise NotImplementedError

    def sleep(self) -> None:
        """Spotify se cerro: apagar la pantalla y soltar el puerto."""

    def close(self) -> None:
        pass


class ConsoleDisplay(Display):
    def __init__(self):
        self._last = None

    def show(self, top: str, bottom: str) -> None:
        if (top, bottom) == self._last:
            return
        self._last = (top, bottom)
        back = str.maketrans({ENYE: "ñ", ENYE_UPPER: "Ñ", NOTE: "♪"})
        print(f"|{top.translate(back):<16}|\n|{bottom.translate(back):<16}|\n", flush=True)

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

    def _connect(self) -> bool:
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
            self._warned = False
            print(f"Conectado al Arduino en {port}", flush=True)
            return True
        except (serial.SerialException, OSError) as e:
            if not self._warned:
                print(f"LCD no disponible ({e}); reintentando...", file=sys.stderr, flush=True)
                self._warned = True
            self._retry_at = time.monotonic() + 3
            return False

    def show(self, top: str, bottom: str) -> None:
        if not self._connect():
            return
        try:
            for i, text in enumerate((to_lcd(top), to_lcd(bottom))):
                if self._rows[i] != text:
                    self._ser.write(f"{i}{text}\n".encode("latin-1", "replace"))
                    self._rows[i] = text
        except (serial.SerialException, OSError):
            print("Se perdio la conexion con el Arduino", file=sys.stderr, flush=True)
            self.close()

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
