"""Letras sincronizadas desde LRCLIB (https://lrclib.net), sin registro."""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass, field

import requests

from . import __version__
from .player import Track

API = "https://lrclib.net/api"
HEADERS = {"User-Agent": f"spotify-lcd-lyrics/{__version__} (+https://github.com/Vivas11/spotify-lcd-lyrics)"}
TIMEOUT = 8

_TS = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")


@dataclass
class Lyrics:
    times: list[float] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    plain: bool = False        # letra sin tiempos
    instrumental: bool = False

    @property
    def synced(self) -> bool:
        return bool(self.times) and not self.plain

    def index_at(self, t: float) -> int:
        """Indice de la linea que toca en el segundo t (-1 antes de la primera)."""
        return bisect.bisect_right(self.times, t) - 1


def parse_lrc(text: str) -> Lyrics:
    pairs: list[tuple[float, str]] = []
    for raw in text.splitlines():
        stamps = _TS.findall(raw)
        if not stamps:
            continue
        lyric = _TS.sub("", raw).strip()
        for mm, ss in stamps:
            pairs.append((int(mm) * 60 + float(ss.replace(":", ".")), lyric))
    pairs.sort(key=lambda p: p[0])
    return Lyrics(times=[p[0] for p in pairs], lines=[p[1] for p in pairs])


def _from_record(rec: dict) -> Lyrics | None:
    if rec.get("instrumental"):
        return Lyrics(instrumental=True)
    if rec.get("syncedLyrics"):
        lyr = parse_lrc(rec["syncedLyrics"])
        if lyr.times:
            return lyr
    if rec.get("plainLyrics"):
        return Lyrics(lines=[l for l in rec["plainLyrics"].splitlines() if l.strip()], plain=True)
    return None


def fetch(track: Track, session: requests.Session | None = None) -> Lyrics | None:
    """Busca la letra; primero coincidencia exacta y luego busqueda libre."""
    http = session or requests.Session()
    params = {"artist_name": track.artist, "track_name": track.title}
    if track.album:
        params["album_name"] = track.album
    if track.duration:
        params["duration"] = round(track.duration)

    r = http.get(f"{API}/get", params=params, headers=HEADERS, timeout=TIMEOUT)
    if r.status_code == 200:
        lyr = _from_record(r.json())
        if lyr and (lyr.synced or lyr.instrumental):
            return lyr

    r = http.get(f"{API}/search", params={"artist_name": track.artist, "track_name": track.title},
                 headers=HEADERS, timeout=TIMEOUT)
    if r.status_code != 200:
        return None
    results = r.json() or []
    if track.duration:
        results.sort(key=lambda x: abs((x.get("duration") or 0) - track.duration))
    best = None
    for rec in results:
        if track.duration and abs((rec.get("duration") or 0) - track.duration) > 8:
            continue
        lyr = _from_record(rec)
        if lyr and lyr.synced:
            return lyr
        best = best or lyr
    return best
