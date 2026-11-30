"""Como acomodar texto en una pantalla de 16x2."""
from __future__ import annotations

from .display import BAR_FULL, BAR_PARTS, to_lcd

COLS = 16
_PUNCT = ",.;:?!"


def center(s: str) -> str:
    return " " * ((COLS - len(s)) // 2) + s if s else ""


def wrap(text: str) -> list[str]:
    """Corta el texto en filas de 16 caracteres sin partir palabras."""
    rows: list[str] = []
    cur = ""
    for word in to_lcd(text).split():
        while len(word) > COLS:  # palabra demasiado larga: se parte
            if cur:
                rows.append(cur)
                cur = ""
            rows.append(word[:COLS])
            word = word[COLS:]
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= COLS:
            cur += " " + word
        else:
            rows.append(cur)
            cur = word
    if cur:
        rows.append(cur)
    return rows or [""]


def _two_rows(words: list[str]) -> tuple[str, str] | None:
    """Reparte las palabras en dos filas lo mas parejas posible (None si no caben)."""
    text = " ".join(words)
    if len(text) <= COLS:
        return text, ""
    best = None
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        if len(a) <= COLS and len(b) <= COLS:
            score = max(len(a), len(b)) - (3 if a[-1] in _PUNCT else 0)
            if best is None or score < best[0]:
                best = (score, a, b)
    return (best[1], best[2]) if best else None


def _split_even(words: list[str], n: int) -> list[list[str]]:
    """Divide las palabras en n trozos de longitud parecida, cortando mejor tras una coma o punto."""
    ends, acc = [], 0
    for w in words:
        acc += len(w) + 1
        ends.append(acc)  # longitud acumulada hasta la palabra i
    cuts, start = [], 0
    for k in range(1, n):
        target = ends[-1] * k / n
        best = None
        for i in range(start, len(words) - (n - k)):  # cortar despues de la palabra i
            cost = abs(ends[i] - target) - (5 if words[i][-1] in _PUNCT else 0)
            if best is None or cost < best[0]:
                best = (cost, i)
        cuts.append(best[1])
        start = best[1] + 1
    chunks, prev = [], 0
    for c in cuts:
        chunks.append(words[prev:c + 1])
        prev = c + 1
    chunks.append(words[prev:])
    return chunks


def paginate(text: str) -> list[tuple[str, str]]:
    """Reparte la linea en pantallas de 2x16, cada una con sus filas centradas."""
    words = []
    for w in to_lcd(text).split():  # palabras de mas de 16 letras se parten
        words += [w[k:k + COLS] for k in range(0, len(w), COLS)]
    if not words:
        return [("", "")]
    n = max(1, -(-len(wrap(text)) // 2))
    while n <= len(words):
        pages = [_two_rows(c) for c in _split_even(words, n)]
        if all(pages):
            return [(center(a), center(b)) for a, b in pages]
        n += 1
    return [(center(w), "") for w in words]


def char_positions(pages: list[tuple[str, str]]) -> list[tuple[int, int, int]]:
    """(pagina, fila, columna) de cada letra visible, en orden de lectura."""
    out = []
    for p, rows in enumerate(pages):
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch != " ":
                    out.append((p, r, c))
    return out


def fmt_time(seconds: float) -> str:
    s = max(int(seconds), 0)
    return f"{s // 60}:{s % 60:02d}"


def progress_bar(fraction: float, width: int = COLS) -> str:
    """Barra con 5 pasos por caracter (usa los caracteres propios del firmware)."""
    steps = round(max(0.0, min(fraction, 1.0)) * width * 5)
    full, part = divmod(steps, 5)
    bar = BAR_FULL * full + (BAR_PARTS[part - 1] if part else "")
    return bar[:width]
