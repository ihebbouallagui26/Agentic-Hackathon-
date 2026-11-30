"""Normalisation de texte pour la comparaison (arabe, latin, arabizi)."""
from __future__ import annotations

import re
import unicodedata

ARABIC_CHARS = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
_TASHKEEL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_PUNCT = re.compile(r"[^\w\s؀-ۿ²]", re.U)
_REPEAT = re.compile(r"(\D)\1{2,}")


def to_ascii_digits(text: str) -> str:
    return text.translate(_AR_DIGITS)


def is_arabic_script(text: str) -> bool:
    ar = len(ARABIC_CHARS.findall(text))
    lat = len(re.findall(r"[A-Za-zÀ-ÿĞğİıŞşÇçÖöÜüß]", text))
    return ar > lat


def norm_arabic(text: str) -> str:
    t = _TASHKEEL.sub("", text)
    t = re.sub("[إأآٱ]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي").replace("ڨ", "ق").replace("گ", "ق")
    return t


def strip_accents(text: str) -> str:
    # Garde ğ ı ş ç (turc) et ß utiles à la détection ? Non : ici, uniquement pour comparer.
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.replace("ı", "i").replace("ß", "ss")


def norm(text: str) -> str:
    """Forme de comparaison : minuscules, sans accents, sans ponctuation, lettres répétées réduites."""
    t = to_ascii_digits(text or "").lower()
    t = t.replace("m²", " m2 ").replace("’", "'")
    t = re.sub(r"[،؛؟«»…٪]", " ", t)  # ponctuation arabe (dans le bloc Unicode arabe)
    t = norm_arabic(strip_accents(t))
    t = _PUNCT.sub(" ", t.replace("'", " "))
    t = _REPEAT.sub(r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


_AR_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك")


def token_variants(tok: str) -> list[str]:
    """Variantes d'un mot pour la recherche dans le lexique (préfixes arabes, f/fil en tunisien)."""
    out = [tok]
    if ARABIC_CHARS.search(tok):
        for p in _AR_PREFIXES:
            if tok.startswith(p) and len(tok) - len(p) >= 2:
                out.append(tok[len(p):])
        if tok.endswith("ه") and len(tok) > 3:
            out.append(tok[:-1])
    else:
        for p in ("el", "l", "fel", "fil", "bel", "bil", "w"):
            if tok.startswith(p) and len(tok) - len(p) >= 3 and tok[len(p)] != tok[len(p) - 1]:
                out.append(tok[len(p):])
        if tok.endswith("s") and len(tok) > 4:
            out.append(tok[:-1])
    return out


def ngrams(tokens: list[str], n_max: int = 4):
    for n in range(min(n_max, len(tokens)), 0, -1):
        for i in range(len(tokens) - n + 1):
            yield i, i + n, " ".join(tokens[i:i + n])
