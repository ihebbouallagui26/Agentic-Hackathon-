"""Projet demandé avant les lots, maquette 3D adaptée, comptes (SMS, mot de passe) et mémoire du client."""
import uuid

import pytest

from app.agent import projet
from app.agent.agent import agent
from app.comptes import service as comptes


def _sid():
    return "test-" + uuid.uuid4().hex[:8]


def _route(r):
    return next(s.split("→ ")[1] for s in r["steps"] if s.startswith("graphe : decider"))


def test_projet_demande_avant_les_lots_puis_reprise():
    sid = _sid()
    r = agent().handle("Je cherche un lot de 3000 m2 près du port à Sfax", sid)
    assert _route(r) == "projet_d_abord" and len(r["choices"]) == 4 and "[[LOT:" not in r["message"]
    r = agent().handle(r["choices"][1], sid)                        # « Entrepôt / logistique »
    assert r["projet"]["type"] == "entrepot"
    assert r["intent"] == "recherche_terrain"                        # la question d'origine est reprise
    assert any("reprise de la question" in s for s in r["steps"])


def test_projet_deja_dit_dans_le_message():
    r = agent().handle("n7eb lot 3000 m2 bech na3mel dépôt logistique f sfax", _sid())
    assert _route(r) in ("recherche_lots", "secteur") and r["projet"]["type"] == "entrepot"   # aucune question projet


def test_secteur_de_l_ontologie_donne_le_batiment():
    assert projet.detecter("", ["agroalimentaire"]) == ("usine", "agroalimentaire")
    assert projet.detecter("un centre d'appels", [])[0] == "bureaux"
    assert projet.detecter("menuiserie artisanale", [])[0] == "atelier"


def test_reponse_libre_au_lieu_du_bouton():
    sid = _sid()
    agent().handle("Je cherche un lot à Sousse", sid)
    r = agent().handle("je vais faire du stockage de produits frais", sid)
    assert r["projet"]["type"] == "entrepot"


def test_prenom_memorise_et_jamais_dans_le_journal():
    from app.data import store
    sid = _sid()
    r = agent().handle("Bonjour, je m'appelle Amira", sid)
    assert r["nom"] == "Amira" and "Amira" in r["message"]
    logged = store.query("SELECT question FROM logs WHERE session_id=?", (sid,))[0]["question"]
    assert "Amira" not in logged


def _google(sub, prenom="Sami"):
    """Remplace la vérification réseau par Google : renvoie les informations d'un jeton déjà validé."""
    return lambda credential: {"sub": sub, "given_name": prenom, "email": f"{sub}@gmail.com", "email_verified": True,
                               "iss": "accounts.google.com"}


def test_connexion_google_et_memoire():
    sub = "g" + uuid.uuid4().hex[:10]
    user, token, nouveau = comptes.connecter_google("jeton-de-test", verifier=_google(sub))
    assert nouveau and user["nom"] == "Sami" and comptes.depuis_jeton(token)["id"] == user["id"]
    assert "@gmail.com" in user["email"] and "•••" in user["email"]                # e-mail masqué à l'affichage
    # 1re conversation : le projet est demandé puis mémorisé dans le profil
    c1 = _sid()
    r = agent().handle("Je cherche un lot à Sousse", c1, user=comptes.depuis_jeton(token))
    r = agent().handle(r["choices"][2], c1, user=comptes.depuis_jeton(token))        # « Atelier / artisanat »
    assert comptes.depuis_jeton(token)["profil"]["project"]["type"] == "atelier"
    # reconnexion avec le même compte Google : même client, pas de doublon
    user2, token2, nouveau2 = comptes.connecter_google("jeton-de-test", verifier=_google(sub))
    assert not nouveau2 and user2["id"] == user["id"]
    # nouvelle conversation : Dalila connaît déjà le prénom et le projet, elle ne redemande pas
    c2 = _sid()
    r = agent().handle("Bonjour", c2, user=comptes.depuis_jeton(token2))
    assert "Sami" in r["message"]
    r = agent().handle("Je cherche un lot à Monastir", c2, user=comptes.depuis_jeton(token2))
    assert _route(r) == "recherche_lots" and r["projet"]["type"] == "atelier"
    assert [c["id"] for c in comptes.conversations(user["id"])][:2] == [c2, c1]
    assert comptes.messages(user["id"], c1)[0]["content"] == "Je cherche un lot à Sousse"
    with pytest.raises(comptes.CompteErreur):
        comptes.messages(user["id"] + 999, c1)                                # pas la conversation d'un autre
    comptes.deconnecter(token)
    assert comptes.depuis_jeton(token) is None and comptes.depuis_jeton(token2)
    comptes.supprimer_compte(user["id"])
    assert comptes.conversations(user["id"]) == [] and comptes.depuis_jeton(token2) is None


def test_jeton_google_refuse_sans_configuration(monkeypatch):
    monkeypatch.setattr(comptes, "client_id", lambda: None)
    with pytest.raises(comptes.CompteErreur, match="pas encore configurée"):
        comptes.verifier_jeton_google("x" * 40)


def test_jeton_google_falsifie_refuse(monkeypatch):
    monkeypatch.setattr(comptes, "client_id", lambda: "123-test.apps.googleusercontent.com")
    with pytest.raises(comptes.CompteErreur, match="refusée"):
        comptes.verifier_jeton_google("eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.signature-fausse")


def test_projet_decrit_librement_avec_fautes():
    for q in ("mon projet es tune boite de develpment web", "l'activité de mon projet est une boite de developpememnt"):
        sid = _sid()
        r = agent().handle(q, sid)
        assert r["intent"] == "projet_note" and r["projet"]["type"] == "bureaux", q
        assert "activités autorisées dans la zone" in r["message"]          # rappel de la fiche AFI, rien d'inventé
        r = agent().handle(r["choices"][0], sid)                             # « Trouver un lot »
        assert _route(r) != "projet_d_abord"                                 # le projet n'est pas redemandé


def test_decrire_mon_projet_puis_reponse_libre():
    sid = _sid()
    agent().handle("Décrire mon projet", sid)
    r = agent().handle("une agence web de 10 personnes", sid)
    assert r["intent"] == "projet_note" and r["projet"]["type"] == "bureaux"


def test_question_generale_reste_une_question():
    r = agent().handle("Quels sont les avantages fiscaux pour un projet ?", _sid())
    assert r["intent"] != "projet_note"
