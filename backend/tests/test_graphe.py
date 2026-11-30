"""Orchestration LangGraph : forme du graphe, chemins suivis, panne d'un nœud, graphe d'apprentissage."""
import uuid

from app.agent import graphe
from app.agent.agent import agent


def _sid():
    return "test-" + uuid.uuid4().hex[:8]


def _route(r):
    return next(s.split("→ ")[1] for s in r["steps"] if s.startswith("graphe : decider"))


def test_le_graphe_contient_toutes_les_etapes():
    g = agent().graphe.get_graph()
    noms = set(g.nodes)
    assert {"comprendre", "decider", "rediger", "journaliser"} <= noms
    assert set(graphe.ACTIONS) <= noms


def test_meme_question_meme_chemin():
    q = "Je cherche un lot de 2000 m2 à Sousse pour une usine"
    assert _route(agent().handle(q, _sid())) == _route(agent().handle(q, _sid())) == "recherche_lots"


def test_chemins_attendus():
    cas = {"Bonjour": "accueil", "Comment contacter l'AFI ?": "contact",
           "Le marché est réalisé à 40 %, alors que 65 % du délai contractuel est écoulé.": "marches_publics",
           "Peux-tu résoudre 2x + 5 = 15 ?": "connaissances"}
    for q, attendu in cas.items():
        assert _route(agent().handle(q, _sid())) == attendu, q


def test_un_bouton_passe_par_le_graphe():
    sid = _sid()
    agent().handle("Bonjour", sid)
    r = agent().handle("Trouver un terrain", sid)
    assert _route(r) in ("projet_d_abord", "demander_surface") and r["choices"]


def test_panne_d_un_noeud_reponse_de_secours(monkeypatch):
    a = agent()

    def boom(*args, **kw):
        raise RuntimeError("panne simulée")
    monkeypatch.setattr(a, "_greet", boom)
    r = a.handle("Bonjour", _sid())
    assert r["intent"] == "erreur" and "+216" in r["message"]


def test_graphe_apprentissage_compile():
    g = graphe.apprentissage().get_graph()
    assert {"miner_reformulations", "apprendre_synonymes", "apprendre_connaissances", "reindexer"} <= set(g.nodes)


def test_flux_des_etapes_meme_reponse_que_handle():
    q = "Je cherche un lot de 2000 m2 à Sousse pour mon usine"
    evs = list(agent().handle_stream(q, _sid()))
    types = [e["type"] for e in evs]
    assert types[0] == "en_cours" and types[-1] == "resultat"
    faits = [e["node"] for e in evs if e["type"] == "etape"]
    assert faits == ["comprendre", "decider", "recherche_lots", "rediger"]
    assert evs[-1]["data"]["message"] == agent().handle(q, _sid())["message"]
    assert all(e["details"] for e in evs if e["type"] == "etape")


def test_mode_vocal_renvoie_le_texte_a_lire():
    # Régression : la clé « speech » doit faire partie de l'état du graphe, sinon Dalila ne parle jamais.
    r = agent().handle("Comment contacter l'AFI ?", _sid(), voice=True)
    assert r["speech_text"] and r["speech_text"].strip()
    assert agent().handle("Comment contacter l'AFI ?", _sid())["speech_text"] is None
    flux = list(agent().handle_stream("Comment contacter l'AFI ?", _sid(), voice=True))
    fin = [e for e in flux if isinstance(e, dict) and e.get("type") == "resultat"]
    assert fin and fin[-1]["data"]["speech_text"]
