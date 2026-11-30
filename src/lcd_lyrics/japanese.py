"""Japones -> katakana de media anchura, que es lo que trae la ROM A00 del HD44780.

El LCD no tiene hiragana ni kanji: los kanji se pasan a su lectura (diccionario
de pykakasi) y todo se escribe en katakana. Se deja un espacio antes de cada
palabra que empieza por kanji para que se lea mejor y se pueda cortar la linea:
    夜に駆ける -> ﾖﾙﾆ ｶｹﾙ
"""
from __future__ import annotations

import functools
import re
import unicodedata

_KANJI = r"々㐀-䶿一-鿿豈-﫿"
_NEEDS_READING = re.compile(f"[{_KANJI}぀-ゟ]")  # kanji o hiragana
_STARTS_KANJI = re.compile(f"^[{_KANJI}]")
_KATAKANA = re.compile(r"^[゠-ヿ]")

# Katakana de anchura completa -> media anchura (U+FF61..U+FF9F)
_HALF: dict[str, str] = {}
for _c in range(0xFF61, 0xFFA0):
    _full = unicodedata.normalize("NFKC", chr(_c))
    if len(_full) == 1:
        _HALF[_full] = chr(_c)
_HALF.update({"ヮ": "ﾜ", "ヵ": "ｶ", "ヶ": "ｹ", "ヰ": "ｲ", "ヱ": "ｴ", "　": " ",
              "゙": "ﾞ", "゚": "ﾟ", "゛": "ﾞ", "゜": "ﾟ"})


def is_halfwidth_kana(ch: str) -> bool:
    return "｡" <= ch <= "ﾟ"


def kana_to_half(ch: str) -> str | None:
    """Un caracter japones (kana) en katakana de media anchura, o None si no lo es."""
    if "ぁ" <= ch <= "ゖ":  # hiragana -> katakana
        ch = chr(ord(ch) + 0x60)
    if ch in _HALF:
        return _HALF[ch]
    d = unicodedata.normalize("NFD", ch)  # ガ -> カ + ゛
    if len(d) == 2 and d[0] in _HALF and d[1] in _HALF:
        return _HALF[d[0]] + _HALF[d[1]]
    return None


# Lecturas que el diccionario confunde en las canciones:
# 君 casi siempre es キミ (no クン); 人 y 日 sueltos son ヒト y ヒ (no ニン, ニチ)
_BEFORE = {"君": "キミ"}
_ALONE = {"人": "ヒト", "日": "ヒ"}


@functools.lru_cache(maxsize=1)
def _kakasi():
    import pykakasi

    return pykakasi.kakasi()


@functools.lru_cache(maxsize=4096)
def readings(text: str) -> str:
    """Cambia kanji e hiragana por su lectura en katakana (anchura completa)."""
    if not _NEEDS_READING.search(text):
        return text
    for kanji, kana in _BEFORE.items():
        text = text.replace(kanji, kana)
    try:
        items = _kakasi().convert(text)
    except Exception:
        return text
    out = ""
    prev_kind = None
    for item in items:
        orig, kana = item["orig"], item["kana"]
        kana = _ALONE.get(orig, kana)
        if not _NEEDS_READING.search(orig) and not _KATAKANA.match(orig):
            out += orig  # latin, numeros, espacios... tal cual
            prev_kind = None
            continue
        kind = "kanji" if _STARTS_KANJI.match(orig) else ("kata" if _KATAKANA.match(orig) else "hira")
        # Palabra nueva: empieza por kanji, o katakana despues de otra cosa
        new_word = kind == "kanji" or (kind == "kata" and prev_kind not in (None, "kata"))
        if new_word and out and not out[-1].isspace():
            out += " "
        out += kana
        prev_kind = kind
    return out
