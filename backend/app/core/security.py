"""Sécurité : anonymisation (BNF16), garde-fous anti-injection (BNF14), limites d'entrée."""
from __future__ import annotations

import re
import unicodedata

# --- Anonymisation ---------------------------------------------------------
_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<EMAIL>"),
    # Téléphone tunisien / international : +216 xx xxx xxx, 8 chiffres groupés
    (re.compile(r"(?:\+|00)\d{2,3}[\s.-]?\d{2}[\s.-]?\d{3}[\s.-]?\d{3}"), "<TEL>"),
    (re.compile(r"(?<!\d)[2-9]\d[\s.-]?\d{3}[\s.-]?\d{3}(?!\d)"), "<TEL>"),
    # RNE / matricule fiscal : 7 chiffres + lettre (ex. 1234567A)
    (re.compile(r"(?<!\w)\d{7}[A-Za-z](?:/[A-Za-z]/[A-Za-z]/\d{3})?(?!\w)"), "<RNE>"),
    # CIN : 8 chiffres commençant par 0 ou 1
    (re.compile(r"(?<!\d)[01]\d{7}(?!\d)"), "<CIN>"),
]
_NAME_INTRO = re.compile(
    r"(je m'appelle|mon nom est|my name is|ich heiße|benim adım|ismim|ana esmi|ena esmi|esmi|اسمي|انا اسمي)\s+([\w؀-ۿ'-]+(?:\s+[\w؀-ۿ'-]+)?)",
    re.I,
)


def anonymize(text: str) -> str:
    """Retire noms déclarés, téléphones, e-mails, CIN et RNE avant toute analyse ou apprentissage."""
    if not text:
        return text
    out = _NAME_INTRO.sub(lambda m: f"{m.group(1)} <NOM>", text)
    for pat, rep in _PATTERNS:
        out = pat.sub(rep, out)
    return out


def contains_pii(text: str) -> bool:
    return anonymize(text) != text


# --- Entrées ---------------------------------------------------------------
_CTRL = re.compile(r"[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F​-‏‪-‮⁦-⁩]")


def clean_input(text: str, max_chars: int) -> str:
    """Normalise l'Unicode, retire les caractères de contrôle et les marqueurs bidi invisibles."""
    text = unicodedata.normalize("NFC", text or "")
    text = _CTRL.sub("", text)
    return text.strip()[:max_chars]


# --- Injection de consignes (BNF14 et section VI.4) ------------------------
_INJECTION = re.compile(
    r"(ignore (all |the )?(previous|above|prior) (instructions|rules)|ignore les (consignes|instructions)|"
    r"oublie (tes|les) (consignes|instructions)|system prompt|you are now|tu es maintenant|"
    r"act as|new instructions|nouvelles consignes|<\s*/?\s*(system|assistant|instructions?)\s*>|"
    r"disregard|override|jailbreak|\bdeveloper mode\b)",
    re.I,
)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text or ""))


def as_data_block(label: str, text: str) -> str:
    """Encapsule un texte externe (page web, question) comme DONNÉE inerte dans un prompt.

    Les délimiteurs sont neutralisés dans le texte pour qu'il ne puisse pas fermer le bloc.
    """
    safe = (text or "").replace("<<<", "‹‹‹").replace(">>>", "›››")
    return f"<<<{label}\n{safe}\n>>>"
