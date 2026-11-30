"""Lectura del reproductor: que cancion suena y en que segundo va.

- Windows: Global System Media Transport Controls (lo mismo que usa el panel
  multimedia de Windows). Funciona con la app de escritorio de Spotify.
- Linux: MPRIS por D-Bus (org.mpris.MediaPlayer2.spotify).
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass


@dataclass
class Track:
    title: str
    artist: str
    album: str
    duration: float  # segundos (0 si no se sabe)

    @property
    def key(self) -> tuple[str, str]:
        return (self.artist, self.title)


@dataclass
class PlayerState:
    track: Track
    position: float  # segundos
    playing: bool


COMMANDS = ("toggle", "next", "previous")


class Player:
    def poll(self) -> PlayerState | None:
        raise NotImplementedError

    def command(self, action: str) -> bool:
        """Controla el reproductor: 'toggle' (play/pausa), 'next' o 'previous'."""
        return False

    def close(self) -> None:
        pass


# --------------------------------------------------------------- Windows ---
class WindowsPlayer(Player):
    def __init__(self, name: str = "spotify"):
        import asyncio
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as Manager,
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
        )

        self._name = name.lower()
        self._status_playing = Status.PLAYING
        self._loop = asyncio.new_event_loop()
        self._manager = self._loop.run_until_complete(Manager.request_async())
        self._props_cache: tuple[object, Track] | None = None
        self._props_checked = 0.0

    def _session(self):
        for s in self._manager.get_sessions():
            if self._name in (s.source_app_user_model_id or "").lower():
                return s
        return None

    def _track(self, session) -> Track:
        # Las propiedades (titulo, artista) se piden cada 0,5 s como mucho.
        now = time.monotonic()
        app_id = session.source_app_user_model_id
        if self._props_cache and self._props_cache[0] == app_id and now - self._props_checked < 0.5:
            return self._props_cache[1]
        props = self._loop.run_until_complete(session.try_get_media_properties_async())
        tl = session.get_timeline_properties()
        track = Track(
            title=props.title or "",
            artist=props.artist or "",
            album=props.album_title or "",
            duration=tl.end_time.total_seconds() if tl.end_time else 0.0,
        )
        self._props_cache = (app_id, track)
        self._props_checked = now
        return track

    def poll(self) -> PlayerState | None:
        from datetime import datetime, timezone

        session = self._session()
        if session is None:
            self._props_cache = None
            return None
        track = self._track(session)
        if not track.title:
            return None
        playing = session.get_playback_info().playback_status == self._status_playing
        tl = session.get_timeline_properties()
        pos = tl.position.total_seconds()
        # Windows solo actualiza la posicion cuando cambia algo (play, pausa,
        # salto); entre medias se calcula con el tiempo transcurrido.
        if playing and tl.last_updated_time and tl.last_updated_time.year > 2000:
            elapsed = (datetime.now(timezone.utc) - tl.last_updated_time).total_seconds()
            if 0 <= elapsed < 24 * 3600:
                pos += elapsed
        if track.duration:
            pos = min(pos, track.duration)
        return PlayerState(track, max(pos, 0.0), playing)

    def command(self, action: str) -> bool:
        session = self._session()
        if session is None:
            return False
        call = {
            "toggle": session.try_toggle_play_pause_async,
            "next": session.try_skip_next_async,
            "previous": session.try_skip_previous_async,
        }[action]
        self._props_cache = None  # que se lea enseguida la cancion nueva
        return bool(self._loop.run_until_complete(call()))

    def close(self) -> None:
        self._loop.close()


# ----------------------------------------------------------------- Linux ---
class LinuxPlayer(Player):
    MPRIS = "org.mpris.MediaPlayer2."
    PATH = "/org/mpris/MediaPlayer2"

    def __init__(self, name: str = "spotify"):
        from jeepney.io.blocking import open_dbus_connection

        self._name = name.lower()
        self._conn = open_dbus_connection(bus="SESSION")
        # Algunas versiones de Spotify para Linux siempre dicen Position = 0.
        # En ese caso se lleva un reloj propio desde que empezo la cancion.
        self._clock_key = None
        self._clock_pos = 0.0
        self._clock_t = 0.0
        self._clock_playing = False

    def _call(self, bus_name, interface, method, sig="", body=()):
        from jeepney import DBusAddress, new_method_call
        from jeepney.wrappers import unwrap_msg

        addr = DBusAddress(self.PATH if bus_name != "org.freedesktop.DBus" else "/org/freedesktop/DBus",
                           bus_name=bus_name, interface=interface)
        reply = self._conn.send_and_get_reply(new_method_call(addr, method, sig, body), timeout=2)
        return unwrap_msg(reply)

    def _bus_name(self) -> str | None:
        (names,) = self._call("org.freedesktop.DBus", "org.freedesktop.DBus", "ListNames")
        for n in sorted(names):
            if n.startswith(self.MPRIS) and n[len(self.MPRIS):].lower().startswith(self._name):
                return n
        return None

    def poll(self) -> PlayerState | None:
        from jeepney import DBusErrorResponse

        try:
            bus = self._bus_name()
            if bus is None:
                return None
            (props,) = self._call(bus, "org.freedesktop.DBus.Properties", "GetAll", "s",
                                  ("org.mpris.MediaPlayer2.Player",))
        except (DBusErrorResponse, TimeoutError):
            return None

        def val(d, k, default=None):
            v = d.get(k)
            return v[1] if v is not None else default

        meta = val(props, "Metadata", {}) or {}
        artists = val(meta, "xesam:artist", []) or []
        track = Track(
            title=val(meta, "xesam:title", "") or "",
            artist=", ".join(artists),
            album=val(meta, "xesam:album", "") or "",
            duration=(val(meta, "mpris:length", 0) or 0) / 1e6,
        )
        if not track.title:
            return None
        playing = val(props, "PlaybackStatus", "") == "Playing"
        reported = (val(props, "Position", 0) or 0) / 1e6

        now = time.monotonic()
        if track.key != self._clock_key:
            self._clock_key, self._clock_pos = track.key, reported
        elif self._clock_playing:
            self._clock_pos += now - self._clock_t
        self._clock_t, self._clock_playing = now, playing
        if reported > 0:
            self._clock_pos = reported
        pos = self._clock_pos
        if track.duration:
            pos = min(pos, track.duration)
        return PlayerState(track, max(pos, 0.0), playing)

    def command(self, action: str) -> bool:
        from jeepney import DBusErrorResponse

        method = {"toggle": "PlayPause", "next": "Next", "previous": "Previous"}[action]
        try:
            bus = self._bus_name()
            if bus is None:
                return False
            self._call(bus, "org.mpris.MediaPlayer2.Player", method)
            return True
        except (DBusErrorResponse, TimeoutError):
            return False

    def close(self) -> None:
        self._conn.close()


def create_player(name: str = "spotify") -> Player:
    if sys.platform == "win32":
        return WindowsPlayer(name)
    if sys.platform.startswith("linux"):
        return LinuxPlayer(name)
    raise SystemExit(f"Sistema no soportado: {sys.platform} (solo Windows y Linux)")
