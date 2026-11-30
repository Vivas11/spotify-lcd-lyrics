"""Icono en la bandeja del sistema (junto al reloj) para manejar el programa
cuando corre en segundo plano. Las ordenes se mandan al bucle principal por una cola."""
from __future__ import annotations

import os
import subprocess
import sys
import threading

from . import autostart


def _icon_image():
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 12, 62, 52), radius=6, fill=(30, 41, 59, 255))     # cuerpo
    d.rectangle((8, 18, 56, 46), fill=(132, 204, 22, 255))                     # pantalla
    for y in (23, 35):                                                         # dos filas de "pixeles"
        for x in range(11, 54, 6):
            d.rectangle((x, y, x + 3, y + 6), fill=(54, 83, 20, 255))
    return img


class Tray:
    def __init__(self, app):
        """`app` tiene: queue (ordenes) y, para mostrar: song, mode, light, karaoke,
        script, paused, log_path y modes = [(tecla, modo, nombre), ...]."""
        self.app = app
        self.icon = None

    def start(self) -> bool:
        try:
            import pystray
        except Exception as e:  # sin bandeja (p. ej. Linux sin entorno grafico)
            print(f"Sin icono en la bandeja: {e}", file=sys.stderr, flush=True)
            return False

        a = self.app
        post = a.queue.put
        M = pystray.MenuItem

        def mode_item(key, mode, label):
            return M(label, lambda: post(("key", key)), checked=lambda _: a.mode == mode, radio=True)

        def toggle_autostart(_icon, _item):
            try:
                if autostart.is_installed():
                    autostart.uninstall()
                else:
                    autostart.install([], start_now=False)
            except Exception as e:
                print(f"No se pudo cambiar el arranque automatico: {e}", file=sys.stderr, flush=True)

        def open_log():
            path = a.log_path
            if not path or not os.path.exists(path):
                return
            if sys.platform == "win32":
                os.startfile(path)  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", path])

        menu = pystray.Menu(
            M(lambda _: a.song or "Spotify cerrado", None, enabled=False),
            pystray.Menu.SEPARATOR,
            M("Modo", pystray.Menu(*[mode_item(*m) for m in a.modes])),
            M("Anterior", lambda: post(("key", "4"))),
            M("Play / Pausa", lambda: post(("key", "5"))),
            M("Siguiente", lambda: post(("key", "6"))),
            pystray.Menu.SEPARATOR,
            M("Karaoke (subrayar la palabra)", lambda: post(("toggle", "karaoke")), checked=lambda _: a.karaoke),
            M("Japones en romaji", lambda: post(("toggle", "script")), checked=lambda _: a.script == "romaji"),
            M("Luz del LCD", lambda: post(("key", "B")), checked=lambda _: a.light),
            M("Pausar (liberar el puerto)", lambda: post(("toggle", "pause")), checked=lambda _: a.paused),
            pystray.Menu.SEPARATOR,
            M("Arrancar al iniciar sesion", toggle_autostart, checked=lambda _: autostart.is_installed()),
            M("Ver registro", open_log, enabled=lambda _: bool(a.log_path)),
            M("Salir", lambda: post(("quit", None))),
        )
        self.icon = pystray.Icon("spotify-lcd-lyrics", _icon_image(), "Spotify LCD Lyrics", menu)
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _run(self):
        try:
            self.icon.run()
        except Exception as e:
            print(f"El icono de la bandeja fallo: {e}", file=sys.stderr, flush=True)

    def refresh(self, title: str) -> None:
        if self.icon is not None:
            try:
                self.icon.title = title[:120]
                self.icon.update_menu()
            except Exception:
                pass

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass
