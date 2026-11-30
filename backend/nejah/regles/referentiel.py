"""Chargement du référentiel de règles et format commun des justifications.

Chaque résultat du moteur porte sa justification : source, catégorie, formule,
et un drapeau « a_verifier » lorsque la valeur doit encore être confirmée.
"""
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from nejah.config import RACINE

FICHIER_REGLES = RACINE / "config" / "regles_1039.yaml"
FICHIER_CALENDRIER = RACINE / "config" / "calendrier.yaml"

CATEGORIES_LIBELLES = {
    "reglementaire": "Délai réglementaire",
    "contractuel": "Délai / règle contractuelle",
    "interne_afi": "Règle interne AFI",
    "indicatif": "Paramètre indicatif de pilotage (sans valeur juridique)",
}


class Justification(BaseModel):
    source: str
    categorie: str
    categorie_libelle: str
    formule: str
    a_verifier: bool = False
    avertissements: list[str] = []


def justification(source: str, categorie: str, formule: str, a_verifier: bool = False,
                  avertissements: list[str] | None = None) -> Justification:
    return Justification(
        source=source,
        categorie=categorie,
        categorie_libelle=CATEGORIES_LIBELLES.get(categorie, categorie),
        formule=formule,
        a_verifier=a_verifier,
        avertissements=avertissements or [],
    )


def _charger(chemin: Path) -> dict:
    return yaml.safe_load(chemin.read_text(encoding="utf-8"))


@lru_cache
def regles() -> dict:
    return _charger(FICHIER_REGLES)


@lru_cache
def calendrier() -> dict:
    return _charger(FICHIER_CALENDRIER)


def dt(montant, decimales: int = 3) -> str:
    """Montant au format tunisien : espace pour les milliers, virgule décimale (ex. 2 000,000)."""
    return f"{float(montant):,.{decimales}f}".replace(",", " ").replace(".", ",")
