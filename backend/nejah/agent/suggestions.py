"""Recommandations attachées aux alertes et étapes suivantes proposées après chaque réponse.

Les recommandations sont déterministes (config/recommandations.yaml) ; les étapes suivantes sont proposées
par le moteur d'IA, avec un repli déterministe selon les outils utilisés.
"""
import re
from functools import lru_cache

import yaml

from nejah.config import RACINE

FICHIER = RACINE / "config" / "recommandations.yaml"
MARQUEUR = "[[SUGGESTIONS]]"
MAX_SUGGESTIONS = 3
LONGUEUR_MAX = 160


@lru_cache
def _conf() -> dict:
    return yaml.safe_load(FICHIER.read_text(encoding="utf-8"))


def recommandation(code: str, reference: str) -> dict:
    r = _conf()["alertes"].get(code)
    if not r:
        return {}
    return {"recommandation": r["texte"], "question_suivante": r["question"].format(reference=reference)}


def apres_outils(noms_outils: list[str], lang: str) -> list[str]:
    conf = _conf()["apres_outil"]
    langue = lang if lang in ("fr", "ar", "en") else ("ar" if lang in ("tn", "dz", "ly") else "en" if lang in ("de", "tr") else "fr")
    for nom in reversed(noms_outils):  # l'outil le plus récent est le plus pertinent
        if nom in conf:
            return conf[nom].get(langue, conf[nom]["fr"])[:MAX_SUGGESTIONS]
    return []


LECTURE = "[[LECTURE]]"


def extraire_lecture(texte: str) -> tuple[str, str]:
    """Sépare de la réponse le résumé à lire à voix haute (bloc [[LECTURE]], en lettres arabes pour l'arabizi)."""
    if LECTURE not in texte:
        return texte, ""
    corps, bloc = texte.split(LECTURE, 1)
    if MARQUEUR in bloc:
        lecture, suite = bloc.split(MARQUEUR, 1)
        return corps.rstrip() + "\n" + MARQUEUR + suite, lecture.strip()
    return corps.rstrip(), bloc.strip()


def extraire(texte: str) -> tuple[str, list[str]]:
    """Sépare la réponse du bloc [[SUGGESTIONS]] ajouté par le moteur d'IA."""
    if MARQUEUR not in texte:
        return texte.strip(), []
    corps, bloc = texte.rsplit(MARQUEUR, 1)
    suggestions = []
    for ligne in bloc.splitlines():
        s = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ligne).strip()
        if 3 <= len(s) <= LONGUEUR_MAX and s not in suggestions:
            suggestions.append(s)
    return corps.strip(), suggestions[:MAX_SUGGESTIONS]
