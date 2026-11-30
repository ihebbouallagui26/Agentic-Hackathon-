"""Séparation des deux cas d'usage : Dalila (investisseurs, carte publique) et Nejah (marchés publics, agents de l'AFI).

- Dalila ne traite plus les marchés publics : elle oriente vers Nejah et le contact AFI (BF6, BF24 du cas d'usage 1) ;
- Nejah contrôle les documents et les offres par règles, sans IA, et ne propose jamais d'attribution (cas d'usage 2).
"""
import uuid

from fastapi.testclient import TestClient

from app.agent.agent import agent, est_marche_public
from nejah.documents import en_markdown
from nejah.documents.analyse import analyser
from nejah.documents.offres import comparer_offres, verifier_dossier

MARCHES = ["Le marché est réalisé à 40 %, alors que 65 % du délai contractuel est écoulé.",
           "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.",
           "Présente les marchés les plus critiques et prépare une synthèse pour la Direction Générale.",
           "Comparer des offres : A 152000 DT, B 139500 DT",
           "نحب نعرف الصفقات العمومية متاع الوكالة"]
INVESTISSEURS = ["Je cherche un lot de 2000 m2 à Sousse pour une usine",
                 "Je veux exporter vers le marché européen, quelle zone près d'un port ?",
                 "Quel est le délai pour obtenir une attestation de mainlevée ?",
                 "étude de marché pour mon projet textile",
                 "La banque me demande un papier pour mon prêt",
                 "Quelles pièces pour acheter un lot ?", "n7eb terrain f Sfax"]


def test_dalila_oriente_les_marches_publics_vers_nejah():
    for q in MARCHES:
        r = agent().handle(q, "p-" + uuid.uuid4().hex[:6])
        assert r["intent"] == "hors_perimetre_marches", q
        assert "Nejah" in r["message"] or "نجاح" in r["message"], q
        assert "71 124 260" in r["message"] or "afi.nat.tn" in r["message"], q       # contact AFI donné


def test_aucune_question_d_investisseur_detournee():
    assert [q for q in INVESTISSEURS if est_marche_public(q)] == []


def test_dalila_n_a_plus_d_analyse_de_document():
    from app.main import app
    c = TestClient(app)
    r = c.post("/carte/chatbot/document", files={"fichier": ("x.txt", b"Cahier des charges", "text/plain")})
    assert r.status_code in (404, 405)


def test_nejah_controle_un_cahier_des_charges_sans_ia():
    texte = ("CAHIER DES CLAUSES ADMINISTRATIVES PARTICULIÈRES. Objet du marché : fourniture de 50 ordinateurs HP. "
             "Montant estimé : 165 000 DT. Délai d'exécution : 60 jours. Caution provisoire : 2 % du montant. "
             "Les offres restent valables 150 jours. Pénalités de retard : 1 pour mille par jour.")
    blocs, info = analyser(texte, "ccap.txt")
    md = en_markdown(blocs)
    assert info["type"] == "Cahier des charges" and info["alertes"] >= 3
    assert "art. 57" in md and "art. 55" in md and "HP" in md and "aucun moteur d'IA" in md
    assert "[[SEC" not in md


def test_nejah_ne_propose_jamais_d_attribution():
    md = en_markdown(comparer_offres("A : 152 000 DT ; B : 139 500 DT non conforme ; C : 160 000 DT", 150_000))
    assert "| A |" in md and "non conforme" in md
    assert "Proposition d'attribution :" not in md and "ne propose ni ne prononce d'attribution" in md
    assert "Caution provisoire" in en_markdown(verifier_dossier("caution provisoire, soumission, offre financière"))


def test_route_nejah_controle_document(monkeypatch):
    from app.main import app
    monkeypatch.setenv("DALILA_ADMIN_TOKEN", "code-de-test")
    monkeypatch.setattr("nejah.routes_documents.journaliser", lambda e: None)
    c = TestClient(app)
    fichier = {"fichier": ("ccap.txt", "Cahier des charges. Objet : clôture. Caution provisoire : 1 %.".encode(), "text/plain")}
    assert c.post("/api/nejah/documents/controler", files=fichier).status_code == 401          # réservé aux agents de l'AFI
    r = c.post("/api/nejah/documents/controler", files=fichier, headers={"X-Admin-Token": "code-de-test"})
    assert r.status_code == 200 and r.json()["type"] == "Cahier des charges" and "### Fiche du document" in r.json()["message"]
    r = c.post("/api/nejah/documents/controler", headers={"X-Admin-Token": "code-de-test"},
               files={"fichier": ("x.exe", b"MZ...", "application/octet-stream")})
    assert r.status_code == 400
