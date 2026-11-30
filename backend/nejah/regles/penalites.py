"""Calcul indicatif des pénalités de retard.

Formule (note AFI) : montant HT × taux journalier × jours de retard,
plafonné à 5 % du montant final HT. Le résultat est indicatif et soumis à validation humaine.
"""
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from pydantic import BaseModel

from nejah.regles.referentiel import Justification, dt, justification, regles

MILLIME = Decimal("0.001")


class ResultatPenalites(BaseModel):
    jours_retard_bruts: int
    jours_suspension: int
    jours_retard_retenus: int
    taux_journalier: str
    penalite_brute: Decimal
    plafond: Decimal
    penalite_retenue: Decimal
    plafond_atteint: bool
    justification: Justification


def _taux(taux: str) -> Fraction:
    try:
        f = Fraction(taux.replace(" ", ""))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"Taux invalide : {taux} (format attendu : 1/600)")
    if not 0 < f < 1:
        raise ValueError("Le taux journalier doit être compris entre 0 et 1.")
    return f


def calculer_penalites(montant_ht: Decimal, montant_final_ht: Decimal, taux: str,
                       jours_retard: int, jours_suspension: int = 0) -> ResultatPenalites:
    conf = regles()["penalites"]
    if montant_ht <= 0 or montant_final_ht <= 0:
        raise ValueError("Les montants doivent être strictement positifs.")
    if jours_retard < 0 or jours_suspension < 0:
        raise ValueError("Les nombres de jours ne peuvent pas être négatifs.")

    t = _taux(taux)
    retenus = max(jours_retard - jours_suspension, 0)
    brute = (montant_ht * t.numerator / t.denominator * retenus).quantize(MILLIME, ROUND_HALF_UP)
    plafond = (montant_final_ht * Decimal(conf["plafond_pourcentage"]) / 100).quantize(MILLIME, ROUND_HALF_UP)
    retenue = min(brute, plafond)

    formule = (f"{dt(montant_ht, 3)} × {t.numerator}/{t.denominator} × {retenus} j = {dt(brute, 3)} DT ; "
               f"plafond {conf['plafond_pourcentage']} % × {dt(montant_final_ht, 3)} = {dt(plafond, 3)} DT ; "
               f"pénalité retenue = {dt(retenue, 3)} DT")
    avertissements = [
        "Calcul indicatif : à valider par le service habilité au regard du marché et du CCAG applicable.",
        "Les suspensions ne sont déduites que si elles sont justifiées par une pièce datée et validée.",
    ]
    return ResultatPenalites(
        jours_retard_bruts=jours_retard,
        jours_suspension=jours_suspension,
        jours_retard_retenus=retenus,
        taux_journalier=f"{t.numerator}/{t.denominator}",
        penalite_brute=brute,
        plafond=plafond,
        penalite_retenue=retenue,
        plafond_atteint=brute > plafond,
        justification=justification(conf["source"], conf["categorie"], formule, False, avertissements),
    )
