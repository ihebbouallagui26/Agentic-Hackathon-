"""Orchestration de Dalila avec LangGraph : chaque conversation traverse un graphe d'états.

    START → comprendre → decider ─┬─ accueil ───────────┐
                                  ├─ recherche_lots      │
                                  ├─ demarche            ├─→ rediger → journaliser → END
                                  ├─ connaissances (RAG) │
                                  └─ … (21 nœuds d'action)┘

Principes (inchangés) :
- le choix de la branche (arête conditionnelle `decider`) est fait par des règles et l'ontologie, pas par le
  LLM : même question → même chemin, chiffres toujours issus de la base ;
- le LLM n'intervient que dans les nœuds de langage (comprendre : dialecte ; rediger : traduction verrouillée) ;
- un nœud d'action qui échoue n'interrompt jamais la conversation : il est remplacé par une réponse de secours.

Un autre graphe : `apprentissage` (cycle contrôlé).
La mémoire d'une conversation (critères, boutons proposés, langue) est relue et enregistrée par les nœuds
`comprendre` et `journaliser`, dans la base de l'agent (sessions).
"""
from __future__ import annotations

import logging
import os
import time
from functools import lru_cache, partial
from typing import Any, TypedDict

os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")      # aucune trace envoyée à LangSmith
os.environ.setdefault("LANGSMITH_TRACING", "false")

import warnings  # noqa: E402

warnings.filterwarnings("ignore", message=r".*allowed_objects.*")   # avertissement interne de LangGraph, sans effet ici

with warnings.catch_warnings():         # avertissement interne de LangGraph (sérialiseur non utilisé ici)
    warnings.simplefilter("ignore")
    from langgraph.graph import END, START, StateGraph  # noqa: E402

log = logging.getLogger("dalila.graphe")

# Nœuds d'action (une branche chacun) ; les libellés servent au schéma de l'Espace AFI
ACTIONS = {
    "accueil": "Accueil et menu",
    "tableau": "Synthèse en tableau",
    "budget": "Plan selon le budget",
    "comparer_regions": "Comparer des régions",
    "recherche_lots": "Rechercher des lots",
    "demander_surface": "Demander la surface",
    "recherche": "Relancer la recherche",
    "demarche": "Fiche de démarche AFI",
    "besoins": "Orienter selon le besoin",
    "contact": "Contact AFI",
    "secteur": "Conseil par secteur",
    "avantages": "Avantages et incitations",
    "comparer_zones": "Comparer des zones",
    "comparer_selection": "Comparer la sélection",
    "fiche_zone": "Fiche d'une zone",
    "connaissances": "Base de connaissances (RAG)",
    "projet": "Décrire le projet",
    "projet_d_abord": "Demander le projet du client",
    "projet_note": "Noter le projet du client",
    "non_couvert": "Service non couvert",
    "marches_publics": "Marchés publics : orienter vers Nejah",
    "formulaire": "Préremplir la demande",
    "prix_lot": "Prix d'un lot précis",
}


class EtatConversation(TypedDict, total=False):
    # entrée
    message: str
    session_id: str
    lang_hint: str | None
    contexte: dict
    voice: bool
    voice_lang: str | None
    # travail
    t0: float
    msg: str
    session: dict
    act: dict | None
    u: Any
    v: str
    plan: Any
    route: str
    route_args: dict
    u_action: Any          # question d'origine reprise après « parlez-moi de votre projet »
    user: Any              # client connecté (prénom, projet mémorisés) ou None
    text: str
    translated: bool
    labels: list
    speech: str | None     # texte lu à voix haute (mode vocal) : sans cette clé, LangGraph l'écarte et Dalila reste muette
    # sortie
    resultat: dict


# ----------------------------------------------------------------- graphe principal
def _comprendre(agent, S: EtatConversation) -> dict:
    return agent.n_comprendre(S)


def _decider(agent, S: EtatConversation) -> dict:
    return agent.n_decider(S)


def _agir(agent, node: str, S: EtatConversation) -> dict:
    return agent.n_agir(node, S)


def _rediger(agent, S: EtatConversation) -> dict:
    return agent.n_rediger(S)


def _journaliser(agent, S: EtatConversation) -> dict:
    return agent.n_journaliser(S)


def construire_conversation(agent):
    g = StateGraph(EtatConversation)
    g.add_node("comprendre", partial(_comprendre, agent))
    g.add_node("decider", partial(_decider, agent))
    for node in ACTIONS:
        g.add_node(node, partial(_agir, agent, node))
    g.add_node("rediger", partial(_rediger, agent))
    g.add_node("journaliser", partial(_journaliser, agent))
    g.add_edge(START, "comprendre")
    g.add_edge("comprendre", "decider")
    g.add_conditional_edges("decider", lambda S: S["route"], {n: n for n in ACTIONS})
    for node in ACTIONS:
        g.add_edge(node, "rediger")
    g.add_edge("rediger", "journaliser")
    g.add_edge("journaliser", END)
    return g.compile()


