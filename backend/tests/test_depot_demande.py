"""Page « Déposer ma demande » : dossier complet enregistré en base, pièces contrôlées, suivi dans l'Espace AFI."""
import json
import shutil
import uuid

import pytest
from fastapi.testclient import TestClient

from app.data import db, demandes, store

PDF = b"%PDF-1.4\n% test\n"
ZONE = next(z for z in db.zones().values())
LOTS = db.lots_disponibles([ZONE.id])


def _champs(**kw):
    c = {"zone_id": str(ZONE.id), "lot_id": str(LOTS[0].id) if LOTS else "", "superficie_demandee_m2": "3000",
         "secteur": "agroalimentaire", "emplois_prevus": "25", "investissement_dt": "800 000",
         "raison_sociale": "SARL Test Dépôt", "representant_legal": "Amel Ben Salah",
         "telephone": "+216 71 000 000", "email": "contact@exemple.tn"}
    c.update(kw)
    return c


@pytest.fixture
def client(monkeypatch):
    from app.main import app
    monkeypatch.setenv("DALILA_ADMIN_TOKEN", "code-de-test")
    refs = []
    yield TestClient(app), refs
    for r in refs:
        store.execute("DELETE FROM demandes WHERE reference=?", (r,))
        shutil.rmtree(demandes._dossier(r), ignore_errors=True)


def _deposer(c, champs, fichiers=(("Demande d'acquisition", "demande.pdf", PDF),), **form):
    data = {"champs": json.dumps(champs), "session_id": form.get("session_id", uuid.uuid4().hex),
            "reference_chat": form.get("reference_chat", ""), "pieces": [p for p, _, _ in fichiers]}
    files = [("fichiers", (n, b, "application/pdf")) for _, n, b in fichiers]
    return c.post("/api/demandes", data=data, files=files)


def test_options_viennent_de_la_base():
    from app.main import app
    o = TestClient(app).get("/api/demande/options").json()
    assert len(o["zones"]) == len(db.zones()) and o["pieces"] == demandes.PIECES


def test_depot_complet_enregistre_et_visible_dans_l_espace_afi(client):
    c, refs = client
    r = _deposer(c, _champs())
    assert r.status_code == 200, r.text
    ref = r.json()["reference"]; refs.append(ref)
    d = demandes.lire(ref)
    assert d["statut"] == "deposee" and d["origine"] == "page"
    assert d["donnees"]["zone"]["id"] == ZONE.id and d["donnees"]["investissement_dt"] == 800000
    assert d["donnees"]["pieces"][0]["piece"] == "Demande d'acquisition"
    # Espace AFI : protégé, puis liste, pièce et changement de statut
    assert c.get("/api/admin/demandes").status_code == 401
    h = {"X-Admin-Token": "code-de-test"}
    liste = c.get("/api/admin/demandes", headers=h).json()
    assert any(x["reference"] == ref for x in liste["demandes"]) and liste["a_traiter"] >= 1
    f = d["donnees"]["pieces"][0]["fichier"]
    assert c.get(f"/api/admin/demandes/{ref}/pieces/{f}", headers=h).content == PDF
    assert c.get(f"/api/admin/demandes/{ref}/pieces/99.pdf", headers=h).status_code == 404
    assert demandes.fichier_piece(ref, "../../agent.db") is None      # seuls les fichiers enregistrés sont servis
    s = c.post(f"/api/admin/demandes/{ref}", headers=h, json={"statut": "incomplete", "note": "Étude technique manquante"}).json()["demande"]
    assert s["statut"] == "incomplete" and s["note"] == "Étude technique manquante" and len(s["historique"]) == 2


def test_depot_refuse_sans_contact_ni_piece_valide(client):
    c, _ = client
    r = _deposer(c, _champs(telephone="", email="pas-un-mail"), fichiers=(("Demande d'acquisition", "virus.exe", b"MZ\x90\x00"),))
    assert r.status_code == 422
    assert {"telephone", "email", "pieces"} <= set(r.json()["erreurs"])


def test_depot_complete_la_demande_preparee_dans_le_chat(client):
    c, refs = client
    sid = uuid.uuid4().hex
    chat = demandes.enregistrer(sid, {"zone": {"id": ZONE.id, "nom": ZONE.nom}}, {"raison_sociale": "SARL Test Dépôt", "representant_legal": "Amel Ben Salah"})
    refs.append(chat["reference"])
    r = _deposer(c, _champs(), session_id=sid, reference_chat=chat["reference"]).json()
    assert r["reference"] == chat["reference"] and r["complete_le_chat"]
    d = demandes.lire(chat["reference"])
    assert d["statut"] == "deposee" and d["origine"] == "chat + page" and len(d["historique"]) == 2
    # une autre session ne peut pas reprendre cette référence
    autre = _deposer(c, _champs(), session_id="autre", reference_chat=chat["reference"]).json()
    refs.append(autre["reference"])
    assert autre["reference"] != chat["reference"]
