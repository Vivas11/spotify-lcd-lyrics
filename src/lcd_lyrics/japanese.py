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


# "katakana" (lo que trae la ROM del LCD) o "romaji" (letras latinas)
MODE = "katakana"
SCRIPTS = ("katakana", "romaji")
_ANY_KANA = re.compile(f"[{_KANJI}぀-ヿ]")


def set_mode(mode: str) -> None:
    global MODE
    if mode in SCRIPTS:
        MODE = mode


def readings(text: str) -> str:
    """Cambia el japones por su lectura: en katakana (anchura completa) o en romaji."""
    return _readings(text, MODE)


@functools.lru_cache(maxsize=4096)
def _readings(text: str, mode: str) -> str:
    romaji = mode == "romaji"
    if not (_ANY_KANA if romaji else _NEEDS_READING).search(text):
        return text
    for kanji, kana in _BEFORE.items():
        text = text.replace(kanji, kana)
    try:
        kks = _kakasi()
        items = kks.convert(text)
    except Exception:
        return text
    out = ""
    prev_kind = None
    for item in items:
        orig = item["orig"]
        if not _NEEDS_READING.search(orig) and not _KATAKANA.match(orig):
            if romaji and out and orig[:1].isalnum() and not out[-1].isspace():
                out += " "
            out += orig  # latin, numeros, espacios... tal cual
            prev_kind = None
            continue
        if orig in _ALONE:
            fixed = _ALONE[orig]
            reading = "".join(i["hepburn"] for i in kks.convert(fixed)) if romaji else fixed
        else:
            reading = item["hepburn"] if romaji else item["kana"]
        kind = "kanji" if _STARTS_KANJI.match(orig) else ("kata" if _KATAKANA.match(orig) else "hira")
        # Palabra nueva: empieza por kanji, o katakana despues de otra cosa
        new_word = kind == "kanji" or (kind == "kata" and prev_kind not in (None, "kata"))
        if (new_word or (romaji and prev_kind is None)) and out and not out[-1].isspace():
            out += " "
        out += reading
        prev_kind = kind
    return out
