from fastapi.testclient import TestClient

from nejah.main import app, registre

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["agent"] == "Nejah"


def test_trois_assistants_charges_depuis_la_config():
    ids = {a["id"] for a in client.get("/assistants").json()}
    assert ids == {"passation", "execution", "direction_generale"}


def test_aiguillage_phrases_du_jury():
    cas = {
        "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.": "passation",
        "Le marché est réalisé à 40 %, alors que 65 % du délai contractuel est écoulé. Analyse la situation.": "execution",
        "Présente les marchés les plus critiques et prépare une synthèse pour la Direction Générale.": "direction_generale",
    }
    for question, attendu in cas.items():
        assert registre.aiguiller(question).id == attendu, question


def test_hors_perimetre_sans_mot_cle():
    assert registre.aiguiller("Peux-tu résoudre 2x + 5 = 15 ?") is None
