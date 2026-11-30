"""Import du tableau de suivi AFI « آجال الصفقات » (Excel) dans la table marches.

- Chaque colonne est contrôlée par son en-tête : si le format du fichier change, l'import s'arrête
  avec un message clair au lieu d'enregistrer des données décalées.
- Les lots (lignes sans numéro) héritent de l'objet, du mode et des dates de leur appel d'offres.
- L'import est idempotent : relancé, il met à jour les marchés existants (clé = référence).
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string
from sqlalchemy import select
from sqlalchemy.orm import Session

from nejah.donnees.modeles import Marche
from nejah.regles.delais import calculer_echeance

FEUILLE = "آجال الصفقات"
LIGNE_ENTETE = 7

# champ -> (colonne, mot-clé attendu dans l'en-tête de la ligne 7)
COLONNES = {
    "numero": ("B", "N°"),
    "reference": ("C", "Référence"),
    "objet": ("D", "Objet"),
    "mode": ("F", "Nature"),
    "duree": ("G", "délais contractuels"),
    "date_plan": ("L", "Plan Prévisionnel"),
    "date_insertion_tuneps": ("N", "TUNEPS"),
    "date_ouverture": ("O", "ouverture"),
    "date_envoi_evaluation": ("Q", "envoi pour évaluation"),
    "date_rapport_evaluation": ("S", "rapport"),
    "autorisation_dg": ("U", "autorisation de la DG"),
    "j120": ("Y", "J120"),
    "numero_commission": ("AA", "Commission"),
    "date_soumission_commission": ("AB", "soumission"),
    "avis_commission": ("AC", "Observations"),
    "societe": ("AD", "Société"),
    "numero_ca": ("AE", "conseil"),
    "date_ca": ("AF", "Date"),
    "avis_ca": ("AG", "Observation"),
    "date_signature": ("AH", "signature"),
    "date_enregistrement": ("AI", "enregistrement"),
    "montant": ("AJ", "Montant"),
}
COLONNES_SITUATION = ["H", "I", "J", "K"]  # « Progression des procédures » (cellules fusionnées)
HERITES = ["numero", "objet", "mode", "duree", "date_plan", "date_insertion_tuneps", "date_ouverture",
           "date_envoi_evaluation", "date_rapport_evaluation", "autorisation_dg", "j120"]

MODES = {"عادية": "normale", "وفق الإجراءات المبسطة": "simplifiee", "إطارية": "cadre"}
INFRUCTUEUX = "غير مثمر"
RE_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?")
RE_TITULAIRE = re.compile(r"صاحب الصفقة\s*:\s*(.*?)\s*(?:في انتظار.*)?$")
RE_LOT = re.compile(r"(القسط\s*\S+)")


class FormatInattendu(Exception):
    pass


@dataclass
class RapportImport:
    lues: int = 0
    creees: int = 0
    mises_a_jour: int = 0
    j120_concordants: int = 0
    j120_ecarts: list[str] = field(default_factory=list)


def _texte(v) -> str | None:
    if v is None:
        return None
    t = str(v).strip()
    return t or None


def _datetime(v) -> datetime | None:
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    m = RE_DATE.search(str(v or ""))
    if not m:
        return None
    j, mo, a, h, mi = m.groups()
    return datetime(int(a), int(mo), int(j), int(h or 0), int(mi or 0))


def _date(v) -> date | None:
    d = _datetime(v)
    return d.date() if d else None


def _montant(v) -> Decimal | None:
    t = _texte(v)
    if not t or INFRUCTUEUX in t:
        return None
    try:
        return Decimal(t.replace(" ", "").replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return None


def _entier(v) -> int | None:
    try:
        return int(float(v)) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def verifier_entetes(ws) -> None:
    for champ, (col, mot) in COLONNES.items():
        entete = _texte(ws.cell(LIGNE_ENTETE, column_index_from_string(col)).value) or ""
        if mot.lower() not in entete.lower():
            raise FormatInattendu(
                f"Colonne {col} ({champ}) : en-tête attendu contenant « {mot} », trouvé « {entete[:60]} ». "
                "Le format du fichier de suivi a changé : mettez à jour COLONNES dans import_suivi.py.")


def lire_lignes(chemin: Path) -> list[dict]:
    wb = openpyxl.load_workbook(chemin, data_only=True)
    if FEUILLE not in wb.sheetnames:
        raise FormatInattendu(f"Feuille « {FEUILLE} » introuvable dans {chemin.name}")
    ws = wb[FEUILLE]
    verifier_entetes(ws)

    lignes, parent = [], {}
    for r in range(LIGNE_ENTETE + 1, ws.max_row + 1):
        brut = {c: ws.cell(r, column_index_from_string(col)).value for c, (col, _) in COLONNES.items()}
        if not _texte(brut["reference"]):
            continue
        if _texte(brut["numero"]):
            parent = brut
        else:
            for c in HERITES:
                if brut[c] in (None, ""):
                    brut[c] = parent.get(c)
        situation = next((_texte(ws.cell(r, column_index_from_string(c)).value)
                          for c in COLONNES_SITUATION if _texte(ws.cell(r, column_index_from_string(c)).value)), None)
        brut["situation"] = situation
        brut["ligne"] = r
        lignes.append(brut)
    return lignes


def vers_marche(brut: dict) -> dict:
    situation = brut.get("situation") or ""
    m = RE_TITULAIRE.search(situation)
    titulaire = (m.group(1).strip() if m else None) or _texte(brut["societe"])
    infructueux = INFRUCTUEUX in situation or INFRUCTUEUX in str(brut["montant"] or "") or INFRUCTUEUX in str(brut["societe"] or "")
    reference = _texte(brut["reference"])
    lot = RE_LOT.search(reference)
    return {
        "reference": reference,
        "numero": _entier(brut["numero"]),
        "lot": lot.group(1) if lot else None,
        "objet": _texte(brut["objet"]) or "",
        "mode_passation": MODES.get(_texte(brut["mode"]) or "", _texte(brut["mode"])),
        "duree_contractuelle_j": _entier(brut["duree"]),
        "situation": _texte(situation),
        "titulaire": None if infructueux else titulaire,
        "infructueux": infructueux,
        "date_plan": _date(brut["date_plan"]),
        "date_insertion_tuneps": _date(brut["date_insertion_tuneps"]),
        "date_ouverture": _datetime(brut["date_ouverture"]),
        "date_envoi_evaluation": _date(brut["date_envoi_evaluation"]),
        "date_rapport_evaluation": _date(brut["date_rapport_evaluation"]),
        "autorisation_dg": _texte(brut["autorisation_dg"]),
        "j120_suivi_afi": _date(brut["j120"]),
        "numero_commission": _texte(brut["numero_commission"]),
        "date_soumission_commission": _date(brut["date_soumission_commission"]),
        "avis_commission": _texte(brut["avis_commission"]),
        "numero_ca": _texte(_entier(brut["numero_ca"]) or brut["numero_ca"]),
        "date_ca": _date(brut["date_ca"]),
        "avis_ca": _texte(brut["avis_ca"]),
        "date_signature": _date(brut["date_signature"]),
        "date_enregistrement": _date(brut["date_enregistrement"]),
        "montant_contrat": _montant(brut["montant"]),
        "source_ligne": brut["ligne"],
    }


def importer(chemin: Path, session: Session) -> RapportImport:
    rapport = RapportImport()
    for brut in lire_lignes(chemin):
        donnees = vers_marche(brut)
        donnees["source_fichier"] = chemin.name
        rapport.lues += 1

        # Contrôle de cohérence : notre moteur de règles retrouve-t-il le J120 du fichier AFI ?
        if donnees["date_ouverture"] and donnees["j120_suivi_afi"]:
            calc = calculer_echeance("validite_offres_j120", donnees["date_ouverture"].date() + timedelta(days=1)).echeance
            if calc == donnees["j120_suivi_afi"]:
                rapport.j120_concordants += 1
            else:
                rapport.j120_ecarts.append(f"{donnees['reference']} : fichier {donnees['j120_suivi_afi']} / calcul {calc}")

        existant = session.scalar(select(Marche).where(Marche.reference == donnees["reference"]))
        if existant:
            for k, v in donnees.items():
                setattr(existant, k, v)
            rapport.mises_a_jour += 1
        else:
            session.add(Marche(**donnees))
            rapport.creees += 1
    session.commit()
    return rapport
