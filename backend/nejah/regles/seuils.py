"""Vérification de l'éligibilité à la procédure simplifiée (article 50).

Nejah ne conclut jamais sur le seul intitulé du besoin : la nature du marché et
la valeur estimée TTC sont obligatoires. Le choix final reste à l'acheteur public.
"""
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from pydantic import BaseModel

from nejah.regles.referentiel import Justification, dt, justification, regles


class ResultatProcedure(BaseModel):
    categorie: str
    categorie_libelle: str
    montant_ttc: Decimal
    position: str  # "sous_le_seuil" | "procedure_simplifiee" | "au_dessus"
    conclusion: str
    organe_propose: str | None
    justification: Justification


def verifier_procedure(categorie: str, montant_ttc: Decimal) -> ResultatProcedure:
    conf = regles()["seuils_procedure_simplifiee"]
    if categorie not in conf["categories"]:
        raise ValueError(f"Catégorie inconnue : {categorie}. Valeurs possibles : {', '.join(conf['categories'])}")
    if montant_ttc <= 0:
        raise ValueError("La valeur estimée TTC doit être strictement positive.")

    cat = conf["categories"][categorie]
    mini, maxi = Decimal(cat["min"]), Decimal(cat["max"])
    avertissements = [conf["note"], "Proposition à valider par l'acheteur public : Nejah ne choisit pas la procédure."]

    if montant_ttc < mini:
        position = "sous_le_seuil"
        conclusion = (f"Montant inférieur au seuil bas de l'article 50 ({dt(mini, 0)} DT) pour « {cat['libelle']} ». "
                      "Les règles applicables aux achats en dessous de ce seuil doivent être vérifiées dans la version "
                      "consolidée et le manuel de procédures AFI.")
        organe = None
    elif montant_ttc <= maxi:
        position = "procedure_simplifiee"
        conclusion = (f"Le montant entre dans la fourchette de l'article 50 ({dt(mini, 0)} à {dt(maxi, 0)} DT TTC) : "
                      "la procédure simplifiée est envisageable, selon les modalités fixées par l'acheteur public (art. 51).")
        organe = "Commission d'achats spécifique aux marchés à procédure simplifiée (art. 51)"
    else:
        position = "au_dessus"
        conclusion = (f"Le montant dépasse le plafond de l'article 50 ({dt(maxi, 0)} DT TTC) : appel d'offres "
                      "(art. 52 et suivants). La commission de contrôle compétente dépend des seuils de compétence en vigueur.")
        organe = "Commission d'ouverture des offres, commission d'évaluation, puis commission de contrôle compétente"

    formule = f"{dt(mini, 0)} ≤ montant TTC ≤ {dt(maxi, 0)} ⇒ procédure simplifiée ; montant = {dt(montant_ttc, 0)} DT"
    return ResultatProcedure(
        categorie=categorie,
        categorie_libelle=cat["libelle"],
        montant_ttc=montant_ttc,
        position=position,
        conclusion=conclusion,
        organe_propose=organe,
        justification=justification(conf["article"], "reglementaire", formule, conf.get("a_verifier", False), avertissements),
    )


class TranchePrixUnitaire(BaseModel):
    position: str
    prix_unitaire_ttc_min: Decimal | None
    prix_unitaire_ttc_max: Decimal | None
    libelle: str


class ResultatSeuilsParUnite(BaseModel):
    categorie: str
    categorie_libelle: str
    quantite: int
    tranches: list[TranchePrixUnitaire]
    justification: Justification


def seuils_par_unite(categorie: str, quantite: int) -> ResultatSeuilsParUnite:
    """Traduit les seuils de l'article 50 en prix unitaire TTC, quand seule la quantité est connue.

    Permet à l'utilisateur de se situer sans que Nejah invente un prix.
    """
    conf = regles()["seuils_procedure_simplifiee"]
    if categorie not in conf["categories"]:
        raise ValueError(f"Catégorie inconnue : {categorie}. Valeurs possibles : {', '.join(conf['categories'])}")
    if quantite <= 0:
        raise ValueError("La quantité doit être strictement positive.")
    cat = conf["categories"][categorie]
    q = Decimal(quantite)
    millime = Decimal("0.001")
    # Arrondis vers l'intérieur de la fourchette : prix × quantité reste toujours dans les bornes de l'article 50.
    mini = (Decimal(cat["min"]) / q).quantize(millime, ROUND_CEILING)
    maxi = (Decimal(cat["max"]) / q).quantize(millime, ROUND_FLOOR)
    tranches = [
        TranchePrixUnitaire(position="sous_le_seuil", prix_unitaire_ttc_min=None, prix_unitaire_ttc_max=mini,
                            libelle=f"Moins de {dt(mini, 3)} DT TTC par unité : total sous le seuil de l'article 50"),
        TranchePrixUnitaire(position="procedure_simplifiee", prix_unitaire_ttc_min=mini, prix_unitaire_ttc_max=maxi,
                            libelle=f"De {dt(mini, 3)} à {dt(maxi, 3)} DT TTC par unité : procédure simplifiée envisageable (art. 50-51)"),
        TranchePrixUnitaire(position="au_dessus", prix_unitaire_ttc_min=maxi, prix_unitaire_ttc_max=None,
                            libelle=f"Plus de {dt(maxi, 3)} DT TTC par unité : appel d'offres (art. 52 et suivants)"),
    ]
    formule = (f"{dt(cat['min'], 0)} DT / {quantite} = {dt(mini, 3)} DT ; {dt(cat['max'], 0)} DT / {quantite} = {dt(maxi, 3)} DT "
               "(fourchette de l'article 50 ramenée à l'unité)")
    avertissements = [
        conf["note"],
        "La valeur à retenir est celle du besoin global TTC (toutes unités, accessoires, garantie, livraison et installation compris).",
        "Fractionnement interdit (art. 6) : un besoin récurrent dans l'année doit être estimé dans sa totalité.",
    ]
    return ResultatSeuilsParUnite(categorie=categorie, categorie_libelle=cat["libelle"], quantite=quantite, tranches=tranches,
                                  justification=justification(conf["article"], "reglementaire", formule,
                                                              conf.get("a_verifier", False), avertissements))
