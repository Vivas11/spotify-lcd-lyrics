"""Arranque automatico al iniciar sesion (Windows: registro Run, Linux: XDG autostart)."""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

APP = "spotify-lcd-lyrics"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    d = base / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_log() -> Path:
    return data_dir() / "lcd-lyrics.log"


def _command(extra: list[str]) -> list[str]:
    """Comando que arranca el programa en segundo plano (sin ventana)."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        bg = exe.with_name("lcd-lyrics-bg.exe")
        base = [str(bg if sys.platform == "win32" and bg.exists() else exe)]
    else:
        py = Path(sys.executable)
        if sys.platform == "win32":
            pyw = py.with_name("pythonw.exe")
            py = pyw if pyw.exists() else py
        base = [str(py), "-m", "lcd_lyrics"]
    return base + ["--log", str(default_log())] + extra


def install(extra: list[str], start_now: bool = True) -> str:
    cmd = _command(extra)
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, subprocess.list2cmdline(cmd))
        if not start_now:
            return "Registrado en el inicio de Windows."
        # Arrancarlo ya, sin esperar al proximo inicio de sesion
        subprocess.Popen(cmd, close_fds=True,
                         creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        return "Registrado en el inicio de Windows y arrancado en segundo plano."
    d = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{APP}.desktop"
    f.write_text(
        "[Desktop Entry]\nType=Application\nName=Spotify LCD Lyrics\n"
        f"Exec={shlex.join(cmd)}\nX-GNOME-Autostart-enabled=true\nNoDisplay=true\nTerminal=false\n",
        encoding="utf-8",
    )
    if not start_now:
        return f"Creado {f}."
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return f"Creado {f} y arrancado en segundo plano."


def uninstall() -> str:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, APP)
        except FileNotFoundError:
            return "No estaba registrado en el inicio."
        return "Quitado del inicio de Windows (si esta corriendo, cierralo desde el Administrador de tareas)."
    f = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart" / f"{APP}.desktop"
    if f.exists():
        f.unlink()
        return f"Borrado {f} (si esta corriendo: pkill -f lcd-lyrics)."
    return "No estaba registrado en el inicio."


def is_installed() -> bool:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                winreg.QueryValueEx(k, APP)
            return True
        except OSError:
            return False
    f = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart" / f"{APP}.desktop"
    return f.exists()