# ----------------------------------------------------------------- graphe « apprentissage contrôlé »
class EtatApprentissage(TypedDict, total=False):
    t0: float
    reformulations: int
    synonymes: list
    connaissances: list
    reindexe: bool


@lru_cache(maxsize=1)
def apprentissage():
    from app.learning import loop
    from app.semantic import search

    g = StateGraph(EtatApprentissage)
    g.add_node("miner_reformulations", lambda S: {"t0": time.time(), "reformulations": loop.mine_reformulations()})
    g.add_node("apprendre_synonymes", lambda S: {"synonymes": loop.learn_synonyms()})
    g.add_node("apprendre_connaissances", lambda S: {"connaissances": loop.learn_knowledge()})
    g.add_node("reindexer", lambda S: (search.rebuild(), {"reindexe": True})[1])
    g.add_edge(START, "miner_reformulations")
    g.add_edge("miner_reformulations", "apprendre_synonymes")
    g.add_edge("apprendre_synonymes", "apprendre_connaissances")
    # la recherche n'est reconstruite que si quelque chose a été publié (après les contrôles de check_synonym)
    g.add_conditional_edges("apprendre_connaissances",
                            lambda S: "reindexer" if (S.get("synonymes") or S.get("connaissances")) else END,
                            ["reindexer", END])
    g.add_edge("reindexer", END)
    return g.compile()


def schemas() -> dict[str, str]:
    """Schémas Mermaid des deux graphes (affichés dans l'Espace AFI → Fonctionnement technique)."""
    from app.agent.agent import agent
    a = agent()
    return {"conversation": a.graphe.get_graph().draw_mermaid().replace("graph TD;", "graph LR;"),
            "apprentissage": apprentissage().get_graph().draw_mermaid()}


# ----------------------------------------------------------------- démarche visible pendant l'attente
# Après chaque nœud, le serveur envoie au chat une étape lisible : ce que Dalila vient de faire et ce qu'elle fait ensuite.
LANG_NOMS = {"fr": "français", "en": "anglais", "ar": "arabe", "tn": "tunisien", "dz": "algérien", "ly": "libyen",
             "de": "allemand", "tr": "turc"}
TITRES = {"comprendre": "Comprendre la question", "decider": "Choisir la bonne action",
          "rediger": "Rédiger la réponse", "journaliser": "Enregistrer la conversation", **ACTIONS}


def suivant(node: str, S: dict) -> str | None:
    """Prochain nœud du graphe (le graphe est linéaire hors de l'arête `decider`)."""
    if node == "comprendre":
        return "decider"
    if node == "decider":
        return S.get("route")
    if node in ACTIONS:
        return "rediger"
    if node == "rediger":
        return "journaliser"
    return None


def decrire(node: str, S: dict, steps_avant: int = 0) -> list[str]:
    """Détails lisibles d'un nœud terminé, calculés depuis l'état du graphe (rien n'est inventé)."""
    from app.semantic.ontology import kg
    u, plan = S.get("u"), S.get("plan")
    if node == "comprendre" and u is not None:
        langue = LANG_NOMS.get(u.lang, u.lang) + (" en lettres latines (arabizi)" if u.lang in ("tn", "dz", "ly") and u.script == "latn" else "")
        out = [f"Langue détectée : {langue}"]
        if S.get("act"):
            out.append("Clic sur un bouton : la conversation continue")
        noms = []
        for m in u.link.mentions:
            if m.method == "fuzzy" and m.score < 0.92:      # rapprochements orthographiques incertains : non affichés
                continue
            lab = kg().label(m.key, "fr")
            if lab and lab != m.key and lab not in noms:       # libellé français connu de l'ontologie
                noms.append(lab)
        if noms:
            out.append("Notions reconnues : " + ", ".join(noms[:6]))
        c = u.crit
        crit = []
        if c.surface or c.surface_min or c.surface_max:
            crit.append(f"surface ≈ {int(c.surface or c.surface_max or c.surface_min):,} m²".replace(",", " "))
        if c.budget_total:
            crit.append(f"budget {int(c.budget_total):,} DT".replace(",", " "))
        if c.jobs:
            crit.append(f"{c.jobs} emplois")
        if crit:
            out.append("Critères : " + ", ".join(crit))
        if u.used_llm:
            out.append("Mots du dialecte expliqués par l'IA (Gemini)")
        return out
    if node == "decider":
        r = S.get("route")
        return [f"Branche choisie : {ACTIONS.get(r, r)}", "Choix fait par les règles et l'ontologie, pas par l'IA"]
    if node in ACTIONS and plan is not None:
        new = [s for s in plan.steps[steps_avant:] if not s.startswith(("graphe", "choix du visiteur"))]
        return [s if len(s) <= 120 else s[:117] + "…" for s in new[:4]] or ["Réponse préparée depuis les données de l'AFI"]
    if node == "rediger" and u is not None:
        if u.lang == "fr":
            return ["En français, directement depuis les données (sans appel à l'IA)"]
        ok = S.get("translated", True)
        return [f"En {LANG_NOMS.get(u.lang, u.lang)} : traduction par l'IA avec les chiffres verrouillés"
                + ("" if ok else " (une partie reste en français)")]
    return []
