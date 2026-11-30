"""Suivi de l'exécution d'un marché : délais, suspensions, avancement, décomptes, réceptions, pénalités.

Tous les calculs sont déterministes et passent par le moteur de règles ; chaque alerte est sourcée.
Les pénalités affichées sont indicatives : leur application reste une décision humaine.
"""
from datetime import date, timedelta

from nejah.donnees.modeles import Marche
from nejah.regles.avancement import analyser_avancement
from nejah.regles.delais import calculer_echeance
from nejah.regles.penalites import calculer_penalites
from nejah.regles.referentiel import justification

SOURCE_MARCHE = "Pièces du marché, ordres de service et CCAG applicable"


def _alerte(code: str, niveau: str, message: str, j) -> dict:
    return {"code": code, "niveau": niveau, "message": message, "justification": j.model_dump(mode="json")}


def _suspensions(m: Marche, jour: date) -> tuple[int, date | None]:
    """Jours suspendus (arrêt -> reprise) jusqu'à `jour`, et date d'un arrêt toujours en cours."""
    total, arret = 0, None
    for os in m.ordres_service:
        if os.date > jour:
            continue
        if os.type == "arret" and arret is None:
            arret = os.date
        elif os.type == "reprise" and arret is not None:
            total += (os.date - arret).days
            arret = None
    if arret is not None:
        total += (jour - arret).days
    return total, arret


def etat_execution(m: Marche, aujourd_hui: date) -> dict | None:
    commencement = next((os.date for os in m.ordres_service if os.type == "commencement"), None)
    if commencement is None or not m.duree_contractuelle_j:
        return None
    duree = m.duree_contractuelle_j
    rp = next((r for r in m.receptions if r.type == "provisoire"), None)
    rd = next((r for r in m.receptions if r.type == "definitive"), None)
    fin_constat = rp.date if rp else aujourd_hui

    suspendus, arret_en_cours = _suspensions(m, fin_constat)
    fin_contractuelle = commencement + timedelta(days=duree + suspendus)
    ecoules = max((fin_constat - commencement).days - suspendus, 0)
    delai_ecoule_pct = round(ecoules * 100 / duree, 1)
    retard = max((fin_constat - fin_contractuelle).days, 0)
    situation = m.situations[-1] if m.situations else None

    statut = ("reception_definitive" if rd else "reception_provisoire" if rp
              else "arrete" if arret_en_cours else "en_cours")
    alertes: list[dict] = []
    formule_delai = (f"commencement {commencement:%d/%m/%Y} + {duree} j + {suspendus} j de suspension "
                     f"= fin contractuelle {fin_contractuelle:%d/%m/%Y}")
    j_delai = justification(SOURCE_MARCHE, "contractuel", formule_delai)

    # 1. Avancement physique / délai consommé (avant réception provisoire)
    if situation and not rp:
        a = analyser_avancement(float(situation.avancement_physique_pct), min(delai_ecoule_pct, 200), duree)
        if a.niveau != "conforme":
            alertes.append(_alerte("retard_execution", a.niveau,
                                   f"{a.lecture} (situation du {situation.date:%d/%m/%Y})", a.justification))

    # 2. Délai contractuel dépassé
    penalites = None
    if retard > 0:
        if m.taux_penalite and m.montant_ht:
            penalites = calculer_penalites(m.montant_ht, m.montant_ht, m.taux_penalite, retard).model_dump(mode="json")
        msg = (f"Délai contractuel dépassé de {retard} jours (fin contractuelle {fin_contractuelle:%d/%m/%Y})"
               + (" sans réception provisoire." if not rp else f" ; réception provisoire le {rp.date:%d/%m/%Y}."))
        if penalites:
            msg += f" Pénalités indicatives : {float(penalites['penalite_retenue']):,.3f} DT".replace(",", " ")
            msg += " (plafond 5 % atteint)." if penalites["plafond_atteint"] else "."
        alertes.append(_alerte("delai_depasse", "critique", msg, j_delai))

    # 3. Arrêt en cours
    if arret_en_cours:
        jours = (aujourd_hui - arret_en_cours).days
        alertes.append(_alerte("arret_en_cours", "vigilance" if jours < 60 else "critique",
                               f"Prestations arrêtées depuis le {arret_en_cours:%d/%m/%Y} ({jours} jours) : délai suspendu, "
                               "vérifier l'ordre de reprise.", j_delai))

    # 4. Circuit des décomptes (art. 101 à 103)
    delai_constat = "constatation_decompte_travaux" if m.nature == "travaux" else "constatation_fournitures_services"
    for d in m.decomptes:
        etape = None
        if d.date_depot and not d.date_constatation:
            etape = (delai_constat, d.date_depot, "constatation")
        elif d.date_constatation and not d.date_mandatement:
            etape = ("mandatement", d.date_constatation, "mandatement")
        elif d.date_mandatement and not d.date_paiement:
            etape = ("paiement_comptable", d.date_mandatement, "paiement")
        if etape:
            e = calculer_echeance(etape[0], etape[1], aujourd_hui)
            if e.statut == "depasse":
                alertes.append(_alerte("decompte_en_retard", "vigilance",
                                       f"Décompte n° {d.numero} : {etape[2]} attendu(e) au plus tard le {e.echeance:%d/%m/%Y} "
                                       f"({-e.jours_restants} jours de retard) — risque d'intérêts moratoires.", e.justification))

    # 5. Règlement définitif (art. 104)
    if rd and not m.date_soumission_reglement_definitif:
        e = calculer_echeance("soumission_reglement_definitif", rd.date, aujourd_hui)
        if e.statut == "depasse":
            alertes.append(_alerte("reglement_definitif_en_retard", "critique",
                                   f"Règlement définitif non soumis à la commission : échéance du {e.echeance:%d/%m/%Y} "
                                   f"dépassée de {-e.jours_restants} jours (90 jours après la réception définitive).", e.justification))
        elif e.jours_restants <= 30:
            alertes.append(_alerte("reglement_definitif_proche", "vigilance",
                                   f"Règlement définitif à soumettre avant le {e.echeance:%d/%m/%Y} (J-{e.jours_restants}).", e.justification))

    return {
        "statut": statut,
        "date_commencement": commencement.isoformat(),
        "duree_contractuelle_j": duree,
        "jours_suspendus": suspendus,
        "fin_contractuelle": fin_contractuelle.isoformat(),
        "delai_ecoule_pct": delai_ecoule_pct,
        "retard_jours": retard,
        "avancement_physique_pct": float(situation.avancement_physique_pct) if situation else None,
        "avancement_financier_pct": float(situation.avancement_financier_pct) if situation and situation.avancement_financier_pct is not None else None,
        "date_situation": situation.date.isoformat() if situation else None,
        "taux_penalite": m.taux_penalite,
        "penalites_indicatives": penalites,
        "ordres_service": [{"type": o.type, "date": o.date.isoformat(), "reference": o.reference_piece} for o in m.ordres_service],
        "decomptes": [{"numero": d.numero, "montant_ttc": float(d.montant_ttc) if d.montant_ttc is not None else None,
                       "depot": d.date_depot and d.date_depot.isoformat(), "constatation": d.date_constatation and d.date_constatation.isoformat(),
                       "mandatement": d.date_mandatement and d.date_mandatement.isoformat(), "paiement": d.date_paiement and d.date_paiement.isoformat()}
                      for d in m.decomptes],
        "receptions": [{"type": r.type, "date": r.date.isoformat(), "reserves": r.reserves} for r in m.receptions],
        "alertes": alertes,
    }
