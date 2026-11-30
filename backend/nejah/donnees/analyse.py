"""Phase de chaque marché, alertes sourcées et indicateurs de pilotage.

Tous les calculs passent par le moteur de règles : chaque alerte porte sa source, sa catégorie
et sa formule. Les identités des titulaires et les montants ne sont exposés qu'après la décision
du Conseil d'administration (résultats publiables, art. 73) : avant, ils restent masqués.
"""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from nejah.agent.suggestions import recommandation
from nejah.donnees import db
from nejah.donnees.execution import etat_execution
from nejah.donnees.modeles import Marche
from nejah.regles.delais import calculer_echeance
from nejah.regles.referentiel import justification, regles

PHASES = {
    "programme": "Programmé",
    "publie": "Publié – ouverture à venir",
    "en_evaluation": "En évaluation des offres",
    "rapport_evalue": "Rapport d'évaluation reçu",
    "en_commission": "Soumis à la commission de contrôle",
    "attente_ca": "Avis favorable de la commission – en attente du CA",
    "attente_signature": "Approuvé par le CA – en attente de signature",
    "contrat_signe": "Contrat signé",
    "contrat_enregistre": "Contrat enregistré",
    "en_execution": "En exécution",
    "execution_arretee": "Exécution arrêtée (délai suspendu)",
    "reception_provisoire": "Réception provisoire prononcée",
    "reception_definitive": "Réception définitive prononcée",
    "infructueux": "Infructueux",
}
PHASES_PUBLIQUES = {"attente_signature", "contrat_signe", "contrat_enregistre", "en_execution",
                    "execution_arretee", "reception_provisoire", "reception_definitive"}
PHASES_OFFRES_ENGAGEES = {"en_evaluation", "rapport_evalue", "en_commission", "attente_ca", "attente_signature"}
NIVEAUX = {"critique": 3, "vigilance": 2, "info": 1}
MODES = {"normale": "Procédure normale (appel d'offres)", "simplifiee": "Procédure simplifiée", "cadre": "Marché-cadre"}


def phase(m: Marche, aujourd_hui: date) -> str:
    if m.infructueux:
        return "infructueux"
    ex = etat_execution(m, aujourd_hui)
    if ex:
        return {"en_cours": "en_execution", "arrete": "execution_arretee",
                "reception_provisoire": "reception_provisoire", "reception_definitive": "reception_definitive"}[ex["statut"]]
    if m.date_enregistrement:
        return "contrat_enregistre"
    if m.date_signature:
        return "contrat_signe"
    if m.date_ca and m.avis_ca:
        return "attente_signature"
    if m.avis_commission:
        return "attente_ca"
    if m.date_soumission_commission:
        return "en_commission"
    if m.date_rapport_evaluation:
        return "rapport_evalue"
    if m.date_ouverture and m.date_ouverture.date() <= aujourd_hui:
        return "en_evaluation"
    if m.date_insertion_tuneps or m.date_ouverture:
        return "publie"
    return "programme"


def _alerte(code: str, niveau: str, message: str, j) -> dict:
    return {"code": code, "niveau": niveau, "message": message, "justification": j.model_dump(mode="json")}


