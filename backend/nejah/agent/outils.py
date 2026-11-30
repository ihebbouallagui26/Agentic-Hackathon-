"""Outils mis à disposition du moteur d'IA : ils appellent le moteur de règles déterministe.

L'IA ne calcule jamais elle-même un seuil, une échéance ou une pénalité : elle appelle ces outils
et reprend leurs résultats tels quels. Ajouter un outil = ajouter une entrée dans OUTILS.
"""
from datetime import date
from decimal import Decimal
from typing import Callable

from sqlalchemy.exc import SQLAlchemyError

from nejah.documents import en_markdown
from nejah.documents.offres import comparer_offres, verifier_dossier
from nejah.donnees import analyse
from nejah.regles.avancement import analyser_avancement
from nejah.regles.delais import calculer_echeance, lister_delais
from nejah.regles.penalites import calculer_penalites
from nejah.regles.referentiel import regles
from nejah.regles.seuils import seuils_par_unite, verifier_procedure


def _categories() -> list[str]:
    return list(regles()["seuils_procedure_simplifiee"]["categories"])


def _delais_actifs() -> list[str]:
    return [k for k, v in lister_delais().items() if v.get("actif", True)]


def _date(texte: str | None) -> date | None:
    return date.fromisoformat(texte) if texte else None


def _lister_delais() -> dict:
    return {k: {c: v.get(c) for c in ("libelle", "categorie", "source", "declencheur", "duree", "unite", "sens", "actif", "note")}
            for k, v in lister_delais().items()}


# nom -> (description, schéma JSON des paramètres, fonction)
OUTILS: dict[str, tuple[str, dict, Callable[..., object]]] = {
    "verifier_procedure": (
        "Vérifie, selon l'article 50 du décret 2014-1039, si un achat relève de la procédure simplifiée "
        "à partir de sa catégorie et de sa valeur estimée TTC en dinars, et propose l'organe compétent.",
        {"type": "object", "properties": {
            "categorie": {"type": "string", "enum": _categories(), "description": "Nature de la commande"},
            "montant_ttc": {"type": "number", "description": "Valeur estimée TTC en dinars tunisiens"},
        }, "required": ["categorie", "montant_ttc"]},
        lambda categorie, montant_ttc: verifier_procedure(categorie, Decimal(str(montant_ttc))),
    ),
    "seuils_par_unite": (
        "Quand la quantité est connue mais pas la valeur estimée TTC, traduit les seuils de l'article 50 en prix "
        "unitaire TTC (ex. 50 ordinateurs : à partir de quel prix par poste on change de procédure). Ne remplace pas "
        "l'estimation du besoin, qui reste à fournir par les services.",
        {"type": "object", "properties": {
            "categorie": {"type": "string", "enum": _categories(), "description": "Nature de la commande"},
            "quantite": {"type": "integer", "description": "Nombre d'unités à acquérir"},
        }, "required": ["categorie", "quantite"]},
        lambda categorie, quantite: seuils_par_unite(categorie, int(quantite)),
    ),
    "lister_delais": (
        "Liste les délais connus du référentiel (réglementaires, contractuels, internes AFI, indicatifs) "
        "avec leur source, leur événement déclencheur et leur durée.",
        {"type": "object", "properties": {}},
        _lister_delais,
    ),
    "calculer_echeance": (
        "Calcule la date d'échéance d'un délai du référentiel à partir de la date de son événement déclencheur.",
        {"type": "object", "properties": {
            "delai_id": {"type": "string", "enum": _delais_actifs(), "description": "Identifiant du délai"},
            "date_declencheur": {"type": "string", "description": "Date de l'événement déclencheur, format AAAA-MM-JJ"},
            "aujourd_hui": {"type": "string", "description": "Date du jour AAAA-MM-JJ, pour savoir si l'échéance est dépassée"},
        }, "required": ["delai_id", "date_declencheur"]},
        lambda delai_id, date_declencheur, aujourd_hui=None: calculer_echeance(delai_id, _date(date_declencheur), _date(aujourd_hui)),
    ),
    "calculer_penalites": (
        "Calcule de façon indicative les pénalités de retard : montant HT × taux journalier × jours de retard, "
        "plafonné à 5 % du montant final HT.",
        {"type": "object", "properties": {
            "montant_ht": {"type": "number", "description": "Montant du marché hors TVA, en dinars"},
            "montant_final_ht": {"type": "number", "description": "Montant final du marché hors TVA (base du plafond)"},
            "taux": {"type": "string", "description": "Taux journalier prévu au marché, ex. 1/1000"},
            "jours_retard": {"type": "integer", "description": "Nombre de jours de retard"},
            "jours_suspension": {"type": "integer", "description": "Jours de suspension justifiés par pièce validée"},
        }, "required": ["montant_ht", "montant_final_ht", "taux", "jours_retard"]},
        lambda montant_ht, montant_final_ht, taux, jours_retard, jours_suspension=0: calculer_penalites(
            Decimal(str(montant_ht)), Decimal(str(montant_final_ht)), str(taux), int(jours_retard), int(jours_suspension)),
    ),
    "analyser_avancement": (
        "Analyse l'écart entre l'avancement physique d'un marché et la part du délai contractuel écoulée, "
        "et projette le retard au rythme actuel.",
        {"type": "object", "properties": {
            "avancement_pct": {"type": "number", "description": "Avancement physique en %"},
            "delai_ecoule_pct": {"type": "number", "description": "Part du délai contractuel écoulée en %"},
            "duree_contractuelle_jours": {"type": "integer", "description": "Durée contractuelle totale en jours, si connue"},
        }, "required": ["avancement_pct", "delai_ecoule_pct"]},
        lambda avancement_pct, delai_ecoule_pct, duree_contractuelle_jours=None: analyser_avancement(
            float(avancement_pct), float(delai_ecoule_pct), int(duree_contractuelle_jours) if duree_contractuelle_jours else None),
    ),
}


