"""Bucle principal: lee el reproductor, busca la letra y la manda al LCD."""
from __future__ import annotations

import argparse
import sys
import threading
import time

import requests
from serial.tools import list_ports

from . import __version__, lyrics as lyr
from .display import ConsoleDisplay, Display, SerialDisplay
from .player import PlayerState, Track, create_player

POLL = 0.1  # segundos entre lecturas


class LyricsCache:
    """Descarga las letras en segundo plano para no congelar la pantalla."""

    def __init__(self):
        self._http = requests.Session()
        self._data: dict[tuple, lyr.Lyrics | None | str] = {}
        self._lock = threading.Lock()

    def get(self, track: Track):
        """Devuelve Lyrics, None (no hay letra) o 'loading'."""
        with self._lock:
            if track.key in self._data:
                return self._data[track.key]
            self._data[track.key] = "loading"
        threading.Thread(target=self._load, args=(track,), daemon=True).start()
        return "loading"

    def _load(self, track: Track):
        try:
            result = lyr.fetch(track, self._http)
        except requests.RequestException as e:
            print(f"Error buscando la letra: {e}", file=sys.stderr, flush=True)
            result = "error"
        with self._lock:
            if result == "error":
                del self._data[track.key]  # se reintenta en la proxima lectura
            else:
                self._data[track.key] = result
        if result != "error":
            what = "sin letra" if result is None else ("sincronizada" if result.synced else "sin tiempos")
            print(f"Letra de '{track.artist} - {track.title}': {what}", flush=True)


def render(state: PlayerState | None, lyrics, offset: float) -> tuple[str, str]:
    if state is None:
        return "Spotify no esta", "reproduciendo"
    t = state.track
    if lyrics == "loading":
        return f"♪ {t.title}", "Buscando letra.."
    if not state.playing:
        return f"♪ {t.title}", "|| Pausa"
    if lyrics is None or not (lyrics.synced or lyrics.instrumental):
        return f"♪ {t.title}", t.artist
    if lyrics.instrumental:
        return f"♪ {t.title}", "(instrumental)"

    i = lyrics.index_at(state.position + offset)
    lines = lyrics.lines
    nxt = next((l for l in lines[i + 1:] if l), "") if i + 1 < len(lines) else ""
    if i < 0:
        return f"♪ {t.title}", nxt
    cur = lines[i] or "♪"
    return cur, nxt


def run(player_name: str, display: Display, offset: float) -> None:
    player = create_player(player_name)
    cache = LyricsCache()
    last_key = None
    print("Leyendo Spotify... (Ctrl+C para salir)", flush=True)
    try:
        while True:
            try:
                state = player.poll()
            except Exception as e:  # el reproductor puede cerrarse en cualquier momento
                print(f"Error leyendo el reproductor: {e}", file=sys.stderr, flush=True)
                state = None
            lyrics = cache.get(state.track) if state else None
            if state and state.track.key != last_key:
                last_key = state.track.key
                print(f"Sonando: {state.track.artist} - {state.track.title}", flush=True)
            display.show(*render(state, lyrics, offset))
            time.sleep(POLL)
    except KeyboardInterrupt:
        pass
    finally:
        display.close()
        player.close()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="lcd-lyrics",
        description="Muestra la letra de lo que suena en Spotify en un LCD 16x2 conectado a un Arduino.",
    )
    ap.add_argument("-p", "--port", help="puerto serie del Arduino (COM3, /dev/ttyUSB0...). Por defecto se detecta")
    ap.add_argument("-o", "--offset", type=float, default=0.0,
                    help="adelanta (+) o atrasa (-) la letra, en segundos. Ej: --offset 0.5")
    ap.add_argument("--player", default="spotify",
                    help="reproductor a leer (por defecto spotify)")
    ap.add_argument("--no-lcd", action="store_true", help="mostrar en la consola en vez de en el LCD")
    ap.add_argument("--list-ports", action="store_true", help="listar puertos serie y salir")
    ap.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)

    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    if args.list_ports:
        for p in list_ports.comports():
            print(f"{p.device}\t{p.description}")
        return

    display = ConsoleDisplay() if args.no_lcd else SerialDisplay(args.port)
    run(args.player, display, args.offset)


if __name__ == "__main__":
    main()
