"""Boucle d'apprentissage automatique (BF18, BF19, BF21 ; BNF15 à BNF18).

1. Repérer : questions mal comprises, mal notées ou fréquentes (journal anonymisé).
2. Préparer des ajouts candidats :
   - synonyme : un mot inconnu relié à un concept, soit par le pivot du moteur d'IA,
     soit par la reformulation du visiteur dans la même conversation ;
   - connaissance : une question sans réponse, posée dans plusieurs conversations, à laquelle
     répond un extrait d'une source CONFIGURÉE (jamais la parole d'un visiteur).
3. Contrôler sans humain : plusieurs conversations distinctes, pas de chiffre ni de donnée
   personnelle, pas d'ambiguïté avec une autre famille, ontologie cohérente (raisonneur OWL-RL),
   jeu de test non dégradé. Sinon : rejet inscrit au journal.
4. Publier : nouvelle version du graphe, journal, réindexation. Annulation possible a posteriori.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time

from rdflib import Graph, Literal
from rdflib.namespace import SKOS

from app.config import settings
from app.core.security import anonymize, contains_pii
from app.data import store
from app.lang.text import ARABIC_CHARS, norm
from app.semantic import search
from app.semantic.linker import STOP, link
from app.semantic.ontology import kg, uri

log = logging.getLogger("dalila.learning")
_lock = threading.Lock()

LANG_TO_TAG = {"tn": "aeb", "dz": "arq", "ly": "ayl", "ar": "ar", "fr": "fr", "en": "en", "de": "de", "tr": "tr"}
NO_LEARN_CONCEPTS = {"prix", "disponibilite", "superficie"}  # jamais de chiffre ni de disponibilité


def tag_for(lang: str, word: str) -> str:
    base = LANG_TO_TAG.get(lang, lang)
    if lang in ("tn", "dz", "ly") and not ARABIC_CHARS.search(word):
        return base + "-Latn"
    return base


# --------------------------------------------------------------------------- 1-2. candidats
TEST_PREFIXES = ("eval-", "chk-", "test-")


def is_test_session(session_id: str | None) -> bool:
    return str(session_id or "").startswith(TEST_PREFIXES)


def record_pivot_candidates(log_id: int, session_id: str, lang: str, unknown: list[str], synonyms: list[dict]) -> int:
    """Appelé quand le moteur d'IA a compris là où les règles ont échoué : mot -> concept."""
    n = 0
    if is_test_session(session_id):
        return 0             # les jeux de test ne sont pas des visiteurs : on n'apprend pas d'eux
    unk = {norm(u) for u in unknown}
    for s in synonyms:
        word, sens = norm(str(s.get("mot", ""))), str(s.get("sens", ""))
        if not word or word not in unk:
            continue
        # Le SENS du mot (pas le sujet de toute la question) doit désigner un seul concept connu :
        # « يحب » = « aime » ne désigne rien et n'est donc jamais appris.
        keys = [m.key for m in link(sens, fuzzy=False).mentions]
        if len(set(keys)) == 1 and keys[0] not in NO_LEARN_CONCEPTS:
            store.execute("INSERT INTO learning_candidates (ts, word, concept, lang, session_id, log_id, origin) VALUES (?,?,?,?,?,?,?)",
                          (time.time(), word, keys[0], tag_for(lang, word), session_id, log_id, "pivot_ia"))
            n += 1
    return n


def mine_reformulations() -> int:
    """Mot inconnu dans une question ratée, suivie d'une reformulation comprise dans la même
    conversation : le concept apparu dans la reformulation est un candidat pour ce mot."""
    rows = store.query("SELECT id, session_id, lang, script, concepts, unknown_tokens, understood, avis, learned FROM logs ORDER BY session_id, id")
    n = 0
    for a, b in zip(rows, rows[1:]):
        if a["session_id"] != b["session_id"] or a["learned"] or is_test_session(a["session_id"]):
            continue
        failed = (a["understood"] == 0) or (a["avis"] == 0)
        if not failed or not b["understood"]:
            continue
        unk = [w for w in json.loads(a["unknown_tokens"] or "[]") if w not in STOP and not re.search(r"\d", w)]
        # Les mots repris dans la reformulation (« kbira » / « kbir ») ne sont pas le mot remplacé
        from rapidfuzz import fuzz
        kept_b = json.loads(b["unknown_tokens"] or "[]")
        unk = [w for w in unk if not any(fuzz.ratio(w, x) >= 80 for x in kept_b)]
        before = set(json.loads(a["concepts"] or "[]"))
        new = [c for c in json.loads(b["concepts"] or "[]") if c not in before and not re.fullmatch(r"[gz]\d+", c)]
        if len(unk) == 1 and len(new) == 1:
            store.execute("INSERT INTO learning_candidates (ts, word, concept, lang, session_id, log_id, origin) VALUES (?,?,?,?,?,?,?)",
                          (time.time(), unk[0], new[0], tag_for(a["lang"], unk[0]), a["session_id"], a["id"], "reformulation"))
            n += 1
        store.execute("UPDATE logs SET learned=1 WHERE id=?", (a["id"],))
    return n


