"""Génère le modèle Excel de suivi d'exécution (vide) et le jeu de démonstration (fictif).

Usage :
    .venv\\Scripts\\python -m nejah.scripts.generer_modeles_execution

Produit :
    modeles/modele_suivi_execution.xlsx   à remplir par les services de l'AFI
    demo/suivi_execution_DEMO.xlsx        marchés FICTIFS (références DEMO-…) pour la démonstration
"""
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from nejah.config import RACINE
from nejah.donnees.import_execution import FEUILLES

AIDE = {
    "reference": "Référence du marché (identique au tableau de suivi)",
    "nature": "travaux | etudes | fournitures | services",
    "mode_passation": "normale | simplifiee | cadre",
    "montant_ht": "Montant hors TVA (base des pénalités)",
    "taux_penalite": "Taux journalier prévu au marché, ex. 1/1000",
    "demo": "oui pour une donnée fictive de démonstration",
    "type": "commencement | arret | reprise (OS) ; provisoire | definitive (réception)",
    "avancement_physique_pct": "Pourcentage 0 à 100",
}

d = date
DEMO = {
    "Marchés": [
        ["DEMO-T01", "[DÉMO] Travaux d'aménagement de la zone industrielle fictive A", "travaux", "Entreprise Démo Alpha",
         "normale", 4760000, 4000000, 360, "1/1000", d(2026, 1, 20), None, "oui"],
        ["DEMO-T02", "[DÉMO] Travaux de voirie et réseaux de la zone fictive B", "travaux", "Entreprise Démo Beta",
         "normale", 2380000, 2000000, 240, "1/1000", d(2026, 3, 5), None, "oui"],
        ["DEMO-E01", "[DÉMO] Étude d'aménagement de la zone fictive C", "etudes", "Bureau d'études Démo Gamma",
         "normale", 214200, 180000, 120, "1/600", d(2026, 4, 20), None, "oui"],
        ["DEMO-T03", "[DÉMO] Travaux d'aménagement de la zone fictive D (achevés)", "travaux", "Entreprise Démo Delta",
         "normale", 3570000, 3000000, 300, "1/1000", d(2024, 8, 20), None, "oui"],
        ["DEMO-F01", "[DÉMO] Fourniture d'équipements de bureau (fictive)", "fournitures", "Société Démo Epsilon",
         "simplifiee", 119000, 100000, 90, "1/1000", d(2026, 9, 25), None, "oui"],
    ],
    "Ordres de service": [
        ["DEMO-T01", "commencement", d(2026, 2, 1), "OS n° 1", None],
        ["DEMO-T02", "commencement", d(2026, 3, 15), "OS n° 1", None],
        ["DEMO-T02", "arret", d(2026, 6, 1), "OS n° 2", "Arrêt pour déplacement de réseaux"],
        ["DEMO-T02", "reprise", d(2026, 7, 1), "OS n° 3", None],
        ["DEMO-E01", "commencement", d(2026, 5, 1), "OS n° 1", None],
        ["DEMO-T03", "commencement", d(2024, 9, 1), "OS n° 1", None],
        ["DEMO-F01", "commencement", d(2026, 10, 1), "OS n° 1", None],
    ],
    "Situations": [
        ["DEMO-T01", d(2026, 6, 30), 22, 18, "Situation n° 1"],
        ["DEMO-T01", d(2026, 10, 31), 40, 35, "Situation n° 2"],
        ["DEMO-T02", d(2026, 11, 15), 82, 75, "Situation n° 4"],
        ["DEMO-E01", d(2026, 11, 1), 90, 60, "Rapport de phase 3 remis"],
        ["DEMO-T03", d(2025, 6, 20), 100, 95, "Achèvement"],
        ["DEMO-F01", d(2026, 11, 25), 60, 60, "Livraison partielle"],
    ],
    "Décomptes": [
        ["DEMO-T01", 1, 952000, d(2026, 7, 10), d(2026, 7, 15), d(2026, 8, 5), d(2026, 8, 12)],
        ["DEMO-T01", 2, 714000, d(2026, 11, 5), None, None, None],
        ["DEMO-T02", 1, 1190000, d(2026, 9, 1), d(2026, 9, 7), d(2026, 10, 2), d(2026, 10, 9)],
        ["DEMO-F01", 1, 71400, d(2026, 11, 10), d(2026, 11, 14), None, None],
    ],
    "Réceptions": [
        ["DEMO-T03", "provisoire", d(2025, 6, 20), "Levée des réserves le 15/07/2025"],
        ["DEMO-T03", "definitive", d(2026, 7, 20), None],
    ],
}


def classeur(donnees: dict | None) -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    entete = PatternFill("solid", fgColor="17598B")
    for feuille, colonnes in FEUILLES.items():
        ws = wb.create_sheet(feuille)
        ws.append(colonnes)
        for i, c in enumerate(colonnes, start=1):
            cell = ws.cell(1, i)
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), entete
            ws.column_dimensions[cell.column_letter].width = max(16, len(c) + 4)
            if c in AIDE:
                from openpyxl.comments import Comment
                cell.comment = Comment(AIDE[c], "Nejah")
        for ligne in (donnees or {}).get(feuille, []):
            ws.append(ligne)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, date):
                    cell.number_format = "DD/MM/YYYY"
        if "type" in colonnes:
            valeurs = "commencement,arret,reprise" if feuille == "Ordres de service" else "provisoire,definitive"
            dv = DataValidation(type="list", formula1=f'"{valeurs}"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{ws.cell(2, colonnes.index('type') + 1).column_letter}2:"
                   f"{ws.cell(2, colonnes.index('type') + 1).column_letter}1000")
    return wb


def main() -> None:
    for dossier, nom, donnees in (("modeles", "modele_suivi_execution.xlsx", None),
                                  ("demo", "suivi_execution_DEMO.xlsx", DEMO)):
        chemin = RACINE / dossier / nom
        chemin.parent.mkdir(exist_ok=True)
        classeur(donnees).save(chemin)
        print(f"Écrit : {chemin.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
