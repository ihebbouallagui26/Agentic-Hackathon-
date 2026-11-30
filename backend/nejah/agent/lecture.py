"""Version parlée d'une réponse de Nejah : exactement la chaîne de Dalila (agent._speech), voix d'homme en plus.

- la mise en forme (tableaux, gras, puces, balises, liens) ne se lit pas : elle reste à l'écran ;
- dialecte écrit en arabizi : converti en lettres arabes pour la voix (app.lang.arabizi.to_arabic), comme Dalila ;
- unités prononcées dans la langue (« DT » → « دينار »…), espaces des milliers retirés ;
- une seule langue, ≈ 25 s, puis « vous pouvez voir le reste ici » et une invitation à continuer (speech_court).
"""
from __future__ import annotations

import re

_TABLE = re.compile(r"^\s*\|.*\|\s*$")
_SEP = re.compile(r"^\s*[-=_*]{3,}\s*$")
VOIX = ("tn", "dz", "ly", "ar", "fr", "en", "de", "tr")


def _texte_parle(markdown: str) -> str:
    lignes = []
    for x in markdown.split("\n"):
        if _TABLE.match(x) or _SEP.match(x):          # tableau, séparateur : à l'écran seulement
            continue
        x = re.sub(r"\[\[[^\]]*\]\]", "", x)           # balises techniques
        x = re.sub(r"`([^`]*)`", r"\1", x)
        x = re.sub(r"\*\*|__|\*|#+\s*", "", x)          # gras, italique, titres
        x = re.sub(r"^\s*[-•]\s+", "", x)               # puces
        x = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", x)  # liens : on lit le libellé
        x = re.sub(r"https?://\S+|www\.\S+", "", x)
        lignes.append(x.strip())
    return "\n".join(l for l in lignes if l)


def _arabe(texte: str) -> float:
    lettres = [c for c in texte if c.isalpha()]
    return sum("؀" <= c <= "ۿ" for c in lettres) / len(lettres) if lettres else 0.0


_NOMBRE = re.compile(r"(?<![\w])\d[\d\s.,/]*%?(?![\w])")


def _vers_arabe(texte: str, to_arabic) -> str:
    """Arabizi -> lettres arabes, sans toucher aux nombres (« 5% » ne doit pas devenir « خ% »)."""
    morceaux, pos = [], 0
    for m in _NOMBRE.finditer(texte):                  # seuls les mots sont convertis ; les nombres restent tels quels
        morceaux.append(to_arabic(texte[pos:m.start()]) if texte[pos:m.start()].strip() else texte[pos:m.start()])
        morceaux.append(m.group(0))
        pos = m.end()
    reste = texte[pos:]
    morceaux.append(to_arabic(reste) if reste.strip() else reste)
    sortie = "".join(morceaux)
    return re.sub(r"(?<!\S)ال (?=[؀-ۿ])", "ال", sortie)


def version_parlee(message: str, langue: str | None, script: str | None = None, resume_arabe: str = "") -> tuple[str, str]:
    """(texte à lire, langue de la voix) ; texte vide si rien ne s'y prête (la page lit alors la réponse).

    `resume_arabe` : pour un dialecte écrit en arabizi, le résumé que le modèle a rédigé en lettres arabes
    (bloc [[LECTURE]]) ; il se lit bien mieux qu'une conversion lettre à lettre d'un long texte en arabizi."""
    if langue in ("tn", "dz", "ly") and _arabe(resume_arabe) >= 0.6:
        message = resume_arabe
    texte = _texte_parle(message or "")
    if not texte:
        return "", langue or "fr"
    if langue not in VOIX:
        langue = "ar" if _arabe(texte) >= 0.4 else "fr"
    try:
        from app.agent.agent import speech_court
        from app.lang.arabizi import to_arabic
        from app.lang.i18n import SPOKEN_UNITS
    except Exception:
        return texte[:330], langue
    if langue in ("tn", "dz", "ly") and (script == "latn" or _arabe(texte) < 0.4):
        texte = _vers_arabe(texte, to_arabic)      # la voix du dialecte lit les lettres arabes, comme chez Dalila
    texte = re.sub(r"(?<=\d) (?=\d{3}\b)", "", texte)
    for unite, dit in SPOKEN_UNITS.get(langue, SPOKEN_UNITS["fr"]).items():
        texte = texte.replace(" " + unite, dit).replace(unite, dit)
    texte = texte.replace("—", ",")
    return speech_court(texte, langue), langue
