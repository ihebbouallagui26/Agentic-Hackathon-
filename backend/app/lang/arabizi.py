"""Conversion de l'arabizi (tunisien, algérien, libyen en lettres latines) vers les lettres arabes.

Utilisée (1) pour relier une question en arabizi aux libellés arabes de l'ontologie et
(2) pour la synthèse vocale, qui exige des lettres arabes. Les mots français mêlés à la
phrase (code-switching : « terrain », « projet ») sont gardés tels quels.

Convention : 2=ء 3=ع 5=خ 7=ح 8=غ 9=ق ; ch=ش gh=غ kh=خ th=ث dh=ذ ou=و ; g=ڨ (tunisien).
"""
from __future__ import annotations

import re

# Mots fréquents : orthographe arabe usuelle (plus fiable que la règle lettre à lettre)
LEXIQUE = {
    "n7eb": "نحب", "nheb": "نحب", "n7ib": "نحب", "nhib": "نحب", "n7ebb": "نحب", "nhebb": "نحب",
    "3andi": "عندي", "andi": "عندي", "3ndi": "عندي", "3endi": "عندي",
    "chnowa": "شنوة", "chnoua": "شنوة", "chnouwa": "شنوة", "chneya": "شنية", "chnia": "شنية", "chniya": "شنية",
    "barcha": "برشة", "barsha": "برشة", "fama": "فما", "famma": "فمة", "fammech": "فماش",
    "kifech": "كيفاش", "kifeh": "كيفاه", "9adech": "قداش", "9addech": "قداش", "b9adech": "بقداش",
    "wa9tech": "وقتاش", "win": "وين", "wein": "وين", "mta3": "متاع", "mte3": "متاع", "bech": "باش",
    "ena": "أنا", "ana": "أنا", "inti": "إنتي", "enti": "إنتي", "ken": "كان", "w": "و", "f": "في",
    "fi": "في", "fil": "في", "mel": "مالـ", "lel": "للـ", "9at3a": "قطعة", "9ta3": "قطع", "ardh": "أرض",
    "ard": "أرض", "mochkla": "مشكلة", "flous": "فلوس", "bank": "بنك", "banka": "بنكة",
    "kredi": "كريدي", "credit": "كريدي", "lazemni": "لازمني", "nest7a9": "نستحق", "yest7a9": "يستحق",
    "wra9": "ورق", "wara9": "ورق", "wra9a": "ورقة", "papier": "بابيي", "9rib": "قريب", "9rayeb": "قريب",
    "rkhis": "رخيص", "ar5es": "أرخص", "arkhes": "أرخص", "mtar": "متر", "metre": "متر", "mitre": "متر",
    "alef": "آلاف", "alf": "ألف", "aleff": "آلاف", "mechrou3": "مشروع", "machrou3": "مشروع",
    "projet": "projet", "terrain": "terrain", "port": "بور", "mina": "ميناء", "matar": "مطار",
    "sardine": "سردين", "sardina": "سردينة", "7out": "حوت", "zitoun": "زيتون", "zit": "زيت",
    "sfax": "صفاقس", "sousse": "سوسة", "tunis": "تونس", "tounes": "تونس", "bizerte": "بنزرت",
    "nabeul": "نابل", "gabes": "قابس", "monastir": "المنستير", "mahdia": "المهدية",
    # algérien
    "rani": "راني", "bghit": "بغيت", "wesh": "واش", "wech": "واش", "kayen": "كاين", "bezzaf": "بزاف",
    "chhal": "شحال", "kifach": "كيفاش", "dyal": "ديال", "ta3": "تاع", "dork": "دروك", "drk": "دروك",
    # libyen
    "nabi": "نبي", "nebi": "نبي", "shni": "شني", "shnu": "شنو", "halba": "هلبا", "tawa": "توا",
    "gadeh": "قداه", "kadeh": "قداه", "wain": "وين", "bahi": "باهي", "zay": "زي",
}

_DIGRAPHS = [("ch", "ش"), ("sh", "ش"), ("gh", "غ"), ("kh", "خ"), ("th", "ث"), ("dh", "ذ"),
             ("3'", "غ"), ("7'", "خ"), ("ou", "و"), ("oo", "و"), ("ee", "ي"), ("aa", "ا"), ("ii", "ي")]
_SINGLE = {"2": "ء", "3": "ع", "5": "خ", "6": "ط", "7": "ح", "8": "غ", "9": "ق",
           "b": "ب", "p": "ب", "t": "ت", "j": "ج", "d": "د", "r": "ر", "z": "ز", "s": "س", "f": "ف",
           "v": "ف", "q": "ق", "k": "ك", "c": "ك", "g": "ڨ", "l": "ل", "m": "م", "n": "ن", "h": "ه",
           "w": "و", "y": "ي", "x": "كس"}
_FR_WORDS = re.compile(r"^(terrain|projet|lot|zone|usine|prix|dossier|demande|surface|superficie|"
                       r"industriel|industrielle|société|societe|investissement|export|crédit|credit|"
                       r"hectare|hectares|m2|m²|dt|dinars?)$", re.I)


def _word(w: str) -> str:
    lw = w.lower()
    if lw in LEXIQUE:
        return LEXIQUE[lw]
    if _FR_WORDS.match(lw) or not re.search(r"[a-z0-9]", lw) or lw.isdigit():
        return w
    out, i, n = [], 0, len(lw)
    while i < n:
        two = lw[i:i + 2]
        hit = next((ar for lat, ar in _DIGRAPHS if two == lat), None)
        if hit:
            out.append(hit)
            i += 2
            continue
        c = lw[i]
        first, last = i == 0, i == n - 1
        if c in "aeiou":
            if first:
                out.append("ا" if c != "o" and c != "u" else "او")
            elif last:
                out.append({"a": "ة", "i": "ي", "o": "و", "u": "و", "e": ""}[c])
            elif c in "iy":
                out.append("ي")
            elif c in "ou":
                out.append("و")
            # a / e en milieu de mot : voyelle courte, non écrite
        elif c in _SINGLE:
            out.append(_SINGLE[c])
        else:
            out.append(c)
        i += 1
    return "".join(out)


def to_arabic(text: str) -> str:
    """Convertit une phrase arabizi en lettres arabes, mot par mot."""
    parts = re.split(r"(\s+|[,.;:!?()«»\"])", text)
    return "".join(p if not p or p.isspace() or len(p) == 1 and not p.isalnum() else _word(p) for p in parts)


_ARABIZI_DIGIT = re.compile(r"(?:[a-z][2356789]|[2356789][a-z])", re.I)


def digit_letter_hits(text: str) -> int:
    """Nombre de mots arabizi à chiffres (n7eb, 3andi, 9at3a), hors mesures (3000m2, 5km)."""
    toks = re.findall(r"[\w']+", text.lower())
    # Un vrai mot arabizi a au moins deux lettres (n7eb, 3andi) : « 2x », « x2 » sont des calculs.
    return sum(1 for t in toks if _ARABIZI_DIGIT.search(t)
               and len(re.findall(r"[^\W\d_]", t)) >= 2
               and not re.fullmatch(r"\d+(m2|m|km|dt|ha|tnd|k)?|(m2|km|dt|ha)\d+", t))
