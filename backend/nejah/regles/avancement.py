"""Analyse de l'écart entre avancement physique et délai consommé.

Exemple du jury : 40 % réalisés pour 65 % du délai écoulé.
Les seuils d'alerte sont des paramètres de pilotage, sans valeur juridique.
"""
from decimal import Decimal

from pydantic import BaseModel

from nejah.regles.referentiel import Justification, justification, regles


class ResultatAvancement(BaseModel):
    avancement_pct: float
    delai_ecoule_pct: float
    ecart_points: float
    indice_performance: float | None
    niveau: str  # "conforme" | "vigilance" | "critique"
    duree_projetee_pct: float | None
    retard_projete_jours: int | None
    lecture: str
    justification: Justification


def analyser_avancement(avancement_pct: float, delai_ecoule_pct: float,
                        duree_contractuelle_jours: int | None = None) -> ResultatAvancement:
    if not 0 <= avancement_pct <= 100 or not 0 <= delai_ecoule_pct <= 200:
        raise ValueError("Pourcentages hors bornes (avancement 0-100, délai écoulé 0-200).")
    conf = regles()["alertes_avancement"]

    ecart = round(delai_ecoule_pct - avancement_pct, 2)
    indice = round(avancement_pct / delai_ecoule_pct, 3) if delai_ecoule_pct > 0 else None
    niveau = ("critique" if ecart >= conf["ecart_critique_points"]
              else "vigilance" if ecart >= conf["ecart_vigilance_points"] else "conforme")

    duree_proj = retard_j = None
    if avancement_pct > 0 and delai_ecoule_pct > 0:
        duree_proj = round(delai_ecoule_pct * 100 / avancement_pct, 1)
        if duree_contractuelle_jours:
            retard_j = max(round(duree_contractuelle_jours * (duree_proj - 100) / 100), 0)

    lecture = (f"{avancement_pct:g} % réalisés pour {delai_ecoule_pct:g} % du délai consommé : "
               f"écart de {ecart:g} points (niveau {niveau}).")
    if indice is not None:
        lecture += f" Rythme réel = {indice:.0%} du rythme prévu."
    if duree_proj is not None and duree_proj > 100:
        lecture += f" Au rythme actuel, le marché nécessiterait {duree_proj:g} % du délai contractuel"
        lecture += f", soit environ {retard_j} jours de retard." if retard_j is not None else "."

    formule = (f"écart = {delai_ecoule_pct:g} − {avancement_pct:g} = {ecart:g} pts ; "
               f"seuils : vigilance ≥ {conf['ecart_vigilance_points']}, critique ≥ {conf['ecart_critique_points']} ; "
               "durée projetée = délai écoulé × 100 / avancement (hypothèse de rythme constant)")
    return ResultatAvancement(
        avancement_pct=avancement_pct,
        delai_ecoule_pct=delai_ecoule_pct,
        ecart_points=ecart,
        indice_performance=indice,
        niveau=niveau,
        duree_projetee_pct=duree_proj,
        retard_projete_jours=retard_j,
        lecture=lecture,
        justification=justification(conf["source"], conf["categorie"], formule, True,
                                    ["Projection linéaire indicative : à confronter au planning et aux ordres de service."]),
    )
