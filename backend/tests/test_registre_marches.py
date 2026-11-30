"""Registre des marchés (Nejah, source unique) : saisie depuis l'Espace AFI, historique, niveaux. Base SQLite temporaire : la vraie base n'est jamais touchée."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from nejah.donnees import db, registre
from nejah.donnees.analyse import tableau_de_bord
from nejah.donnees.db import Base

AUJ = date(2026, 11, 29)


@pytest.fixture()
def base(tmp_path, monkeypatch):
    moteur = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(moteur)
    monkeypatch.setattr(db, "Session", sessionmaker(bind=moteur, expire_on_commit=False))
    return moteur


def _marche(**kw):
    d = {"objet": "Voirie de la zone industrielle de test", "nature": "travaux", "titulaire": "Entreprise Test",
         "montant": 1_000_000, "date_commencement": (AUJ - timedelta(days=200)).isoformat(), "duree_j": 300,
         "physique": 30, "financier": 35, "statut": "en_cours"}
    d.update(kw)
    return registre.creer(d, AUJ)


def test_creation_et_niveau_calcule_par_nejah(base):
    m = _marche()
    assert m["reference"].startswith("AFI-2026-") and not m["demo"]
    assert m["statut"] == "en_cours" and m["delai_ecoule"] == pytest.approx(66.7, abs=0.1)
    assert m["ecart"] == pytest.approx(36.7, abs=0.1) and m["niveau"] == "critique"
    t = tableau_de_bord(AUJ)                       # le tableau de bord DG voit le même marché, au même niveau
    assert t["nb_marches_et_lots"] == 1 and t["nb_critiques"] == 1 and t["montant_total_approuve_dt"] == 1_000_000


def test_mise_a_jour_garde_l_historique(base):
    m = _marche()
    registre.modifier(m["id"], {"physique": 60, "financier": 55}, AUJ + timedelta(days=30))
    with db.Session() as s:
        from nejah.donnees.modeles import Marche
        situations = s.get(Marche, m["id"]).situations
        assert [float(x.avancement_physique_pct) for x in situations] == [30, 60]


def test_arret_reprise_et_reception(base):
    m = _marche()
    arr = registre.modifier(m["id"], {"statut": "arrete"}, AUJ)
    assert arr["statut"] == "arrete"
    rep = registre.modifier(m["id"], {"statut": "en_cours"}, AUJ + timedelta(days=20))
    assert rep["statut"] == "en_cours"
    fin = registre.modifier(m["id"], {"statut": "reception_provisoire", "physique": 100}, AUJ + timedelta(days=40))
    assert fin["statut"] == "reception_provisoire"


def test_saisies_invalides_refusees(base):
    _marche(reference="AO-TEST-01")
    with pytest.raises(registre.SaisieInvalide):
        _marche(reference="AO-TEST-01")                       # référence en double
    with pytest.raises(registre.SaisieInvalide):
        registre.creer({"objet": "  "}, AUJ)                  # objet obligatoire
    with pytest.raises(registre.SaisieInvalide):
        _marche(physique=140)
    with pytest.raises(registre.SaisieInvalide):
        registre.creer({"objet": "Sans démarrage", "statut": "arrete"}, AUJ)


def test_suppression(base):
    m = _marche()
    registre.supprimer(m["id"])
    assert registre.lister(AUJ) == []
    with pytest.raises(LookupError):
        registre.supprimer(m["id"])


def test_api_registre_protegee_et_fonctionnelle(base, monkeypatch):
    from app.main import app
    monkeypatch.setenv("DALILA_ADMIN_TOKEN", "code-de-test")
    c = TestClient(app)
    assert c.get("/api/nejah/registre").status_code == 401
    h = {"X-Admin-Token": "code-de-test"}
    avant = c.get("/api/nejah/registre", headers=h).json()["synthese"]["n"]   # le démarrage peut avoir importé la démo
    r = c.post("/api/nejah/registre", headers=h, json={"objet": "Clôture de la zone de test", "reference": "CS-API-01",
                                                        "date_commencement": "2026-06-01", "duree_j": 120, "physique": 50})
    assert r.status_code == 200 and r.json()["marche"]["reference"] == "CS-API-01"
    assert c.post("/api/nejah/registre", headers=h, json={"objet": "x", "physique": 150}).status_code == 422
    assert c.post("/api/nejah/registre", headers=h, json={"objet": "Doublon", "reference": "CS-API-01"}).status_code == 400
    liste = c.get("/api/nejah/registre", headers=h).json()
    assert liste["synthese"]["n"] == avant + 1
    mid = next(x["id"] for x in liste["marches"] if x["reference"] == "CS-API-01")
    assert c.post(f"/api/nejah/registre/{mid}/supprimer", headers=h).json() == {"ok": True}
    assert c.get("/api/admin/marches", headers=h).status_code in (404, 405)       # ancienne copie de Dalila supprimée
