"""Calcul des échéances à partir du référentiel des délais."""
from datetime import date

from pydantic import BaseModel

from nejah.regles.calendrier import calendrier_valide, decaler
from nejah.regles.referentiel import Justification, justification, regles


class Echeance(BaseModel):
    delai_id: str
    libelle: str
    declencheur: str
    date_declencheur: date
    echeance: date
    jours_restants: int | None
    statut: str  # "a_venir" | "aujourd_hui" | "depasse"
    justification: Justification


def lister_delais() -> dict[str, dict]:
    return regles()["delais"]


def calculer_echeance(delai_id: str, date_declencheur: date, aujourd_hui: date | None = None) -> Echeance:
    delais = lister_delais()
    if delai_id not in delais:
        raise ValueError(f"Délai inconnu : {delai_id}")
    d = delais[delai_id]
    if not d.get("actif", True):
        raise ValueError(f"Le délai « {d['libelle']} » est inactif : {d.get('note', 'validation requise')}")

    echeance = decaler(date_declencheur, d["duree"], d["unite"], d["sens"])
    avertissements = [d["note"]] if d.get("note") else []
    if d["unite"] == "ouvrables" and not calendrier_valide():
        avertissements.append("Calendrier des jours fériés non encore validé par l'AFI.")

    sens = "après" if d["sens"] == "apres" else "avant"
    formule = (f"{d['duree']} jours {d['unite']} {sens} le {date_declencheur:%d/%m/%Y} "
               f"(jour de l'événement non compté) = {echeance:%d/%m/%Y}")

    jours_restants, statut = None, "a_venir"
    if aujourd_hui is not None:
        jours_restants = (echeance - aujourd_hui).days
        statut = "depasse" if jours_restants < 0 else "aujourd_hui" if jours_restants == 0 else "a_venir"

    return Echeance(
        delai_id=delai_id,
        libelle=d["libelle"],
        declencheur=d["declencheur"],
        date_declencheur=date_declencheur,
        echeance=echeance,
        jours_restants=jours_restants,
        statut=statut,
        justification=justification(d["source"], d["categorie"], formule, d.get("a_verifier", False), avertissements),
    )
