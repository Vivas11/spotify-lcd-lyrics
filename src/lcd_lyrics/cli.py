"""Bucle principal: lee el reproductor, busca la letra y la manda al LCD."""
from __future__ import annotations

import argparse
import sys
import threading
import time

import requests
from serial.tools import list_ports

from . import __version__, autostart, lyrics as lyr
from .display import ConsoleDisplay, Display, SerialDisplay
from .player import PlayerState, Track, create_player

POLL = 0.1        # segundos entre lecturas con Spotify abierto
IDLE_POLL = 2.0   # segundos entre lecturas con Spotify cerrado
IDLE_AFTER = 5.0  # segundos sin Spotify antes de apagar el LCD
LOCK_PORT = 47821  # puerto local usado solo para evitar dos copias a la vez


def single_instance():
    """Devuelve un socket que hay que mantener vivo, o None si ya hay otra copia."""
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        s.close()
        return None
    return s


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
    last_seen = None  # ultima vez que Spotify estaba abierto
    print("Esperando a Spotify... (Ctrl+C para salir)", flush=True)
    try:
        while True:
            try:
                state = player.poll()
            except Exception as e:  # el reproductor puede cerrarse en cualquier momento
                print(f"Error leyendo el reproductor: {e}", file=sys.stderr, flush=True)
                state = None
            now = time.monotonic()
            if state is None:
                # Sin Spotify no se toca el puerto; si se acaba de cerrar, se apaga el LCD.
                if last_seen is not None and now - last_seen > IDLE_AFTER:
                    display.sleep()
                    last_seen = None
                    last_key = None
                time.sleep(IDLE_POLL if last_seen is None else POLL)
                continue
            last_seen = now
            lyrics = cache.get(state.track)
            if state.track.key != last_key:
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
    ap.add_argument("--autostart", action="store_true",
                    help="arrancar oculto al iniciar sesion (se activa solo al abrir Spotify)")
    ap.add_argument("--no-autostart", action="store_true", help="quitar el arranque automatico")
    ap.add_argument("--log", metavar="ARCHIVO", help="escribir los mensajes en un archivo")
    ap.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)

    if args.log:
        f = open(args.log, "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
    elif sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    if args.list_ports:
        for p in list_ports.comports():
            print(f"{p.device}\t{p.description}")
        return
    if args.no_autostart:
        print(autostart.uninstall())
        return
    if args.autostart:
        extra = []
        if args.port:
            extra += ["--port", args.port]
        if args.offset:
            extra += ["--offset", str(args.offset)]
        if args.player != "spotify":
            extra += ["--player", args.player]
        if single_instance_running():
            print("Ya hay una copia corriendo; se usara el arranque automatico desde el proximo inicio.")
            print(autostart.install(extra, start_now=False))
        else:
            print(autostart.install(extra))
        print(f"Registro de mensajes: {autostart.default_log()}")
        return

    lock = single_instance()
    if lock is None:
        print("lcd-lyrics ya esta corriendo (quizas en segundo plano). Cierra la otra copia primero.",
              file=sys.stderr)
        sys.exit(1)

    display = ConsoleDisplay() if args.no_lcd else SerialDisplay(args.port)
    run(args.player, display, args.offset)


def single_instance_running() -> bool:
    s = single_instance()
    if s is None:
        return True
    s.close()
    return False


if __name__ == "__main__":
    main()