# --------------------------------------------------------------------------- 3. contrôles
def regression_score(extra: tuple[str, str, str] | None = None) -> float:
    """Taux de compréhension du jeu de test (concepts attendus), éventuellement avec un ajout."""
    from app.learning.evaluate import load_testset
    k = kg()
    saved = None
    if extra:
        word, concept, tag = extra
        saved = dict(k.index)
        from app.semantic.ontology import LabelHit
        k.index.setdefault(norm(word), [])
        k.index[norm(word)] = k.index[norm(word)] + [LabelHit(concept, tag, word)]
    try:
        cases = [c for c in load_testset() if c.get("expect_concepts")]
        ok = sum(1 for c in cases if set(c["expect_concepts"]) <= set(link(c["q"]).keys()))
        return ok / max(1, len(cases))
    finally:
        if saved is not None:
            k.index = saved


def check_synonym(word: str, concept: str, tag: str, sessions: set[str]) -> tuple[bool, list[dict]]:
    cfg = settings().get_path("learning", {})
    k = kg()
    checks = []

    def add(name, ok, detail=""):
        checks.append({"controle": name, "ok": bool(ok), "detail": detail})
        return ok

    add("conversations distinctes", len(sessions) >= cfg.get("min_distinct_sessions", 3), f"{len(sessions)} conversation(s)")
    add("concept existant dans l'ontologie", concept in k.family, concept)
    add("concept autorisé (ni prix ni disponibilité)", concept not in NO_LEARN_CONCEPTS)
    add("aucun chiffre", not re.search(r"\d", word) or bool(re.search(r"[a-z]\d|\d[a-z]", word)), word)
    add("aucune donnée personnelle", not contains_pii(word) and anonymize(word) == word)
    add("longueur raisonnable", 2 <= len(word) <= 40)
    add("pas un mot outil", word not in STOP)
    existing = {h.key for h in k.index.get(norm(word), [])}
    fam = k.family.get(concept)
    clash = [e for e in existing if e != concept and k.family.get(e) != fam]
    add("pas d'ambiguïté avec une autre famille", not clash, ", ".join(clash))
    add("pas déjà connu", concept not in existing)
    if all(c["ok"] for c in checks):
        g = Graph()
        g.add((uri(concept), SKOS.altLabel, Literal(word, lang=tag)))
        consistent, problems = k.consistency(g)
        add("ontologie cohérente (raisonneur OWL-RL)", consistent, "; ".join(problems[:3]))
    if all(c["ok"] for c in checks):
        before = regression_score()
        after = regression_score((word, concept, tag))
        add("jeu de test non dégradé", after >= before, f"avant {before:.3f} / après {after:.3f}")
    return all(c["ok"] for c in checks), checks


# --------------------------------------------------------------------------- 4. publication
def publish(kind: str, concept: str | None, label: str | None, lang: str | None, payload: dict, evidence: dict,
            ok: bool, checks: list[dict]) -> int:
    k = kg()
    version = k.version + 1 if ok else k.version
    reason = "publié automatiquement" if ok else "rejeté : " + ", ".join(c["controle"] for c in checks if not c["ok"])
    cur = store.execute(
        "INSERT INTO learning_journal (ts, kind, concept, label, lang, payload, evidence, status, reason, checks, graph_version) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (time.time(), kind, concept, label, lang, json.dumps(payload, ensure_ascii=False), json.dumps(evidence, ensure_ascii=False),
         "published" if ok else "rejected", reason, json.dumps(checks, ensure_ascii=False), version))
    if ok:
        k.reload_learned()
        k.snapshot_learned()
    return cur.lastrowid


