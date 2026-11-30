"""Importe un fichier de suivi d'exécution (modèle modele_suivi_execution.xlsx) dans la base de Nejah.

Usage :
    .venv\\Scripts\\python -m nejah.scripts.importer_execution "chemin\\vers\\suivi_execution.xlsx"
"""
import sys
from pathlib import Path

from nejah.donnees.db import Session, creer_tables
from nejah.donnees.import_execution import FormatInattendu, importer_execution


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    chemin = Path(sys.argv[1])
    if not chemin.is_file():
        print(f"Fichier introuvable : {chemin}")
        return 1
    ajoutees = creer_tables()
    if ajoutees:
        print(f"Base mise à jour, colonnes ajoutées : {', '.join(ajoutees)}")
    try:
        with Session() as s:
            r = importer_execution(chemin, s)
    except FormatInattendu as e:
        print(f"Import arrêté : {e}")
        return 1
    print(f"Marchés créés : {r.marches_crees} | complétés : {r.marches_completes}")
    for feuille, n in r.evenements.items():
        print(f"  {feuille} : {n}")
    for e in r.erreurs:
        print(f"  ! {e}")
    return 1 if r.erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
