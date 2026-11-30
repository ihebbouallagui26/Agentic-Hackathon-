"""Journal d'audit horodaté : questions, moteur utilisé, outils appelés, résultats.

Stocké localement dans data/ (exclu de git). Les questions confidentielles ne sont jamais envoyées ailleurs.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from nejah.config import DONNEES

FICHIER = DONNEES / "audit.jsonl"
_verrou = Lock()


def journaliser(evenement: dict, fichier: Path = FICHIER) -> None:
    ligne = {"horodatage": datetime.now(timezone.utc).isoformat(), **evenement}
    with _verrou:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        with fichier.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
