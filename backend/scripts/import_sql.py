"""Importe le dump MariaDB de l'AFI (afi.sql) dans une base SQLite (ligne de commande).

Même conversion que le bouton « Mettre à jour les données » de l'Espace AFI (app/data/importer.py) :
le SQL n'est jamais exécuté, les colonnes personnelles sont vidées à l'import.

Pourquoi SQLite ? Le service doit démarrer sur n'importe quel poste sans serveur MariaDB.

Usage :
    python scripts/import_sql.py "../Dalila use case 1/afi.sql" data/afi.db
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.data.importer import convertir  # noqa: E402


def main(src: str, dst: str) -> None:
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    total = convertir(Path(src).read_text(encoding="utf-8"), Path(dst))
    for t, n in total.items():
        print(f"{t:28s} {n:6d} lignes")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../Dalila use case 1/afi.sql",
         sys.argv[2] if len(sys.argv) > 2 else "data/afi.db")
