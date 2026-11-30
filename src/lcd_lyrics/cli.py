"""Bucle principal: lee el reproductor, busca la letra, atiende el teclado y lo manda al LCD."""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time

import requests
from serial.tools import list_ports

from . import __version__, autostart, lyrics as lyr
from .display import ConsoleDisplay, Display, SerialDisplay
from .layout import center, fmt_time, paginate, progress_bar
from .player import PlayerState, Track, create_player

POLL = 0.1         # segundos entre lecturas con Spotify abierto
IDLE_POLL = 2.0    # segundos entre lecturas con Spotify cerrado
IDLE_AFTER = 5.0   # segundos sin Spotify antes de apagar el LCD
LOCK_PORT = 47821  # puerto local usado solo para evitar dos copias a la vez
LAST_PAGE_SECONDS = 3.0  # duracion por pagina en la ultima linea de la cancion
TOAST_SECONDS = 1.5      # cuanto se ven los avisos al pulsar una tecla
OFFSET_STEP = 0.25

# Modos de pantalla: nombre interno -> nombre que se ve en el LCD
MODES = {
    "una": "Letra",
    "dos": "Letra + sigte.",
    "info": "Cancion/artista",
    "progreso": "Progreso",
}

# Teclado 4x4:   1 2 3 A  /  4 5 6 B  /  7 8 9 C  /  * 0 # D
KEYMAP = {
    "1": ("mode", "una"),
    "2": ("mode", "dos"),
    "3": ("mode", "info"),
    "A": ("mode", "progreso"),
    "4": ("player", "previous"),
    "5": ("player", "toggle"),
    "6": ("player", "next"),
    "7": ("offset", -OFFSET_STEP),
    "8": ("offset", 0),
    "9": ("offset", +OFFSET_STEP),
    "B": ("light", None),
    "0": ("status", None),
    # Volumen solo de Spotify: C/D de a poco, # y * de a mucho
    "C": ("volume", +0.05),
    "D": ("volume", -0.05),
    "#": ("volume", +0.20),
    "*": ("volume", -0.20),
}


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


def single_instance_running() -> bool:
    s = single_instance()
    if s is None:
        return True
    s.close()
    return False


# ------------------------------------------------------------ ajustes ---
def _settings_path():
    return autostart.data_dir() / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(**values) -> None:
    data = load_settings()
    data.update(values)
    try:
        _settings_path().write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------- letras ---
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


# ------------------------------------------------------------ pantalla ---
def render(state: PlayerState | None, lyrics, offset: float, mode: str = "una") -> tuple[str, str]:
    if state is None:
        return "Spotify no esta", "reproduciendo"
    t = state.track

    if mode == "info":
        return t.title, ("|| " if not state.playing else "") + t.artist
    if mode == "progreso":
        icon = ">" if state.playing else "||"
        total = f" / {fmt_time(t.duration)}" if t.duration else ""
        frac = state.position / t.duration if t.duration else 0
        return center(f"{icon} {fmt_time(state.position)}{total}"), progress_bar(frac)

    # Modos de letra
    if lyrics == "loading":
        return f"♪ {t.title}", "Buscando letra.."
    if not state.playing:
        return f"♪ {t.title}", "|| Pausa"
    if lyrics is None or not (lyrics.synced or lyrics.instrumental):
        return f"♪ {t.title}", t.artist
    if lyrics.instrumental:
        return f"♪ {t.title}", "(instrumental)"

    pos = state.position + offset
    i = lyrics.index_at(pos)
    lines = lyrics.lines

    if mode == "dos":
        nxt = next((l for l in lines[i + 1:] if l), "") if i + 1 < len(lines) else ""
        if i < 0:
            return f"♪ {t.title}", nxt
        return lines[i] or "♪", nxt

    # mode "una": solo la linea actual, ajustada a las dos filas
    if i < 0:
        return f"♪ {t.title}", t.artist
    if not lines[i]:
        return center("♪"), ""
    pages = paginate(lines[i])
    if len(pages) == 1:
        return pages[0]
    start = lyrics.times[i]
    end = lyrics.times[i + 1] if i + 1 < len(lyrics.times) else start + LAST_PAGE_SECONDS * len(pages)
    # Cada pagina dura lo proporcional a su cantidad de letras
    weights = [len(a) + len(b) for a, b in pages]
    elapsed = (pos - start) / max(end - start, 0.1) * sum(weights)
    for page, w in zip(pages, weights):
        if elapsed < w:
            return page
        elapsed -= w
    return pages[-1]