def alertes(m: Marche, aujourd_hui: date) -> list[dict]:
    p = phase(m, aujourd_hui)
    conf = regles()["alertes_procedure"]
    res: list[dict] = []

    # 1. Validité des offres (J120) tant que le contrat n'est pas signé
    if p in PHASES_OFFRES_ENGAGEES and m.date_ouverture:
        e = calculer_echeance("validite_offres_j120", m.date_ouverture.date() + timedelta(days=1), aujourd_hui)
        if e.jours_restants < 0:
            res.append(_alerte("validite_expiree", "critique",
                               f"Validité des offres expirée depuis {-e.jours_restants} jours (J120 = {e.echeance:%d/%m/%Y}) "
                               "et contrat non signé : vérifier la prorogation de validité auprès du titulaire.", e.justification))
        elif e.jours_restants <= conf["vigilance_validite_jours"]:
            res.append(_alerte("validite_proche", "vigilance",
                               f"Validité des offres expire dans {e.jours_restants} jours (J120 = {e.echeance:%d/%m/%Y}).", e.justification))

    # 2. Dépouillement / rapport d'évaluation (pratique de suivi AFI, indicatif)
    if p == "en_evaluation" and m.date_envoi_evaluation:
        jours = (aujourd_hui - m.date_envoi_evaluation).days
        seuil = conf["depouillement_jours"]
        if jours > seuil:
            niveau = "critique" if jours > 2 * seuil else "vigilance"
            res.append(_alerte("rapport_en_retard", niveau,
                               f"Rapport d'évaluation non reçu {jours} jours après l'envoi pour évaluation (repère de suivi : {seuil} jours).",
                               justification(conf["source"], "indicatif",
                                             f"{aujourd_hui:%d/%m/%Y} − {m.date_envoi_evaluation:%d/%m/%Y} = {jours} j > {seuil} j",
                                             True, ["Le délai interne de 15 jours n'est pas un délai du décret : note DG à fournir."])))

    # 3. Avis de la commission de contrôle (art. 72)
    if p == "en_commission" and m.date_soumission_commission:
        e = calculer_echeance("avis_commission_controle", m.date_soumission_commission, aujourd_hui)
        if e.statut == "depasse":
            res.append(_alerte("avis_commission_en_retard", "vigilance",
                               f"Avis de la commission attendu depuis le {e.echeance:%d/%m/%Y} (20 jours à compter d'un dossier complet).",
                               e.justification))

    # 4. Attente de signature après décision du CA (indicatif)
    if p == "attente_signature" and m.date_ca:
        jours = (aujourd_hui - m.date_ca).days
        if jours >= conf["attente_signature_vigilance_jours"]:
            niveau = "critique" if jours >= conf["attente_signature_critique_jours"] else "vigilance"
            res.append(_alerte("signature_en_attente", niveau,
                               f"Contrat non signé {jours} jours après l'approbation du CA du {m.date_ca:%d/%m/%Y}.",
                               justification(conf["source"], "indicatif",
                                             f"{aujourd_hui:%d/%m/%Y} − {m.date_ca:%d/%m/%Y} = {jours} j "
                                             f"(vigilance ≥ {conf['attente_signature_vigilance_jours']} j, critique ≥ {conf['attente_signature_critique_jours']} j)")))

    # 5. Exécution : délais, avancement, décomptes, réceptions, règlement définitif
    ex = etat_execution(m, aujourd_hui)
    if ex:
        res.extend(ex["alertes"])

    # 6. Ouverture imminente : convocation de la commission d'ouverture (art. 58)
    if p == "publie" and m.date_ouverture and 0 <= (m.date_ouverture.date() - aujourd_hui).days <= 7:
        e = calculer_echeance("convocation_commission_ouverture", m.date_ouverture.date(), aujourd_hui)
        res.append(_alerte("ouverture_imminente", "info",
                           f"Ouverture des offres le {m.date_ouverture:%d/%m/%Y} : convocation des membres au plus tard le {e.echeance:%d/%m/%Y}.",
                           e.justification))
    for a in res:
        a.update(recommandation(a["code"], m.reference))
    return res


def niveau_global(liste: list[dict]) -> str:
    return max((a["niveau"] for a in liste), key=lambda n: NIVEAUX[n], default="conforme")


def fiche(m: Marche, aujourd_hui: date, avec_alertes: bool = True) -> dict:
    p = phase(m, aujourd_hui)
    publique = p in PHASES_PUBLIQUES
    d = {
        "reference": m.reference,
        "objet": m.objet,
        "mode_passation": MODES.get(m.mode_passation or "", m.mode_passation),
        "phase": p,
        "phase_libelle": PHASES[p],
        "duree_contractuelle_j": m.duree_contractuelle_j,
        "date_ouverture": m.date_ouverture.date().isoformat() if m.date_ouverture else None,
        "date_ca": m.date_ca.isoformat() if m.date_ca else None,
        "titulaire": m.titulaire if publique else ("masqué avant décision du CA" if m.titulaire else None),
        "montant_contrat_dt": float(m.montant_contrat) if (publique and m.montant_contrat is not None) else None,
        "source": f"{m.source_fichier}, ligne {m.source_ligne}" if m.source_fichier else None,
        "demo": bool(m.demo),
    }
    if avec_alertes:
        d["alertes"] = alertes(m, aujourd_hui)
        d["niveau"] = niveau_global(d["alertes"])
    return d


def _avec_execution(requete):
    return requete.options(selectinload(Marche.ordres_service), selectinload(Marche.situations),
                           selectinload(Marche.decomptes), selectinload(Marche.receptions))


def _tous() -> list[Marche]:
    with db.Session() as s:
        return list(s.scalars(_avec_execution(select(Marche)).order_by(Marche.id)))


