"""Calcul de dates en jours calendaires ou ouvrables.

Convention : le jour de l'événement déclencheur n'est pas compté (on part du lendemain
pour « après », de la veille pour « avant »). Cette convention est affichée dans la formule.
"""
from datetime import date, timedelta

from nejah.regles.referentiel import calendrier


def est_ouvrable(jour: date) -> bool:
    cal = calendrier()
    if jour.weekday() in cal.get("jours_non_ouvrables", [5, 6]):
        return False
    if jour.strftime("%m-%d") in cal.get("feries_fixes", []):
        return False
    return jour.isoformat() not in {str(d) for d in cal.get("feries_variables", [])}


def decaler(depart: date, duree: int, unite: str, sens: str) -> date:
    pas = timedelta(days=1 if sens == "apres" else -1)
    if unite == "calendaires":
        return depart + pas * duree
    if unite != "ouvrables":
        raise ValueError(f"Unité de délai inconnue : {unite}")
    jour, comptes = depart, 0
    while comptes < duree:
        jour += pas
        if est_ouvrable(jour):
            comptes += 1
    return jour


def calendrier_valide() -> bool:
    return bool(calendrier().get("valide", False))
