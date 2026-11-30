"""Import du suivi d'exécution (modèle Excel « modele_suivi_execution.xlsx »).

Feuilles attendues (en-têtes en ligne 1, lus par leur nom) :
  Marchés, Ordres de service, Situations, Décomptes, Réceptions

Règles :
- « Marchés » complète la fiche (montant HT, taux de pénalité, signature...) sans effacer les données de passation ;
  une référence inconnue y crée un nouveau marché.
- Pour chaque marché présent dans une feuille d'événements, les événements de ce type sont remplacés par ceux
  du fichier : l'import peut être relancé sans créer de doublons.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session

from nejah.donnees.modeles import Decompte, Marche, OrdreService, Reception, SituationAvancement

FEUILLES = {
    "Marchés": ["reference", "objet", "nature", "titulaire", "mode_passation", "montant_contrat_ttc", "montant_ht",
                "duree_contractuelle_j", "taux_penalite", "date_signature", "date_soumission_reglement_definitif", "demo"],
    "Ordres de service": ["reference", "type", "date", "reference_piece", "observation"],
    "Situations": ["reference", "date", "avancement_physique_pct", "avancement_financier_pct", "observation"],
    "Décomptes": ["reference", "numero", "montant_ttc", "date_depot", "date_constatation", "date_mandatement", "date_paiement"],
    "Réceptions": ["reference", "type", "date", "reserves"],
}
TYPES_OS = {"commencement", "arret", "reprise"}
TYPES_RECEPTION = {"provisoire", "definitive"}


class FormatInattendu(Exception):
    pass


@dataclass
class RapportExecution:
    marches_crees: int = 0
    marches_completes: int = 0
    evenements: dict[str, int] = field(default_factory=dict)
    erreurs: list[str] = field(default_factory=list)


def _date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if v in (None, ""):
        return None
    t = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"date illisible « {t} » (format attendu JJ/MM/AAAA)")


def _decimal(v) -> Decimal | None:
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v).replace(" ", "").replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"nombre illisible « {v} »")


def _texte(v) -> str | None:
    t = str(v).strip() if v is not None else ""
    return t or None


def _lignes(ws, colonnes: list[str]) -> list[tuple[int, dict]]:
    entetes = [(_texte(c.value) or "").lower() for c in ws[1]]
    manquantes = [c for c in colonnes if c not in entetes]
    if manquantes:
        raise FormatInattendu(f"Feuille « {ws.title} » : colonnes manquantes {manquantes}")
    idx = {c: entetes.index(c) for c in colonnes}
    res = []
    for n, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        d = {c: row[i] if i < len(row) else None for c, i in idx.items()}
        if _texte(d["reference"]):
            res.append((n, d))
    return res


def importer_execution(chemin: Path, session: Session) -> RapportExecution:
    wb = openpyxl.load_workbook(chemin, data_only=True)
    manquantes = [f for f in FEUILLES if f not in wb.sheetnames]
    if manquantes:
        raise FormatInattendu(f"Feuilles manquantes : {manquantes}")
    rapport = RapportExecution()
    source = chemin.name

    def marche(ref: str) -> Marche | None:
        return session.scalar(select(Marche).where(Marche.reference == ref))

    # 1. Fiches marchés
    for n, d in _lignes(wb["Marchés"], FEUILLES["Marchés"]):
        try:
            ref = _texte(d["reference"])
            m = marche(ref)
            if m is None:
                m = Marche(reference=ref, objet=_texte(d["objet"]) or ref, source_fichier=source, source_ligne=n)
                session.add(m)
                rapport.marches_crees += 1
            else:
                rapport.marches_completes += 1
            valeurs = {
                "objet": _texte(d["objet"]), "nature": _texte(d["nature"]), "titulaire": _texte(d["titulaire"]),
                "mode_passation": _texte(d["mode_passation"]), "montant_contrat": _decimal(d["montant_contrat_ttc"]),
                "montant_ht": _decimal(d["montant_ht"]),
                "duree_contractuelle_j": int(d["duree_contractuelle_j"]) if d["duree_contractuelle_j"] not in (None, "") else None,
                "taux_penalite": _texte(d["taux_penalite"]), "date_signature": _date(d["date_signature"]),
                "date_soumission_reglement_definitif": _date(d["date_soumission_reglement_definitif"]),
            }
            for k, v in valeurs.items():
                if v is not None:
                    setattr(m, k, v)
            if (_texte(d["demo"]) or "").lower() in ("oui", "yes", "1", "true"):
                m.demo = True
        except ValueError as e:
            rapport.erreurs.append(f"Marchés, ligne {n} : {e}")
    session.flush()

    # 2. Événements d'exécution
    def charger(feuille: str, modele, construire):
        lignes = _lignes(wb[feuille], FEUILLES[feuille])
        par_marche: dict[str, list] = {}
        for n, d in lignes:
            par_marche.setdefault(_texte(d["reference"]), []).append((n, d))
        total = 0
        for ref, items in par_marche.items():
            m = marche(ref)
            if m is None:
                rapport.erreurs.append(f"{feuille} : référence inconnue « {ref} » (à déclarer dans la feuille Marchés)")
                continue
            for ancien in session.scalars(select(modele).where(modele.marche_id == m.id)):
                session.delete(ancien)
            for n, d in items:
                try:
                    obj = construire(d)
                    obj.marche_id, obj.source = m.id, f"{source}, {feuille} ligne {n}"
                    session.add(obj)
                    total += 1
                except ValueError as e:
                    rapport.erreurs.append(f"{feuille}, ligne {n} : {e}")
        rapport.evenements[feuille] = total

    def os_(d):
        t = (_texte(d["type"]) or "").lower()
        if t not in TYPES_OS:
            raise ValueError(f"type d'OS « {t} » invalide ({', '.join(sorted(TYPES_OS))})")
        return OrdreService(type=t, date=_date(d["date"]), reference_piece=_texte(d["reference_piece"]), observation=_texte(d["observation"]))

    def situation(d):
        return SituationAvancement(date=_date(d["date"]), avancement_physique_pct=_decimal(d["avancement_physique_pct"]),
                                   avancement_financier_pct=_decimal(d["avancement_financier_pct"]), observation=_texte(d["observation"]))

    def decompte(d):
        return Decompte(numero=int(d["numero"]), montant_ttc=_decimal(d["montant_ttc"]), date_depot=_date(d["date_depot"]),
                        date_constatation=_date(d["date_constatation"]), date_mandatement=_date(d["date_mandatement"]),
                        date_paiement=_date(d["date_paiement"]))

    def reception(d):
        t = (_texte(d["type"]) or "").lower()
        if t not in TYPES_RECEPTION:
            raise ValueError(f"type de réception « {t} » invalide (provisoire, definitive)")
        return Reception(type=t, date=_date(d["date"]), reserves=_texte(d["reserves"]))

    charger("Ordres de service", OrdreService, os_)
    charger("Situations", SituationAvancement, situation)
    charger("Décomptes", Decompte, decompte)
    charger("Réceptions", Reception, reception)
    session.commit()
    return rapport
