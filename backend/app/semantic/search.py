"""Recherche par le sens dans la base de connaissances et les extraits de sources (BF17, BF14).

Index vectoriel en n-grammes de caractères (TF-IDF, local et gratuit) ; la requête est
enrichie des libellés français des concepts reconnus, ce qui rapproche une question posée en
tunisien, en allemand ou en turc des fiches rédigées en français. Un moteur d'embeddings
multilingue (Gemini) peut remplacer le TF-IDF par configuration (engines.embeddings).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.data import db, store
from app.lang.text import norm

_lock = threading.RLock()


@dataclass
class Doc:
    id: str            # kb:12, src:45, web:tia:3, learned:7
    kind: str          # kb | source | learned
    title: str
    text: str
    url: str | None
    lang: str


@dataclass
class Hit:
    doc: Doc
    score: float


class SemanticIndex:
    def __init__(self):
        self.docs: list[Doc] = []
        self.vec = None
        self.mat = None

    def build(self) -> None:
        docs: list[Doc] = []
        for k in db.connaissances():
            docs.append(Doc(f"kb:{k['id']}", "kb", k["question"], k["reponse"], _url_in(k["reponse"]), k["lang"] or "fr"))
        for r in store.query("SELECT * FROM learned_knowledge WHERE actif=1"):
            docs.append(Doc(f"learned:{r['id']}", "learned", r["question"], r["reponse"], r["source_url"], r["lang"] or "fr"))
        for s in db.sources_extraits():
            docs.append(Doc(f"src:{s['id']}", "source", s["titre"] or s["source"], s["contenu"] or "", s["url"], "fr"))
        for s in store.query("SELECT * FROM source_snippets"):
            docs.append(Doc(f"web:{s['id']}", "source", s["title"] or s["name"], s["content"] or "", s["url"], "fr"))
        corpus = [norm(f"{d.title} {d.title} {d.text[:3000]}") for d in docs]
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=1)
        mat = vec.fit_transform(corpus) if corpus else None
        with _lock:
            self.docs, self.vec, self.mat = docs, vec, mat

    def search(self, query: str, k: int = 5, kinds: tuple[str, ...] | None = None) -> list[Hit]:
        with _lock:
            if self.mat is None or not query.strip():
                return []
            q = self.vec.transform([norm(query)])
            scores = (self.mat @ q.T).toarray().ravel()
        order = np.argsort(-scores)
        out = []
        for i in order:
            d = self.docs[i]
            if kinds and d.kind not in kinds:
                continue
            out.append(Hit(d, float(scores[i])))
            if len(out) >= k:
                break
        return out

    def get(self, doc_id: str) -> Doc | None:
        return next((d for d in self.docs if d.id == doc_id), None)


def _url_in(text: str) -> str | None:
    import re
    m = re.search(r"(https?://[^\s)]+|www\.[^\s)]+)", text or "")
    return m.group(1).rstrip(".,;") if m else None


_INDEX: SemanticIndex | None = None


def index() -> SemanticIndex:
    global _INDEX
    with _lock:
        if _INDEX is None:
            _INDEX = SemanticIndex()
            _INDEX.build()
        return _INDEX


def rebuild() -> None:
    index().build()
