"""Bucle principal: lee el reproductor, busca la letra, atiende el teclado y lo manda al LCD."""
from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
import time
from datetime import datetime

import requests
from serial.tools import list_ports

from . import __version__, autostart, japanese, lyrics as lyr
from .display import ConsoleDisplay, Display, SerialDisplay
from .layout import center, char_positions, fmt_time, paginate, progress_bar
from .player import PlayerState, Track, create_player

POLL = 0.1         # segundos entre vueltas del bucle
IDLE_AFTER = 5.0   # segundos sin Spotify antes de pasar al reloj
LOCK_PORT = 47821  # puerto local usado solo para evitar dos copias a la vez
TOAST_SECONDS = 1.5      # cuanto se ven los avisos al pulsar una tecla
SONG_TOAST_SECONDS = 3.0  # cuanto se ve el titulo al cambiar de cancion
OFFSET_STEP = 0.25
SEEK_STEP = 10.0

# Modos de pantalla: nombre interno -> nombre que se ve en el LCD
MODES = {
    "una": "Letra",
    "dos": "Letra + sigte.",
    "info": "Cancion/artista",
    "progreso": "Progreso",
}
MODE_KEYS = {"una": "1", "dos": "2", "info": "3", "progreso": "A"}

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
# Manteniendo pulsado (600 ms). Con "repeat", se repite mientras siga pulsada.
HOLDMAP = {
    "4": ("seek", -SEEK_STEP, True),
    "6": ("seek", +SEEK_STEP, True),
    "1": ("script", None, False),
    "2": ("karaoke", None, False),
    "0": ("clock", None, False),
}
# Estas repiten su accion normal si se mantienen pulsadas
REPEAT_KEYS = set("79CD#*")

_DAYS = ["lun", "mar", "mie", "jue", "vie", "sab", "dom"]
_MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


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
    """Busca las letras en segundo plano (primero en el disco) para no congelar la pantalla."""

    def __init__(self, disk: lyr.DiskCache | None = None):
        self._http = requests.Session()
        self._disk = disk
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
        from_disk = self._disk is not None and self._disk.get(track) != "miss"
        try:
            result = lyr.fetch(track, self._http, self._disk)
        except requests.RequestException as e:
            print(f"Error buscando la letra: {e}", file=sys.stderr, flush=True)
            result = "error"
        with self._lock:
            if result == "error":
                del self._data[track.key]  # se reintenta en la proxima lectura
            else:
                self._data[track.key] = result
        if result != "error":
            if result is None:
                what = "sin letra"
            elif not result.synced:
                what = "sin tiempos"
            else:
                what = "sincronizada" + (" por palabra" if result.word_synced else "")
            print(f"Letra de '{track.artist} - {track.title}': {what}"
                  f"{' (guardada)' if from_disk else ''}", flush=True)


# ------------------------------------------------------------ pantalla ---
Screen = tuple  # (fila de arriba, fila de abajo, palabra subrayada (fila, col. inicial, col. final) o None)


def render_clock(now: datetime | None = None) -> Screen:
    now = now or datetime.now()
    date = f"{_DAYS[now.weekday()]} {now.day} {_MONTHS[now.month - 1]} {now.year}"
    return center(now.strftime("%H:%M:%S")), center(date), None


def render(state: PlayerState | None, lyrics, offset: float, mode: str = "una",
           karaoke: bool = True) -> Screen:
    if state is None:
        return render_clock()
    t = state.track

    if mode == "info":
        return t.title, ("|| " if not state.playing else "") + t.artist, None
    if mode == "progreso":
        icon = ">" if state.playing else "||"
        total = f" / {fmt_time(t.duration)}" if t.duration else ""
        frac = state.position / t.duration if t.duration else 0
        return center(f"{icon} {fmt_time(state.position)}{total}"), progress_bar(frac), None

    # Modos de letra
    if lyrics == "loading":
        return f"♪ {t.title}", "Buscando letra..", None
    if not state.playing:
        return f"♪ {t.title}", "|| Pausa", None
    if lyrics is None or not (lyrics.synced or lyrics.instrumental):
        return f"♪ {t.title}", t.artist, None
    if lyrics.instrumental:
        return f"♪ {t.title}", "(instrumental)", None

    pos = state.position + offset
    i = lyrics.index_at(pos)
    lines = lyrics.lines

    if mode == "dos":
        nxt = next((l for l in lines[i + 1:] if l), "") if i + 1 < len(lines) else ""
        if i < 0:
            return f"♪ {t.title}", nxt, None
        return lines[i] or "♪", nxt, None

    # mode "una": solo la linea actual, ajustada a las dos filas
    if i < 0:
        return f"♪ {t.title}", t.artist, None
    if not lines[i]:
        return center("♪"), "", None
    pages = paginate(lines[i])
    positions = char_positions(pages)
    if not positions:
        return pages[0][0], pages[0][1], None
    # Que parte de la linea ya se canto: elige la pagina y la palabra a subrayar
    done = lyrics.progress(i, pos)
    k = min(int(done * len(positions)), len(positions) - 1)
    page, row, col = positions[k]
    top, bottom = pages[page]
    mark = None
    if karaoke and done < 1.0:
        text = (top, bottom)[row]
        start, end = col, col
        while start > 0 and text[start - 1] != " ":
            start -= 1
        while end < len(text) and text[end] != " ":
            end += 1
        mark = (row, start, end)
    return top, bottom, mark


