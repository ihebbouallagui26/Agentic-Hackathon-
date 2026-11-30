"""Cas de la grille d'évaluation du jury : hors sujet, correction, contexte, synthèse en tableau (sans moteur d'IA)."""
from app.agent import tools
from app.agent.agent import _TABLE, _is_correction, _steps_of
from app.lang.arabizi import digit_letter_hits
from app.lang.detect import detect
from app.lang.i18n import t


def test_calcul_pas_pris_pour_de_l_arabizi():
    assert digit_letter_hits("2x + 5 = 15") == 0
    assert detect("Peux-tu résoudre 2x + 5 = 15 ?").lang == "fr"
    assert detect("n7eb 9at3a f Sousse").lang == "tn"          # le vrai arabizi reste reconnu


def test_refus_hors_sujet_rappelle_le_domaine():
    for v in ("fr", "en", "ar", "tn_l"):
        assert "AFI" in t("off_topic", v) or "الوكالة" in t("off_topic", v)


def test_correction_reconnue_sans_faux_positif():
    assert _is_correction("Non pardon, plutôt à Monastir")
    assert _is_correction("Et à Sfax ?")
    assert _is_correction("لا، في المنستير")
    assert not _is_correction("Je cherche un lot le moins cher à Sousse")
    assert not _is_correction("Je veux la liste des lots à Sfax")


def test_synthese_en_tableau():
    assert _TABLE.search("Résume-moi les étapes sous forme de tableau.")
    rows = _steps_of(tools.service_card("svc_acquisition", devreg=True)["details"])
    assert len(rows) >= 5 and all(a for a, _ in rows)
    assert not any("Étapes d'acquisition" in a for a, _ in rows)  # le titre d'une autre fiche ne se colle pas
