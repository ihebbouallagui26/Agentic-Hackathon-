from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from nejah.main import app
from nejah.regles.avancement import analyser_avancement
from nejah.regles.delais import calculer_echeance
from nejah.regles.penalites import calculer_penalites
from nejah.regles.seuils import verifier_procedure

client = TestClient(app)


# --- Article 50 : chaque catégorie testée aux bornes (critère de recette du CC) ---
BORNES = {
    "travaux": (200000, 500000),
    "etudes_informatique": (100000, 200000),
    "fournitures_informatique": (100000, 200000),
    "fournitures_autres": (100000, 300000),
    "etudes_autres": (50000, 100000),
}


@pytest.mark.parametrize("categorie,bornes", BORNES.items())
def test_seuils_article_50_aux_bornes(categorie, bornes):
    mini, maxi = (Decimal(b) for b in bornes)
    un_millime = Decimal("0.001")
    assert verifier_procedure(categorie, mini - un_millime).position == "sous_le_seuil"
    assert verifier_procedure(categorie, mini).position == "procedure_simplifiee"
    assert verifier_procedure(categorie, maxi).position == "procedure_simplifiee"
    assert verifier_procedure(categorie, maxi + un_millime).position == "au_dessus"


def test_procedure_cite_article_et_commission():
    r = verifier_procedure("fournitures_informatique", Decimal(150000))
    assert r.justification.source == "Art. 50"
    assert "Commission d'achats spécifique" in r.organe_propose


def test_categorie_inconnue_refusee():
    with pytest.raises(ValueError):
        verifier_procedure("voitures", Decimal(1000))


# --- Délais ---
def test_article_104_quatre_vingt_dix_jours():
    e = calculer_echeance("soumission_reglement_definitif", date(2026, 1, 10))
    assert e.echeance == date(2026, 4, 10)
    assert e.justification.source == "Art. 104"
    assert e.justification.categorie == "reglementaire"


def test_article_104_vingt_jours_examen_declencheur_distinct():
    e = calculer_echeance("examen_reglement_definitif", date(2026, 5, 1))
    assert e.echeance == date(2026, 5, 21)
    assert "toutes les pièces" in e.declencheur


def test_jours_ouvrables_sautent_weekend_et_ferie():
    # Ouverture le lundi 4 mai 2026 ; 3, 2 mai = week-end, 1er mai = férié ;
    # jours ouvrables comptés : jeudi 30/04 (1), mercredi 29/04 (2), mardi 28/04 (3)
    e = calculer_echeance("invitation_commission_achats_specifique", date(2026, 5, 4))
    assert e.echeance == date(2026, 4, 28)
    assert any("non encore validé" in a for a in e.justification.avertissements)


def test_j120_reproduit_le_tableau_afi():
    # Tableau AFI : ouverture 20/05/2026 -> J120 = 17/09/2026
    assert calculer_echeance("validite_offres_j120", date(2026, 5, 20)).echeance == date(2026, 9, 17)


def test_delai_interne_inactif_tant_que_note_dg_non_validee():
    with pytest.raises(ValueError, match="inactif"):
        calculer_echeance("rapport_evaluation_interne", date(2026, 1, 5))


def test_statut_depasse():
    e = calculer_echeance("avis_commission_controle", date(2026, 1, 1), aujourd_hui=date(2026, 2, 1))
    assert e.statut == "depasse" and e.jours_restants == -11


# --- Pénalités ---
def test_penalites_sans_plafond():
    r = calculer_penalites(Decimal(1000000), Decimal(1000000), "1/1000", 10)
    assert r.penalite_retenue == Decimal("10000.000")
    assert not r.plafond_atteint


def test_penalites_plafond_5_pourcent():
    r = calculer_penalites(Decimal(1000000), Decimal(1000000), "1/400", 100)
    assert r.penalite_brute == Decimal("250000.000")
    assert r.penalite_retenue == Decimal("50000.000")
    assert r.plafond_atteint


def test_penalites_suspension_deduite():
    r = calculer_penalites(Decimal(600000), Decimal(600000), "1/600", 30, jours_suspension=10)
    assert r.jours_retard_retenus == 20
    assert r.penalite_retenue == Decimal("20000.000")


# --- Avancement : cas du jury ---
def test_cas_jury_40_pour_65():
    r = analyser_avancement(40, 65, duree_contractuelle_jours=360)
    assert r.ecart_points == 25
    assert r.niveau == "critique"
    assert r.duree_projetee_pct == 162.5
    assert r.retard_projete_jours == 225


# --- API ---
def test_api_procedure_50_ordinateurs():
    r = client.post("/regles/procedure", json={"categorie": "fournitures_informatique", "montant_ttc": 150000})
    assert r.status_code == 200
    assert r.json()["position"] == "procedure_simplifiee"


def test_api_erreur_lisible():
    r = client.post("/regles/procedure", json={"categorie": "inconnue", "montant_ttc": 1000})
    assert r.status_code == 422
    assert "Catégorie inconnue" in r.json()["detail"]


# --- Scénario du jury : « L'AFI souhaite acquérir 50 ordinateurs » sans montant ---
from nejah.agent.outils import declarations, executer  # noqa: E402
from nejah.regles.referentiel import dt  # noqa: E402
from nejah.regles.seuils import seuils_par_unite  # noqa: E402


def test_50_ordinateurs_seuils_par_poste():
    r = seuils_par_unite("fournitures_informatique", 50)
    t = {x.position: x for x in r.tranches}
    assert t["sous_le_seuil"].prix_unitaire_ttc_max == Decimal("2000.000")
    assert t["procedure_simplifiee"].prix_unitaire_ttc_min == Decimal("2000.000")
    assert t["procedure_simplifiee"].prix_unitaire_ttc_max == Decimal("4000.000")
    assert t["au_dessus"].prix_unitaire_ttc_min == Decimal("4000.000")
    assert r.justification.source == "Art. 50"
    assert any("Fractionnement" in a for a in r.justification.avertissements)


def test_seuils_par_unite_coherents_avec_verifier_procedure():
    # Le prix unitaire limite donne bien la position annoncée une fois multiplié par la quantité
    for categorie, quantite in [("travaux", 3), ("fournitures_autres", 7), ("etudes_autres", 9)]:
        r = seuils_par_unite(categorie, quantite)
        mini, maxi = r.tranches[1].prix_unitaire_ttc_min, r.tranches[1].prix_unitaire_ttc_max
        assert verifier_procedure(categorie, mini * quantite).position == "procedure_simplifiee"
        assert verifier_procedure(categorie, maxi * quantite).position == "procedure_simplifiee"


def test_seuils_par_unite_quantite_invalide():
    assert "erreur" in executer("seuils_par_unite", {"categorie": "fournitures_informatique", "quantite": 0})


def test_outil_declare_pour_le_moteur():
    assert "seuils_par_unite" in {d["name"] for d in declarations()}


def test_format_tunisien_des_montants():
    assert dt(15061735.738) == "15\u202f061\u202f735,738"
    assert dt(2000, 0) == "2\u202f000"
