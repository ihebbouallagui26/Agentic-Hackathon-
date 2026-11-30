"""Importe le tableau de suivi des marchés de l'AFI dans la base de Nejah.

Usage :
    .venv\\Scripts\\python -m nejah.scripts.importer_suivi "chemin\\vers\\suivi.xlsx"

Le fichier reste en dehors du dépôt de code : seules ses données entrent dans la base.
"""
import sys
from pathlib import Path

from nejah.donnees.db import Session, creer_tables
from nejah.donnees.import_suivi import FormatInattendu, importer


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    chemin = Path(sys.argv[1])
    if not chemin.is_file():
        print(f"Fichier introuvable : {chemin}")
        return 1
    creer_tables()
    try:
        with Session() as s:
            r = importer(chemin, s)
    except FormatInattendu as e:
        print(f"Import arrêté : {e}")
        return 1
    print(f"Lignes lues : {r.lues} | créées : {r.creees} | mises à jour : {r.mises_a_jour}")
    print(f"Contrôle J120 : {r.j120_concordants} concordants, {len(r.j120_ecarts)} écart(s)")
    for e in r.j120_ecarts:
        print(f"  - {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