def learn_synonyms() -> list[int]:
    out = []
    rows = store.query("SELECT word, concept, lang, GROUP_CONCAT(DISTINCT session_id) sess, GROUP_CONCAT(id) ids, "
                       "GROUP_CONCAT(DISTINCT origin) origins FROM learning_candidates WHERE processed=0 "
                       "AND session_id NOT LIKE 'eval-%' AND session_id NOT LIKE 'chk-%' AND session_id NOT LIKE 'test-%' "
                       "GROUP BY word, concept, lang")
    need = settings().get_path("learning.min_distinct_sessions", 3)
    for r in rows:
        sessions = set((r["sess"] or "").split(","))
        if len(sessions) < need:
            continue   # pas encore assez de preuves : on attend
        done = store.query("SELECT id FROM learning_journal WHERE kind='synonym' AND concept=? AND label=? AND lang=?",
                           (r["concept"], r["word"], r["lang"]))
        ids = [int(x) for x in r["ids"].split(",")]
        store.execute(f"UPDATE learning_candidates SET processed=1 WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))
        if done:
            continue
        ok, checks = check_synonym(r["word"], r["concept"], r["lang"], sessions)
        jid = publish("synonym", r["concept"], r["word"], r["lang"], {"mot": r["word"], "concept": r["concept"]},
                      {"conversations": len(sessions), "origines": r["origins"], "candidats": ids}, ok, checks)
        out.append(jid)
        log.info("Apprentissage synonyme %s -> %s : %s", r["word"], r["concept"], "publié" if ok else "rejeté")
    return out


def learn_knowledge() -> list[int]:
    """Questions sans réponse récurrentes -> connaissance tirée d'une source configurée."""
    rows = [r for r in store.query("SELECT id, session_id, question, lang FROM logs WHERE intent IN ('hors_donnees') AND learned=0")
            if not is_test_session(r["session_id"])]
    if not rows:
        return []
    need = settings().get_path("learning.min_distinct_sessions", 3)
    configured = [u["url"] for u in settings().get_path("sources.urls", [])]
    ix = search.index()
    groups: dict[str, list[dict]] = {}
    for r in rows:
        groups.setdefault(norm(r["question"])[:60], []).append(r)
    out = []
    for key, items in groups.items():
        sessions = {i["session_id"] for i in items}
        if len(sessions) < need:
            continue
        q = items[0]["question"]
        hits = [h for h in ix.search(q, k=3, kinds=("source",)) if h.score >= 0.3]
        checks = [{"controle": "conversations distinctes", "ok": True, "detail": f"{len(sessions)}"}]
        hit = hits[0] if hits else None
        src_ok = bool(hit and hit.doc.url and any(hit.doc.url.startswith(c.split("/fr")[0].rstrip("/")) for c in configured + ["http://www.sicad.gov.tn", "https://www.afi.nat.tn"]))
        checks.append({"controle": "réponse appuyée sur une source configurée", "ok": src_ok, "detail": hit.doc.url if hit else "aucun extrait"})
        checks.append({"controle": "aucune donnée personnelle", "ok": not contains_pii(q)})
        ok = all(c["ok"] for c in checks)
        payload = {"question": q, "source": hit.doc.url if hit else None}
        jid = publish("knowledge", None, None, items[0]["lang"], payload, {"conversations": len(sessions)}, ok, checks)
        if ok:
            store.execute("INSERT INTO learned_knowledge (question, reponse, source_url, lang, journal_id, created) VALUES (?,?,?,?,?,?)",
                          (q, hit.doc.text[:1500], hit.doc.url, "fr", jid, time.time()))
            search.rebuild()
        for i in items:
            store.execute("UPDATE logs SET learned=1 WHERE id=?", (i["id"],))
        out.append(jid)
    return out


def run_learning_cycle() -> dict:
    if not _lock.acquire(blocking=False):
        return {"skipped": True}
    try:
        # Graphe LangGraph : miner → synonymes → connaissances → (réindexer si une publication a passé les contrôles)
        from app.agent.graphe import apprentissage
        t0 = time.time()
        S = apprentissage().invoke({})
        return {"candidats_reformulation": S.get("reformulations", 0), "synonymes": S.get("synonymes") or [],
                "connaissances": S.get("connaissances") or [], "reindexe": bool(S.get("reindexe")),
                "duree_s": round(time.time() - t0, 2)}
    finally:
        _lock.release()


def rollback(journal_id: int) -> bool:
    """BF21 : annule un ajout ; il n'est plus utilisé dans les réponses suivantes."""
    rows = store.query("SELECT * FROM learning_journal WHERE id=?", (journal_id,))
    if not rows or rows[0]["status"] != "published" or rows[0]["rolled_back_at"]:
        return False
    store.execute("UPDATE learning_journal SET rolled_back_at=?, status='rolled_back' WHERE id=?", (time.time(), journal_id))
    store.execute("UPDATE learned_knowledge SET actif=0 WHERE journal_id=?", (journal_id,))
    kg().reload_learned()
    search.rebuild()
    return True
