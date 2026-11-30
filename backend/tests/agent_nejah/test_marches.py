"""Tests de l'analyse des marchés sur une base SQLite en mémoire (aucune donnée réelle)."""
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from nejah.donnees import analyse, db
from nejah.donnees.execution import etat_execution
from nejah.donnees.import_execution import importer_execution
from nejah.donnees.import_suivi import _datetime, _montant, vers_marche
from nejah.donnees.modeles import Decompte, Marche, OrdreService, Reception, SituationAvancement

AUJ = date(2026, 11, 28)


@pytest.fixture
def base(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(db, "Session", S)
    with S() as s:
        s.add_all([
            # Approuvé par le CA le 24/09, non signé, offres ouvertes le 19/05 -> J120 = 17/09 dépassé
            Marche(reference="T-01", objet="Travaux ZI test", mode_passation="normale", titulaire="Entreprise A",
                   date_ouverture=datetime(2026, 5, 19, 9, 30), date_ca=date(2026, 9, 24), avis_ca="Approuvé",
                   avis_commission="Approuvé", montant_contrat=Decimal("1000000.000")),
            # En évaluation depuis 40 jours, titulaire pressenti à masquer
            Marche(reference="T-02", objet="Étude test", mode_passation="simplifiee", titulaire="Bureau B",
                   date_ouverture=datetime(2026, 10, 10, 9, 30), date_envoi_evaluation=date(2026, 10, 19),
                   montant_contrat=Decimal("50000")),
            # Ouverture dans 2 jours
            Marche(reference="T-03", objet="Fournitures test", mode_passation="simplifiee",
                   date_insertion_tuneps=date(2026, 11, 1), date_ouverture=datetime(2026, 11, 30, 9, 30)),
            Marche(reference="T-04", objet="Lot infructueux", infructueux=True),
            # En exécution : 40 % réalisés, 65 % du délai consommé
            Marche(reference="T-05", objet="Travaux en cours", titulaire="Entreprise C", date_ca=date(2026, 1, 10),
                   avis_ca="Approuvé", date_signature=date(2026, 1, 20), duree_contractuelle_j=200, nature="travaux",
                   ordres_service=[OrdreService(type="commencement", date=date(2026, 5, 2))],
                   situations=[SituationAvancement(date=date(2026, 11, 20), avancement_physique_pct=Decimal("40"))]),
        ])
        s.commit()


def test_phases(base):
    phases = {f["reference"]: f["phase"] for f in analyse.rechercher_marches(aujourd_hui=AUJ)["marches"]}
    assert phases == {"T-01": "attente_signature", "T-02": "en_evaluation", "T-03": "publie",
                      "T-04": "infructueux", "T-05": "en_execution"}


def test_validite_expiree_critique_et_sourcee(base):
    f = analyse.detail_marche("T-01", aujourd_hui=AUJ)
    codes = {a["code"]: a for a in f["alertes"]}
    assert f["niveau"] == "critique"
    assert "validite_expiree" in codes and "signature_en_attente" in codes
    assert "17/09/2026" in codes["validite_expiree"]["message"]
    assert codes["validite_expiree"]["justification"]["categorie"] == "contractuel"


def test_titulaire_et_montant_masques_avant_decision_du_ca(base):
    f = analyse.detail_marche("T-02", aujourd_hui=AUJ)
    assert f["titulaire"] == "masqué avant décision du CA"
    assert f["montant_contrat_dt"] is None


def test_rapport_evaluation_en_retard(base):
    a = analyse.detail_marche("T-02", aujourd_hui=AUJ)["alertes"]
    assert a[0]["code"] == "rapport_en_retard" and a[0]["niveau"] == "critique"


def test_retard_execution(base):
    a = analyse.detail_marche("T-05", aujourd_hui=AUJ)["alertes"]
    assert a[0]["code"] == "retard_execution"


def test_marches_critiques_tries(base):
    r = analyse.marches_critiques(aujourd_hui=AUJ)
    assert r["marches"][0]["reference"] == "T-01"
    assert r["nb_critiques"] == 3
    assert "T-03" not in [m["reference"] for m in r["marches"]]  # simple information, pas une alerte


def test_tableau_de_bord(base):
    t = analyse.tableau_de_bord(aujourd_hui=AUJ)
    assert t["nb_marches_et_lots"] == 5
    assert t["nb_infructueux"] == 1
    assert t["montant_total_approuve_dt"] == 1000000.0


def test_reference_inconnue(base):
    with pytest.raises(ValueError):
        analyse.detail_marche("XX", aujourd_hui=AUJ)


# --- Lecture des cellules du fichier AFI ---
def test_parsing_cellules():
    assert _datetime("09/06/2026  09:30") == datetime(2026, 6, 9, 9, 30)
    assert _montant("15061735,738") == Decimal("15061735.738")
    assert _montant("غير مثمر ") is None


def test_titulaire_extrait_et_infructueux():
    base_ligne = {k: None for k in ["numero", "objet", "mode", "duree", "date_plan", "date_insertion_tuneps", "date_ouverture",
                                    "date_envoi_evaluation", "date_rapport_evaluation", "autorisation_dg", "j120", "numero_commission",
                                    "date_soumission_commission", "avis_commission", "societe", "numero_ca", "date_ca", "avis_ca",
                                    "date_signature", "date_enregistrement", "montant"]}
    m = vers_marche({**base_ligne, "reference": "القسط 2 04/2026", "situation": "صاحب الصفقة: MEDIAS SERVICES في انتظار ابرام العقد", "ligne": 12})
    assert m["titulaire"] == "MEDIAS SERVICES" and m["lot"] == "القسط 2" and not m["infructueux"]
    m = vers_marche({**base_ligne, "reference": "09/2026", "situation": "طلب عروض غير مثمر", "ligne": 25})
    assert m["infructueux"] and m["titulaire"] is None


# --- Exécution ---
def _marche_exec(**kw):
    base = dict(reference="X", objet="x", nature="travaux", duree_contractuelle_j=100, taux_penalite="1/1000",
                montant_ht=Decimal("1000000"))
    base.update(kw)
    return Marche(**base)


def test_suspension_arret_reprise_decale_la_fin():
    m = _marche_exec(ordres_service=[OrdreService(type="commencement", date=date(2026, 1, 1)),
                                     OrdreService(type="arret", date=date(2026, 2, 1)),
                                     OrdreService(type="reprise", date=date(2026, 3, 3))])
    ex = etat_execution(m, date(2026, 3, 10))
    assert ex["jours_suspendus"] == 30
    assert ex["fin_contractuelle"] == "2026-05-11"   # 01/01 + 100 j + 30 j
    assert ex["delai_ecoule_pct"] == 38.0            # (68 j - 30 j) / 100


def test_arret_en_cours_signale():
    m = _marche_exec(ordres_service=[OrdreService(type="commencement", date=date(2026, 1, 1)),
                                     OrdreService(type="arret", date=date(2026, 2, 1))])
    ex = etat_execution(m, date(2026, 3, 1))
    assert ex["statut"] == "arrete"
    assert any(a["code"] == "arret_en_cours" for a in ex["alertes"])


def test_delai_depasse_penalites_plafonnees():
    m = _marche_exec(ordres_service=[OrdreService(type="commencement", date=date(2026, 1, 1))])
    ex = etat_execution(m, date(2026, 7, 1))       # fin 11/04, 81 j de retard
    assert ex["retard_jours"] == 81
    p = ex["penalites_indicatives"]
    assert p["penalite_retenue"] == "50000.000" and p["plafond_atteint"]   # 81 000 plafonné à 5 % = 50 000
    assert any(a["code"] == "delai_depasse" for a in ex["alertes"])


def test_pas_de_retard_si_reception_provisoire_dans_les_delais():
    m = _marche_exec(ordres_service=[OrdreService(type="commencement", date=date(2026, 1, 1))],
                     receptions=[Reception(type="provisoire", date=date(2026, 4, 1))])
    ex = etat_execution(m, date(2026, 7, 1))
    assert ex["retard_jours"] == 0 and ex["statut"] == "reception_provisoire"


def test_decompte_travaux_non_constate_art_101():
    m = _marche_exec(ordres_service=[OrdreService(type="commencement", date=date(2026, 1, 1))],
                     decomptes=[Decompte(numero=2, date_depot=date(2026, 2, 1))])
    a = [x for x in etat_execution(m, date(2026, 2, 20))["alertes"] if x["code"] == "decompte_en_retard"][0]
    assert "09/02/2026" in a["message"] and a["justification"]["source"] == "Art. 101"


def test_reglement_definitif_art_104():
    m = _marche_exec(ordres_service=[OrdreService(type="commencement", date=date(2025, 1, 1))],
                     receptions=[Reception(type="provisoire", date=date(2025, 4, 1)),
                                 Reception(type="definitive", date=date(2026, 4, 1))])
    a = [x for x in etat_execution(m, date(2026, 7, 15))["alertes"] if x["code"] == "reglement_definitif_en_retard"][0]
    assert "30/06/2026" in a["message"] and a["justification"]["source"] == "Art. 104"
    m.date_soumission_reglement_definitif = date(2026, 6, 1)
    assert not [x for x in etat_execution(m, date(2026, 7, 15))["alertes"] if x["code"].startswith("reglement")]


def test_import_demo_et_exclusion_des_montants(base, tmp_path):
    from nejah.scripts.generer_modeles_execution import DEMO, classeur
    chemin = tmp_path / "demo.xlsx"
    classeur(DEMO).save(chemin)
    with db.Session() as s:
        r = importer_execution(chemin, s)
    assert r.marches_crees == 5 and not r.erreurs
    with db.Session() as s:   # relancé : pas de doublons
        importer_execution(chemin, s)
    f = analyse.detail_marche("DEMO-T02", aujourd_hui=AUJ)
    assert f["demo"] and len(f["execution"]["ordres_service"]) == 3
    t = analyse.tableau_de_bord(aujourd_hui=AUJ)
    assert t["nb_demo"] == 5
    assert t["montant_total_approuve_dt"] == 1000000.0   # seuls les montants réels du jeu de test
