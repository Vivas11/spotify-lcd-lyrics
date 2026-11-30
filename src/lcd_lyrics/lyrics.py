"""Letras sincronizadas desde LRCLIB (https://lrclib.net), sin registro.

Si LRCLIB tiene los tiempos de cada palabra (campo `lyricsfile`, en YAML), se usan
para el cursor tipo karaoke. Las letras se guardan comprimidas en el PC para no
volver a bajarlas.
"""
from __future__ import annotations

import bisect
import gzip
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

from . import __version__
from .player import Track

API = "https://lrclib.net/api"
HEADERS = {"User-Agent": f"spotify-lcd-lyrics/{__version__} (+https://github.com/Vivas11/spotify-lcd-lyrics)"}
TIMEOUT = 8
CACHE_FORMAT = 1
RETRY_MISSING_DAYS = 3   # cada cuanto se vuelve a buscar una cancion sin letra
CACHE_MAX_FILES = 5000   # al pasar de aqui se borran las mas antiguas

_TS = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")


@dataclass
class Lyrics:
    times: list[float] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    # Fin de cada linea (segundos) si se sabe, y tiempos por palabra [(inicio, texto), ...]
    ends: list[float | None] = field(default_factory=list)
    words: list[list[tuple[float, str]]] = field(default_factory=list)
    plain: bool = False        # letra sin tiempos
    instrumental: bool = False

    @property
    def synced(self) -> bool:
        return bool(self.times) and not self.plain

    @property
    def word_synced(self) -> bool:
        return any(self.words)

    def index_at(self, t: float) -> int:
        """Indice de la linea que toca en el segundo t (-1 antes de la primera)."""
        return bisect.bisect_right(self.times, t) - 1

    def line_end(self, i: int) -> float | None:
        if i < len(self.ends) and self.ends[i] is not None:
            return self.ends[i]
        return self.times[i + 1] if i + 1 < len(self.times) else None

    def progress(self, i: int, t: float) -> float:
        """Que fraccion (0..1) de la linea i ya se canto en el segundo t."""
        start, text = self.times[i], self.lines[i]
        words = self.words[i] if i < len(self.words) else []
        end = self.line_end(i)
        if words:
            total = sum(len(w.strip()) for _, w in words) or 1
            done = 0
            for k, (ws, wt) in enumerate(words):
                n = len(wt.strip())
                nxt = words[k + 1][0] if k + 1 < len(words) else (end or ws + 0.5)
                if t < ws:
                    break
                if t < nxt:
                    done += n * (t - ws) / max(nxt - ws, 0.05)
                    break
                done += n
            return max(0.0, min(done / total, 1.0))
        # Sin tiempos por palabra: se reparte la linea hasta su fin. Si solo se sabe
        # cuando empieza la siguiente, se supone un canto de al menos 8 letras/s para
        # que una pausa larga despues de la linea no frene el cursor.
        if i < len(self.ends) and self.ends[i] is not None:
            sung_by = self.ends[i]
        else:
            cap = start + max(1.5, len(text) / 8)
            sung_by = min(end, cap) if end is not None else cap
        return max(0.0, min((t - start) / max(sung_by - start, 0.1), 1.0))

    # --- guardar en disco ---
    def to_dict(self) -> dict:
        return {"v": CACHE_FORMAT, "times": self.times, "lines": self.lines, "ends": self.ends,
                "words": [[[round(s, 3), w] for s, w in ws] for ws in self.words],
                "plain": self.plain, "instrumental": self.instrumental}

    @classmethod
    def from_dict(cls, d: dict) -> "Lyrics":
        return cls(times=d["times"], lines=d["lines"], ends=d.get("ends", []),
                   words=[[(s, w) for s, w in ws] for ws in d.get("words", [])],
                   plain=d.get("plain", False), instrumental=d.get("instrumental", False))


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


def parse_lyricsfile(text: str) -> Lyrics | None:
    """El formato `lyricsfile` de LRCLIB (YAML) con tiempos por linea y por palabra."""
    import yaml

    try:
        doc = yaml.safe_load(text)
        lines = doc.get("lines") or []
        lyr = Lyrics()
        for ln in sorted(lines, key=lambda l: l.get("start_ms", 0)):
            if "start_ms" not in ln:
                continue
            lyr.times.append(ln["start_ms"] / 1000)
            lyr.lines.append(str(ln.get("text") or "").strip())
            lyr.ends.append(ln["end_ms"] / 1000 if ln.get("end_ms") is not None else None)
            lyr.words.append([(w["start_ms"] / 1000, str(w.get("text", "")))
                              for w in (ln.get("words") or []) if "start_ms" in w])
        return lyr if lyr.times else None
    except Exception:
        return None


def _from_record(rec: dict) -> Lyrics | None:
    if rec.get("instrumental"):
        return Lyrics(instrumental=True)
    if rec.get("lyricsfile"):
        lyr = parse_lyricsfile(rec["lyricsfile"])
        if lyr:
            return lyr
    if rec.get("syncedLyrics"):
        lyr = parse_lrc(rec["syncedLyrics"])
        if lyr.times:
            return lyr
    if rec.get("plainLyrics"):
        return Lyrics(lines=[l for l in rec["plainLyrics"].splitlines() if l.strip()], plain=True)
    return None


def fetch_online(track: Track, session: requests.Session | None = None) -> Lyrics | None:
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


# ------------------------------------------------------- cache en disco ---
class DiskCache:
    def __init__(self, folder: Path):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, track: Track) -> Path:
        key = "\x00".join([track.artist.lower(), track.title.lower(), str(round(track.duration))])
        return self.folder / (hashlib.sha1(key.encode("utf-8")).hexdigest()[:20] + ".json.gz")

    def get(self, track: Track):
        """Lyrics, None (se sabe que no hay letra) o 'miss' (no esta guardada)."""
        p = self._path(track)
        try:
            d = json.loads(gzip.decompress(p.read_bytes()).decode("utf-8"))
        except (OSError, ValueError, EOFError):
            return "miss"
        if d.get("none"):
            if time.time() - d.get("ts", 0) > RETRY_MISSING_DAYS * 86400:
                return "miss"
            return None
        if d.get("v") != CACHE_FORMAT:
            return "miss"
        try:
            return Lyrics.from_dict(d)
        except (KeyError, TypeError, ValueError):
            return "miss"

    def put(self, track: Track, lyr: Lyrics | None) -> None:
        d = {"none": True, "ts": time.time()} if lyr is None else lyr.to_dict()
        try:
            self._path(track).write_bytes(gzip.compress(json.dumps(d, ensure_ascii=False).encode("utf-8")))
            self._prune()
        except OSError:
            pass

    def _prune(self) -> None:
        files = list(self.folder.glob("*.json.gz"))
        if len(files) > CACHE_MAX_FILES:
            files.sort(key=lambda f: f.stat().st_mtime)
            for f in files[: len(files) - CACHE_MAX_FILES]:
                f.unlink(missing_ok=True)

    def stats(self) -> tuple[int, int]:
        files = list(self.folder.glob("*.json.gz"))
        return len(files), sum(f.stat().st_size for f in files)


def fetch(track: Track, session: requests.Session | None = None, cache: DiskCache | None = None):
    """Letra de la cancion, primero del disco y si no de LRCLIB."""
    if cache is not None:
        hit = cache.get(track)
        if hit != "miss":
            return hit
    lyr = fetch_online(track, session)
    if cache is not None:
        cache.put(track, lyr)
    return lyr