# ------------------------------------------------------------- teclado ---
class Controller:
    """Lo que hace cada tecla. Devuelve un aviso corto para mostrar en el LCD."""

    def __init__(self, player, display: Display, mode: str, offset: float, base_offset: float,
                 karaoke: bool = True):
        self.player = player
        self.display = display
        self.mode = mode
        self.offset = offset
        self.base_offset = base_offset
        self.light = True
        self.karaoke = karaoke
        self._held: set[str] = set()

    # --- eventos del teclado: P (pulsada), H (sigue pulsada), R (soltada) ---
    def event(self, kind: str, key: str):
        if kind == "P":
            self._held.discard(key)
            if key in HOLDMAP:
                return None  # se decide al soltar o al mantener
            return self.handle(key)
        if kind == "H":
            first = key not in self._held
            self._held.add(key)
            if key in HOLDMAP:
                _, _, repeat = HOLDMAP[key]
                return self.hold(key) if (first or repeat) else None
            if key in REPEAT_KEYS:
                return self.handle(key)
            return None
        if kind == "R":
            was_held = key in self._held
            self._held.discard(key)
            if key in HOLDMAP and not was_held:
                return self.handle(key)
        return None

    def handle(self, key: str):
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
            return self.toggle_light()
        if kind == "volume":
            vol = self.player.change_volume(arg)
            if vol is None:
                return center("Volumen:"), center("no disponible")
            return center(f"Vol Spotify {round(vol * 100)}%"), progress_bar(vol)
        if kind == "status":
            extra = "karaoke" if self.karaoke else "sin karaoke"
            return center(MODES[self.mode]), center(f"{self.offset:+.2f}s {extra}")
        return None

    def hold(self, key: str):
        kind, arg, _ = HOLDMAP[key]
        if kind == "seek":
            ok = self.player.seek(arg)
            label = f"{'>>' if arg > 0 else '<<'} {abs(arg):.0f} s"
            return center(label), ("" if ok else center("(sin respuesta)"))
        if kind == "script":
            return self.toggle_script()
        if kind == "karaoke":
            return self.toggle_karaoke()
        if kind == "clock":
            top, bottom, _ = render_clock()
            return top, bottom
        return None

    def toggle_light(self):
        self.light = not self.light
        self.display.backlight(self.light)
        return (center("Luz encendida"), "") if self.light else None

    def toggle_karaoke(self):
        self.karaoke = not self.karaoke
        save_settings(karaoke=self.karaoke)
        return center("Karaoke"), center("activado" if self.karaoke else "desactivado")

    def toggle_script(self):
        new = "romaji" if japanese.MODE == "katakana" else "katakana"
        japanese.set_mode(new)
        save_settings(script=new)
        return center("Japones en:"), center("ﾛｰﾏｼﾞ romaji" if new == "romaji" else "ｶﾀｶﾅ katakana")


# -------------------------------------------------------------- bucle ---
class App:
    """Estado compartido con el icono de la bandeja (que corre en otro hilo)."""

    modes = [(MODE_KEYS[m], m, name) for m, name in MODES.items()]

    def __init__(self, ctrl: Controller, log_path: str | None):
        self.ctrl = ctrl
        self.queue: queue.Queue = queue.Queue()
        self.song = ""
        self.paused = False
        self.quit = False
        self.log_path = log_path

    # lo que lee el menu de la bandeja
    mode = property(lambda self: self.ctrl.mode)
    light = property(lambda self: self.ctrl.light)
    karaoke = property(lambda self: self.ctrl.karaoke)
    script = property(lambda self: japanese.MODE)


