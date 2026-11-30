"""Préparation de la base de Nejah au démarrage de Dalila.

Crée les tables manquantes ; si la base est vide, importe le tableau de suivi RÉEL des marchés de l'AFI
(data/nejah/import/suivi_marches_AFI.xlsx, fourni pour le hackathon). Aucune donnée fictive n'est jamais importée.
Une mise à jour du tableau s'importe avec : python -m nejah.scripts.importer_suivi "chemin\\vers\\suivi.xlsx".
"""
import logging

from sqlalchemy import func, select

from nejah.config import DONNEES
from nejah.donnees.db import Session, creer_tables

log = logging.getLogger("dalila.nejah")
FICHIER_AFI = DONNEES / "import" / "suivi_marches_AFI.xlsx"


def preparer_base() -> dict:
    creer_tables()
    from nejah.donnees.modeles import Marche
    with Session() as s:
        n = s.scalar(select(func.count()).select_from(Marche)) or 0
    if n:
        return {"marches": n, "import_afi": False}
    if not FICHIER_AFI.is_file():
        log.warning("Nejah : base vide et tableau de suivi de l'AFI absent (%s)", FICHIER_AFI)
        return {"marches": 0, "import_afi": False}
    from nejah.donnees.import_suivi import importer
    with Session() as s:
        r = importer(FICHIER_AFI, s)
    log.info("Nejah : base vide, tableau de suivi de l'AFI importé (%s marchés)", r.creees)
    return {"marches": r.creees, "import_afi": True}