# ------------------------------------------------------------- teclado ---
class Controller:
    """Lo que hace cada tecla. Devuelve un aviso corto para mostrar en el LCD."""

    def __init__(self, player, display: Display, mode: str, offset: float, base_offset: float):
        self.player = player
        self.display = display
        self.mode = mode
        self.offset = offset
        self.base_offset = base_offset
        self.light = True

    def handle(self, key: str) -> tuple[str, str] | None:
        action = KEYMAP.get(key)
        if action is None:
            return None
        kind, arg = action
        if kind == "mode":
            self.mode = arg
            save_settings(mode=arg)
            return center("Modo:"), center(MODES[arg])
        if kind == "player":
            ok = self.player.command(arg)
            label = {"previous": "<< Anterior", "toggle": "Play / Pausa", "next": "Siguiente >>"}[arg]
            return center(label), ("" if ok else center("(sin respuesta)"))
        if kind == "offset":
            self.offset = self.base_offset if arg == 0 else round(self.offset + arg, 2)
            save_settings(offset=self.offset)
            title = "Ajuste quitado" if arg == 0 else ("Letra antes" if arg > 0 else "Letra despues")
            return center(title), center(f"{self.offset:+.2f} s")
        if kind == "light":
            self.light = not self.light
            self.display.backlight(self.light)
            return (center("Luz encendida"), "") if self.light else None
        if kind == "volume":
            vol = self.player.change_volume(arg)
            if vol is None:
                return center("Volumen:"), center("no disponible")
            return center(f"Vol Spotify {round(vol * 100)}%"), progress_bar(vol)
        if kind == "status":
            return center(MODES[self.mode]), center(f"ajuste {self.offset:+.2f} s")
        return None


def run(player_name: str, display: Display, offset: float, mode: str = "una",
        base_offset: float | None = None) -> None:
    player = create_player(player_name)
    cache = LyricsCache()
    ctrl = Controller(player, display, mode, offset, offset if base_offset is None else base_offset)
    toast: tuple[str, str] | None = None
    toast_until = 0.0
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

            for key in display.read_keys():
                try:
                    msg = ctrl.handle(key)
                except Exception as e:
                    print(f"Error con la tecla {key}: {e}", file=sys.stderr, flush=True)
                    msg = None
                if msg:
                    toast, toast_until = msg, now + TOAST_SECONDS

            lyrics = cache.get(state.track)
            if state.track.key != last_key:
                last_key = state.track.key
                print(f"Sonando: {state.track.artist} - {state.track.title}", flush=True)
            if toast and now < toast_until:
                display.show(*toast)
            else:
                display.show(*render(state, lyrics, ctrl.offset, ctrl.mode))
            time.sleep(POLL)
    except KeyboardInterrupt:
        pass
    finally:
        display.close()
        player.close()


def calibrate_keypad(port: str | None) -> None:
    disp = SerialDisplay(port)
    if not disp.connect():
        sys.exit(1)
    print("Mira el LCD y pulsa las teclas que te pide: 1, 2, 3, A, 4, 7 y *")
    print("(tienes 30 segundos para cada tecla)")
    result = disp.calibrate()
    disp.close()
    if result and result.startswith("KEYPAD OK"):
        print(f"Teclado calibrado: {result[len('KEYPAD OK '):]}")
        print("Queda guardado en el Arduino; no hace falta repetirlo.")
    else:
        print(f"La calibracion fallo ({result or 'sin respuesta'}). Prueba otra vez.", file=sys.stderr)
        sys.exit(1)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="lcd-lyrics",
        description="Muestra la letra de lo que suena en Spotify en un LCD 16x2 conectado a un Arduino.",
        epilog="Teclado 4x4: 1 letra, 2 letra + siguiente, 3 cancion/artista, A progreso, "
               "4/5/6 anterior/play-pausa/siguiente, 7/9 atrasar/adelantar letra, 8 quitar ajuste, "
               "B luz, 0 ver modo, C/D volumen de Spotify +/-5%%, #/* volumen +/-20%%.",
    )
    ap.add_argument("-p", "--port", help="puerto serie del Arduino (COM3, /dev/ttyUSB0...). Por defecto se detecta")
    ap.add_argument("-o", "--offset", type=float, default=None,
                    help="adelanta (+) o atrasa (-) la letra, en segundos. Ej: --offset 0.5")
    ap.add_argument("-m", "--mode", choices=list(MODES), default=None,
                    help="modo de pantalla al arrancar (por defecto el ultimo elegido con el teclado)")
    ap.add_argument("--player", default="spotify",
                    help="reproductor a leer (por defecto spotify)")
    ap.add_argument("--no-lcd", action="store_true",
                    help="mostrar en la consola en vez de en el LCD (en Windows, el teclado del PC hace de 4x4)")
    ap.add_argument("--calibrar-teclado", action="store_true",
                    help="averiguar a que pines esta conectado el teclado 4x4 y guardarlo en el Arduino")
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
        if args.offset is not None:
            extra += ["--offset", str(args.offset)]
        if args.mode:
            extra += ["--mode", args.mode]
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

    if args.calibrar_teclado:
        calibrate_keypad(args.port)
        return

    saved = load_settings()
    mode = args.mode or saved.get("mode", "una")
    if mode not in MODES:
        mode = "una"
    base_offset = args.offset if args.offset is not None else 0.0
    offset = args.offset if args.offset is not None else float(saved.get("offset", 0.0))

    display = ConsoleDisplay() if args.no_lcd else SerialDisplay(args.port)
    run(args.player, display, offset, mode, base_offset)


if __name__ == "__main__":
    main()