def run(player_name: str, display: Display, offset: float, mode: str = "una",
        base_offset: float | None = None, karaoke: bool = True, tray: bool = False,
        log_path: str | None = None, disk_cache: lyr.DiskCache | None = None) -> None:
    player = create_player(player_name)
    cache = LyricsCache(disk_cache)
    ctrl = Controller(player, display, mode, offset, offset if base_offset is None else base_offset,
                      karaoke)
    app = App(ctrl, log_path)
    icon = None
    if tray:
        from .tray import Tray

        icon = Tray(app)
        if not icon.start():
            icon = None

    toast: tuple[str, str] | None = None
    toast_until = 0.0
    last_key = None
    last_seen = None   # ultima vez que Spotify estaba abierto
    last_screen = None
    print("Esperando a Spotify... (Ctrl+C para salir)", flush=True)
    try:
        while not app.quit:
            now = time.monotonic()

            # Ordenes del icono de la bandeja
            while not app.queue.empty():
                kind, arg = app.queue.get_nowait()
                msg = None
                if kind == "quit":
                    app.quit = True
                elif kind == "key":
                    msg = ctrl.handle(arg)
                elif kind == "toggle" and arg == "karaoke":
                    msg = ctrl.toggle_karaoke()
                elif kind == "toggle" and arg == "script":
                    msg = ctrl.toggle_script()
                elif kind == "toggle" and arg == "pause":
                    app.paused = not app.paused
                    if app.paused:
                        display.release("En pausa")
                    else:
                        last_screen = None
                if msg:
                    toast, toast_until = msg, now + TOAST_SECONDS
                if icon:
                    icon.refresh(app.song or "Spotify LCD Lyrics")
            if app.quit:
                break
            if app.paused:
                time.sleep(0.3)
                continue

            try:
                state = player.poll()
            except Exception as e:  # el reproductor puede cerrarse en cualquier momento
                print(f"Error leyendo el reproductor: {e}", file=sys.stderr, flush=True)
                state = None

            for kind, key in display.read_events():
                try:
                    msg = ctrl.event(kind, key)
                except Exception as e:
                    print(f"Error con la tecla {key}: {e}", file=sys.stderr, flush=True)
                    msg = None
                if msg:
                    toast, toast_until = msg, now + TOAST_SECONDS
                    if icon:
                        icon.refresh(app.song or "Spotify LCD Lyrics")

            lyrics = None
            if state is not None:
                last_seen = now
                lyrics = cache.get(state.track)
                if state.track.key != last_key:
                    last_key = state.track.key
                    app.song = f"{state.track.artist} - {state.track.title}"
                    print(f"Sonando: {app.song}", flush=True)
                    # Aviso de cancion nueva (salvo que haya otro aviso en pantalla)
                    if not (toast and now < toast_until):
                        toast = (f"♪ {state.track.title}", state.track.artist)
                        toast_until = now + SONG_TOAST_SECONDS
                    if icon:
                        icon.refresh(app.song)
            elif last_key is not None and (last_seen is None or now - last_seen > IDLE_AFTER):
                last_key = None
                app.song = ""
                toast = None  # el aviso de la cancion ya no tiene sentido
                print("Spotify cerrado: se muestra el reloj", flush=True)
                if icon:
                    icon.refresh("Spotify LCD Lyrics")

            if toast and now < toast_until:
                screen = (toast[0], toast[1], None)
            elif state is None and last_seen is not None and now - last_seen <= IDLE_AFTER and last_screen:
                screen = last_screen  # Spotify desaparecio un momento: no parpadear
            else:
                screen = render(state, lyrics, ctrl.offset, ctrl.mode, ctrl.karaoke)
            display.show(*screen)
            last_screen = screen
            time.sleep(POLL)
    except KeyboardInterrupt:
        pass
    finally:
        if icon:
            icon.stop()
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
               "B luz, 0 ver modo, C/D volumen de Spotify +/-5%%, #/* volumen +/-20%%. "
               "Manteniendo pulsado: 4/6 retroceder/avanzar 10 s, 1 katakana/romaji, "
               "2 subrayado karaoke, 0 reloj.",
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
    ap.add_argument("--no-tray", action="store_true", help="no poner el icono en la bandeja del sistema")
    ap.add_argument("--no-cache", action="store_true", help="no guardar las letras en el PC")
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
    japanese.set_mode(saved.get("script", "katakana"))
    disk = None if args.no_cache else lyr.DiskCache(autostart.data_dir() / "lyrics")

    display = ConsoleDisplay() if args.no_lcd else SerialDisplay(args.port)
    run(args.player, display, offset, mode, base_offset, karaoke=bool(saved.get("karaoke", False)),
        tray=not args.no_tray, log_path=args.log, disk_cache=disk)


if __name__ == "__main__":
    main()