def marches_critiques(limite: int = 10, aujourd_hui: date | None = None) -> dict:
    jour = aujourd_hui or date.today()
    fiches = [fiche(m, jour) for m in _tous()]
    alertes_ = [f for f in fiches if f["niveau"] in ("critique", "vigilance")]
    alertes_.sort(key=lambda f: (-NIVEAUX[f["niveau"]], -len(f["alertes"]), -(f["montant_contrat_dt"] or 0)))
    montant_risque = sum(f["montant_contrat_dt"] or 0 for f in alertes_ if f["niveau"] == "critique" and not f["demo"])
    return {
        "date_analyse": jour.isoformat(),
        "nb_marches_analyses": len(fiches),
        "nb_demo": sum(f["demo"] for f in fiches),
        "nb_critiques": sum(f["niveau"] == "critique" for f in fiches),
        "nb_vigilance": sum(f["niveau"] == "vigilance" for f in fiches),
        "montant_critique_dt": round(montant_risque, 3),
        "marches": alertes_[:limite],
        "methode": "Alertes calculées par le moteur de règles à partir des données importées ; chaque alerte précise "
                   "sa source et sa formule. Les marchés marqués demo sont FICTIFS (démonstration) et exclus des montants.",
    }


def rechercher_marches(texte: str | None = None, phase_: str | None = None, mode: str | None = None,
                       aujourd_hui: date | None = None) -> dict:
    jour = aujourd_hui or date.today()
    res = []
    for m in _tous():
        if texte and texte.lower() not in f"{m.reference} {m.objet} {m.titulaire or ''}".lower():
            continue
        if mode and m.mode_passation != mode:
            continue
        f = fiche(m, jour)
        if phase_ and f["phase"] != phase_:
            continue
        res.append(f)
    return {"nombre": len(res), "marches": res[:40]}


def detail_marche(reference: str, aujourd_hui: date | None = None) -> dict:
    jour = aujourd_hui or date.today()
    with db.Session() as s:
        m = s.scalar(_avec_execution(select(Marche)).where(Marche.reference == reference.strip()))
    if m is None:
        raise ValueError(f"Aucun marché avec la référence « {reference} ».")
    f = fiche(m, jour)
    echeances = []
    if m.date_ouverture and f["phase"] in PHASES_OFFRES_ENGAGEES:
        base = m.date_ouverture.date() + timedelta(days=1)
        for d in ("validite_offres_j60", "validite_offres_j90", "validite_offres_j120"):
            e = calculer_echeance(d, base, jour)
            echeances.append({"libelle": e.libelle, "echeance": e.echeance.isoformat(), "jours_restants": e.jours_restants,
                              "justification": e.justification.model_dump(mode="json")})
    f["echeances"] = echeances
    f["situation_suivi_afi"] = m.situation
    f["execution"] = etat_execution(m, jour)
    return f


def tableau_de_bord(aujourd_hui: date | None = None) -> dict:
    jour = aujourd_hui or date.today()
    marches = _tous()
    fiches = [fiche(m, jour) for m in marches]
    par_phase: dict[str, int] = {}
    for f in fiches:
        par_phase[f["phase_libelle"]] = par_phase.get(f["phase_libelle"], 0) + 1
    attribues = [m for m, f in zip(marches, fiches) if f["phase"] in PHASES_PUBLIQUES and m.montant_contrat and not m.demo]
    delais_publication = [(m.date_ouverture.date() - m.date_insertion_tuneps).days
                          for m in marches if m.date_ouverture and m.date_insertion_tuneps]
    delais_evaluation = [(m.date_rapport_evaluation - m.date_envoi_evaluation).days
                         for m in marches if m.date_rapport_evaluation and m.date_envoi_evaluation]
    moy = lambda xs: round(sum(xs) / len(xs), 1) if xs else None  # noqa: E731
    return {
        "date_analyse": jour.isoformat(),
        "nb_marches_et_lots": len(fiches),
        "nb_demo": sum(f["demo"] for f in fiches),
        "par_phase": par_phase,
        "phases": [{"code": code, "libelle": lib, "nombre": sum(f["phase"] == code for f in fiches)}
                   for code, lib in PHASES.items()],
        "nb_infructueux": sum(f["phase"] == "infructueux" for f in fiches),
        "taux_infructuosite_pct": round(100 * sum(f["phase"] == "infructueux" for f in fiches) / len(fiches), 1) if fiches else 0,
        "montant_total_approuve_dt": float(sum((m.montant_contrat for m in attribues), Decimal(0))),
        "nb_critiques": sum(f["niveau"] == "critique" for f in fiches),
        "nb_vigilance": sum(f["niveau"] == "vigilance" for f in fiches),
        "delai_moyen_insertion_ouverture_j": moy(delais_publication),
        "delai_moyen_evaluation_j": moy(delais_evaluation),
        "source": "Tableau de suivi AFI importé ; indicateurs calculés par le moteur de règles.",
    }