OUTILS.update({
    "marches_critiques": (
        "Analyse tous les marchés de l'AFI enregistrés dans la base (tableau de suivi importé) et renvoie les plus "
        "critiques avec leurs alertes sourcées : validité des offres expirée, rapport d'évaluation en retard, "
        "contrat non signé après approbation du CA, retard d'exécution, etc. À utiliser pour toute demande de "
        "synthèse, de marchés à risque ou de priorités pour la Direction Générale.",
        {"type": "object", "properties": {
            "limite": {"type": "integer", "description": "Nombre maximal de marchés renvoyés (défaut 10)"},
        }},
        lambda limite=10: analyse.marches_critiques(int(limite)),
    ),
    "tableau_de_bord": (
        "Indicateurs consolidés du portefeuille de marchés de l'AFI : nombre par phase, infructueux, montants "
        "approuvés, alertes, délais moyens de publication et d'évaluation.",
        {"type": "object", "properties": {}},
        lambda: analyse.tableau_de_bord(),
    ),
    "rechercher_marches": (
        "Recherche des marchés de l'AFI dans la base par mot-clé (référence, objet, titulaire), phase ou mode de passation.",
        {"type": "object", "properties": {
            "texte": {"type": "string", "description": "Mot-clé, ex. « Kondar », « 07/2026 », « تهيئة »"},
            "phase": {"type": "string", "enum": list(analyse.PHASES), "description": "Phase du marché"},
            "mode": {"type": "string", "enum": ["normale", "simplifiee", "cadre"], "description": "Mode de passation"},
        }},
        lambda texte=None, phase=None, mode=None: analyse.rechercher_marches(texte, phase, mode),
    ),
    "detail_marche": (
        "Fiche complète d'un marché à partir de sa référence exacte (ex. « 02/2026 ») : phase, dates, alertes, "
        "échéances J60/J90/J120 de validité des offres et, s'il est en exécution, suivi d'exécution complet "
        "(ordres de service, suspensions, délai consommé, avancement, décomptes, réceptions, pénalités indicatives).",
        {"type": "object", "properties": {
            "reference": {"type": "string", "description": "Référence du marché telle qu'elle figure dans la base"},
        }, "required": ["reference"]},
        lambda reference: analyse.detail_marche(reference),
    ),
})


OUTILS.update({
    "verifier_dossier": (
        "Contrôle la liste des pièces reçues dans un dossier d'offre (caution provisoire, soumission, attestations, "
        "offre technique et financière) et signale celles qui manquent. Sans liste, rappelle les pièces à contrôler.",
        {"type": "object", "properties": {
            "texte": {"type": "string", "description": "Liste des pièces reçues, telle que donnée par l'utilisateur"},
        }, "required": ["texte"]},
        lambda texte: {"analyse": en_markdown(verifier_dossier(texte))},
    ),
    "comparer_offres": (
        "Prépare pour la commission d'évaluation un tableau de comparaison des offres (montants, conformité déclarée, "
        "écart à l'estimation, offres potentiellement anormalement basses). Ne propose jamais d'attribution.",
        {"type": "object", "properties": {
            "texte": {"type": "string", "description": "Offres sous la forme « A : 152 000 DT ; B : 139 500 DT non conforme »"},
            "estimation": {"type": "number", "description": "Estimation de l'administration en dinars, si connue"},
        }, "required": ["texte"]},
        lambda texte, estimation=None: {"analyse": en_markdown(comparer_offres(texte, float(estimation) if estimation else None))},
    ),
})


def declarations(noms: list[str] | None = None) -> list[dict]:
    return [{"name": n, "description": d, "parameters": p}
            for n, (d, p, _) in OUTILS.items() if noms is None or n in noms]


def executer(nom: str, arguments: dict) -> dict:
    """Exécute un outil. Les erreurs sont renvoyées au moteur sous forme de données, jamais levées."""
    if nom not in OUTILS:
        return {"erreur": f"Outil inconnu : {nom}"}
    try:
        resultat = OUTILS[nom][2](**arguments)
    except (TypeError, ValueError) as e:
        return {"erreur": str(e)}
    except SQLAlchemyError:
        return {"erreur": "Base des marchés momentanément inaccessible."}
    return resultat.model_dump(mode="json") if hasattr(resultat, "model_dump") else resultat
