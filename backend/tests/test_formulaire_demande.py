"""BF11 : la demande d'acquisition n'est confirmée que complète ; ce que le promoteur a saisi est gardé avec une référence."""
import uuid

from fastapi.testclient import TestClient

from app.data import demandes

from app.data import db

_ZID = next(iter(db.zones()))
BROUILLON = {"zone": {"id": _ZID, "nom": "Zone test", "gouvernorat": "Sfax"}, "lot": {"id": 7, "numero": "12", "superficie_m2": 5000},
             "pieces_a_joindre": ["Demande d'acquisition"], "statut": "brouillon"}


def _client():
    from app.main import app
    return TestClient(app)


def test_champs_obligatoires_refuses_si_vides():
    _, err = demandes.valider({"raison_sociale": "", "representant_legal": ""})
    assert set(err) == {"raison_sociale", "representant_legal"}


def test_type_de_projet_refuse_comme_raison_sociale():
    _, err = demandes.valider({"raison_sociale": "usine", "representant_legal": "Sami Ben Ali"})
    assert "raison_sociale" in err


def test_representant_legal_doit_etre_une_personne():
    for v in ("usine", "Amen", "usine Sfax", "Sami 123"):
        _, err = demandes.valider({"raison_sociale": "AMEN", "representant_legal": v})
        assert "representant_legal" in err, v
    _, err = demandes.valider({"raison_sociale": "AMEN", "representant_legal": "Sami Ben Ali"})
    assert not err


def test_nombres_controles():
    propres, err = demandes.valider({"raison_sociale": "SARL Atlas", "representant_legal": "Sami Ben Ali",
                                     "investissement_dt": "200 000", "emplois_prevus": "-3"})
    assert propres["investissement_dt"] == 200000
    assert "emplois_prevus" in err


def test_route_refuse_un_formulaire_incomplet():
    r = _client().post("/carte/chatbot/formulaire/confirmer",
                       json={"session_id": uuid.uuid4().hex, "form": BROUILLON, "champs": {"raison_sociale": "usine"}})
    assert r.status_code == 422
    assert {"raison_sociale", "representant_legal"} <= set(r.json()["erreurs"])


def test_route_garde_les_valeurs_saisies_avec_reference():
    champs = {"raison_sociale": "SARL Atlas Industrie", "representant_legal": "Sami Ben Ali", "investissement_dt": "200000",
              "superficie_demandee_m2": "4500", "secteur": "agroalimentaire", "emplois_prevus": "40"}
    r = _client().post("/carte/chatbot/formulaire/confirmer", json={"session_id": uuid.uuid4().hex, "form": BROUILLON, "champs": champs})
    assert r.status_code == 200
    j = r.json()
    assert j["reference"].startswith("AFI-DA-") and j["reference"] in j["message"]
    assert "commission d'attribution" in j["message"] and "afi.nat.tn" in j["message"]
    assert "APII" in j["message"] and "bureau d'ordre" in j["message"] and "Demande d'acquisition" in j["message"]
    d = demandes.lire(j["reference"])["donnees"]
    assert d["raison_sociale"] == "SARL Atlas Industrie" and d["representant_legal"] == "Sami Ben Ali"
    assert d["lot"]["numero"] == "12" and d["emplois_prevus"] == 40
    from app.data import store
    store.execute("DELETE FROM demandes WHERE reference=?", (j["reference"],))
