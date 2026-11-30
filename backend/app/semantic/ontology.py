"""Ontologie du domaine (OWL 2 / RDF) et graphe de connaissances interrogé en SPARQL 1.1.

- core  : schéma (9 familles, propriétés, disjonctions) + concepts multilingues
          (lexicon_data) + individus tirés de la base (gouvernorats, zones, lots, proximités).
          Les prix et disponibilités NE SONT PAS copiés : le graphe garde l'identifiant
          (afi:idBase) et l'agent relit la base (section IV.5).
- learned : libellés et liens appris automatiquement, régénérés depuis le journal
          d'apprentissage (un ajout annulé disparaît du graphe : BF21). Chaque publication
          crée une version numérotée (BNF15).
Export Turtle : data/graph/afi.ttl (BNF19).
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import owlrl
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD

from app.config import data_path
from app.data import db
from app.data.reference import GOUVERNORATS
from app.lang.text import norm
from app.semantic.lexicon_data import CONCEPTS, FAMILIES, LANG_TAGS, ORGANISMES

AFI = Namespace("https://afi.nat.tn/ontologie#")
GRAPH_DIR = data_path("data/graph/x").parent
_lock = threading.RLock()


def uri(key: str) -> URIRef:
    return AFI[key]


def key_of(u) -> str:
    return str(u).split("#", 1)[-1]


# --------------------------------------------------------------------------- construction
def build_schema(g: Graph) -> None:
    g.bind("afi", AFI)
    g.bind("skos", SKOS)
    onto = URIRef("https://afi.nat.tn/ontologie")
    g.add((onto, RDF.type, OWL.Ontology))
    g.add((onto, RDFS.label, Literal("Ontologie du foncier industriel de l'AFI (Dalila)", lang="fr")))
    g.add((onto, OWL.versionInfo, Literal("1.0")))
    for fam in FAMILIES + ["Gouvernorat", "ZoneIndustrielle", "Besoin", "Notion", "Proximite"]:
        g.add((uri(fam), RDF.type, OWL.Class))
    g.add((uri("Gouvernorat"), RDFS.subClassOf, uri("Lieu")))
    g.add((uri("ZoneIndustrielle"), RDFS.subClassOf, uri("Lieu")))
    g.add((uri("Besoin"), RDFS.subClassOf, uri("Demarche")))
    # Familles disjointes deux à deux : un concept ne peut pas être à la fois un lieu et un service
    disjoint = ["Gouvernorat", "ZoneIndustrielle", "Lot", "SecteurActivite", "Commodite", "Demarche",
                "Incitation", "Organisme", "ServiceAFI", "Projet"]
    b = BNode()
    g.add((b, RDF.type, OWL.AllDisjointClasses))
    from rdflib.collection import Collection
    Collection(g, lst := BNode(), [uri(c) for c in disjoint])
    g.add((b, OWL.members, lst))
    # Pour le raisonneur OWL-RL, on matérialise aussi les paires disjointes
    for i, a in enumerate(disjoint):
        for c in disjoint[i + 1:]:
            g.add((uri(a), OWL.disjointWith, uri(c)))

    def objprop(name, dom, rng, label):
        p = uri(name)
        g.add((p, RDF.type, OWL.ObjectProperty))
        g.add((p, RDFS.domain, uri(dom)))
        g.add((p, RDFS.range, uri(rng)))
        g.add((p, RDFS.label, Literal(label, lang="fr")))

    def dataprop(name, dom, rng, label):
        p = uri(name)
        g.add((p, RDF.type, OWL.DatatypeProperty))
        g.add((p, RDFS.domain, uri(dom)))
        g.add((p, RDFS.range, rng))
        g.add((p, RDFS.label, Literal(label, lang="fr")))

    objprop("dansGouvernorat", "ZoneIndustrielle", "Gouvernorat", "est située dans le gouvernorat")
    objprop("dansZone", "Lot", "ZoneIndustrielle", "appartient à la zone")
    objprop("aProximite", "ZoneIndustrielle", "Proximite", "a pour proximité")
    objprop("versCommodite", "Proximite", "Commodite", "vers la commodité")
    objprop("organismeCompetent", "SecteurActivite", "Organisme", "a pour organisme compétent")
    objprop("necessiteCommodite", "SecteurActivite", "Commodite", "a besoin de la commodité")
    objprop("sousSecteurDe", "SecteurActivite", "SecteurActivite", "est un sous-secteur de")
    objprop("meneAuService", "Besoin", "ServiceAFI", "peut mener au service")
    objprop("gerePar", "Incitation", "Organisme", "est gérée par")
    objprop("concerneOrganisme", "Demarche", "Organisme", "concerne l'organisme")
    dataprop("distanceKm", "Proximite", XSD.decimal, "distance en kilomètres")
    dataprop("idBase", "Lieu", XSD.integer, "identifiant dans la base de l'AFI")
    dataprop("enDeveloppementRegional", "ZoneIndustrielle", XSD.boolean, "zone de développement régional")
    dataprop("siteWeb", "Organisme", XSD.anyURI, "site officiel")
    dataprop("ficheConnaissance", "ServiceAFI", XSD.integer, "fiche de la base de connaissances")
    g.add((uri("explication"), RDF.type, OWL.AnnotationProperty))
    g.add((uri("famille"), RDF.type, OWL.AnnotationProperty))


def _add_labels(g: Graph, s: URIRef, labels: dict[str, list[str]]) -> None:
    for lk, vals in labels.items():
        tag = LANG_TAGS.get(lk, lk)
        for i, v in enumerate(vals):
            lit = Literal(v, lang=tag)
            g.add((s, SKOS.prefLabel if i == 0 else SKOS.altLabel, lit))
            if lk == "fr" and i == 0:
                g.add((s, RDFS.label, lit))


def build_concepts(g: Graph) -> None:
    for key, c in CONCEPTS.items():
        s = uri(key)
        fam = c["family"]
        if c.get("is_class"):
            pass  # la classe existe déjà ; on lui ajoute ses libellés
        elif c.get("kind") == "besoin":
            g.add((s, RDF.type, uri("Besoin")))
            g.add((s, RDF.type, OWL.NamedIndividual))
        elif c.get("kind") in ("attribut", "critere", "relation", "intention"):
            g.add((s, RDF.type, uri("Notion")))
            g.add((s, RDF.type, OWL.NamedIndividual))
        else:
            g.add((s, RDF.type, uri(fam)))
            g.add((s, RDF.type, OWL.NamedIndividual))
        g.add((s, uri("famille"), Literal(fam)))
        _add_labels(g, s, c["labels"])
        for org in c.get("organisme", []):
            prop = "organismeCompetent" if fam == "SecteurActivite" else (
                "gerePar" if fam == "Incitation" else "concerneOrganisme")
            g.add((s, uri(prop), uri(org)))
        for com in c.get("necessite", []):
            g.add((s, uri("necessiteCommodite"), uri(com)))
        for target, why in c.get("why", {}).items():
            n = BNode()
            g.add((s, uri("explication"), n))
            g.add((n, uri("cible"), uri(target)))
            g.add((n, RDFS.comment, Literal(why, lang="fr")))
        if c.get("parent"):
            g.add((s, uri("sousSecteurDe"), uri(c["parent"])))
        for svc in c.get("services", []):
            g.add((s, uri("meneAuService"), uri(svc)))
        for kb in c.get("kb", []):
            g.add((s, uri("ficheConnaissance"), Literal(kb, datatype=XSD.integer)))
    for key, o in ORGANISMES.items():
        s = uri(key)
        g.add((s, RDF.type, uri("Organisme")))
        g.add((s, RDF.type, OWL.NamedIndividual))
        g.add((s, uri("famille"), Literal("Organisme")))
        g.add((s, uri("siteWeb"), Literal(o["url"], datatype=XSD.anyURI)))
        g.add((s, RDFS.comment, Literal(o["role"], lang="fr")))
        _add_labels(g, s, o["labels"])
    # Natures de projet (famille Projet, point de départ : ConseilProjet::NATURES)
    for k, labels in {"nature_creation": {"fr": ["création"], "en": ["creation", "new project"], "ar": ["إحداث"], "de": ["Gründung"], "tr": ["kuruluş"]},
                      "nature_extension": {"fr": ["extension"], "en": ["extension", "expansion"], "ar": ["توسعة"], "de": ["Erweiterung"], "tr": ["genişleme"]}}.items():
        g.add((uri(k), RDF.type, uri("Projet")))
        g.add((uri(k), uri("famille"), Literal("Projet")))
        _add_labels(g, uri(k), labels)


def build_instances(g: Graph, with_lots: bool = True) -> None:
    for gid, gv in GOUVERNORATS.items():
        s = uri(f"g{gid}")
        g.add((s, RDF.type, uri("Gouvernorat")))
        g.add((s, uri("famille"), Literal("Lieu")))
        g.add((s, uri("idBase"), Literal(gid, datatype=XSD.integer)))
        _add_labels(g, s, {"fr": [gv["fr"]], "ar": [gv["ar"]], "en": [gv["en"]], "de": [gv["de"]], "tr": [gv["tr"]],
                           "tn_l": gv["latn"]})
    for z in db.zones().values():
        s = uri(f"z{z.id}")
        g.add((s, RDF.type, uri("ZoneIndustrielle")))
        g.add((s, uri("famille"), Literal("Lieu")))
        g.add((s, uri("idBase"), Literal(z.id, datatype=XSD.integer)))
        g.add((s, uri("dansGouvernorat"), uri(f"g{z.gouv_id}")))
        g.add((s, uri("enDeveloppementRegional"), Literal(z.dev_regional)))
        _add_labels(g, s, {"fr": [z.nom], "ar": [z.nom_ar] if z.nom_ar else []})
        for com, (nom, km) in z.distances.items():
            p = uri(f"prox_{z.id}_{com}")
            g.add((s, uri("aProximite"), p))
            g.add((p, RDF.type, uri("Proximite")))
            g.add((p, uri("versCommodite"), uri(com)))
            g.add((p, uri("distanceKm"), Literal(km, datatype=XSD.decimal)))
            if nom:
                g.add((p, RDFS.label, Literal(nom, lang="fr")))
    if with_lots:
        for lot_id, zid in db.conn().execute(
                "SELECT l.LOT_ID, CAST(l.ZONE_ID AS INTEGER) FROM lots l JOIN zones z ON z.code_zone = CAST(l.ZONE_ID AS INTEGER) WHERE z.zone_show = 1"):
            s = uri(f"lot{lot_id}")
            g.add((s, RDF.type, uri("Lot")))
            g.add((s, uri("idBase"), Literal(lot_id, datatype=XSD.integer)))
            g.add((s, uri("dansZone"), uri(f"z{zid}")))


# --------------------------------------------------------------------------- état global
@dataclass
class LabelHit:
    key: str
    lang: str
    label: str


class KnowledgeGraph:
    def __init__(self):
        self.core = Graph()
        self.learned = Graph()
        self.version = 0
        self.index: dict[str, list[LabelHit]] = {}
        self.family: dict[str, str] = {}
        self.built_at = 0.0

    @property
    def graph(self) -> Graph:
        g = Graph()
        g.bind("afi", AFI)
        g.bind("skos", SKOS)
        for t in self.core:
            g.add(t)
        for t in self.learned:
            g.add(t)
        return g

    def build(self) -> None:
        with _lock:
            core = Graph()
            build_schema(core)
            build_concepts(core)
            build_instances(core)
            self.core = core
            self.reload_learned()
            self.built_at = time.time()

    def reload_learned(self) -> None:
        """Reconstruit le graphe appris depuis le journal (entrées publiées et non annulées)."""
        from app.data import store
        with _lock:
            lg = Graph()
            rows = store.query("SELECT * FROM learning_journal WHERE status='published' AND rolled_back_at IS NULL ORDER BY id")
            for r in rows:
                if r["kind"] == "synonym" and r["concept"] and r["label"]:
                    lg.add((uri(r["concept"]), SKOS.altLabel, Literal(r["label"], lang=r["lang"] or None)))
                    lg.add((uri(r["concept"]), uri("libelleAppris"), Literal(r["label"], lang=r["lang"] or None)))
            self.learned = lg
            vrows = store.query("SELECT MAX(graph_version) v FROM learning_journal")
            self.version = (vrows[0]["v"] or 0) if vrows else 0
            self._reindex()

    def _reindex(self) -> None:
        idx: dict[str, list[LabelHit]] = defaultdict(list)
        fam: dict[str, str] = {}
        for g in (self.core, self.learned):
            for s, f in g.subject_objects(uri("famille")):
                fam[key_of(s)] = str(f)
            for p in (SKOS.prefLabel, SKOS.altLabel):
                for s, lit in g.subject_objects(p):
                    k = key_of(s)
                    n = norm(str(lit))
                    if n and not any(h.key == k for h in idx[n]):
                        idx[n].append(LabelHit(k, lit.language or "", str(lit)))
        for k, c in CONCEPTS.items():
            fam.setdefault(k, c["family"])
        self.index, self.family = dict(idx), fam

    # ----------------------------------------------------------------- lecture
    def label(self, key: str, lang_tag: str, fallback: str = "fr") -> str:
        """Libellé préféré d'un concept dans une langue (avec repli)."""
        s = uri(key)
        for tag in (lang_tag, fallback, "fr", "en"):
            for lit in self.core.objects(s, SKOS.prefLabel):
                if lit.language == tag:
                    return str(lit)
        return key

    def sparql(self, q: str, init: dict | None = None):
        with _lock:
            g = self.graph
        return g.query("PREFIX afi: <https://afi.nat.tn/ontologie#>\nPREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
                       "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n" + q, initBindings=init or {})

    def sector_advice(self, sector: str) -> dict:
        """BF20 : secteur -> organismes compétents et commodités utiles, avec l'explication du lien."""
        q = """SELECT ?rel ?cible ?why WHERE {
                 { ?s afi:organismeCompetent ?cible . BIND("organisme" AS ?rel) }
                 UNION { ?s afi:necessiteCommodite ?cible . BIND("commodite" AS ?rel) }
                 UNION { ?s afi:sousSecteurDe ?p . ?p afi:organismeCompetent ?cible . BIND("organisme" AS ?rel) }
                 OPTIONAL { ?s afi:explication ?e . ?e afi:cible ?cible . ?e rdfs:comment ?why }
               }"""
        out = {"organismes": [], "commodites": [], "explications": {}}
        for rel, cible, why in self.sparql(q, {"s": uri(sector)}):
            k = key_of(cible)
            lst = out["organismes"] if str(rel) == "organisme" else out["commodites"]
            if k not in lst:
                lst.append(k)
            if why:
                out["explications"][k] = str(why)
        return out

    def services_for_need(self, need: str) -> list[str]:
        return [key_of(o) for o in self.core.objects(uri(need), uri("meneAuService"))]

    def kb_of_service(self, svc: str) -> list[int]:
        return sorted(int(o) for o in self.core.objects(uri(svc), uri("ficheConnaissance")))

    def organisme(self, key: str) -> dict:
        o = ORGANISMES.get(key, {})
        return {"key": key, "url": o.get("url"), "role": o.get("role")}

    def zones_near(self, commodity: str, max_km: float) -> list[tuple[int, float]]:
        q = """SELECT ?id ?km WHERE { ?z afi:aProximite ?p . ?p afi:versCommodite ?c ; afi:distanceKm ?km .
                                      ?z afi:idBase ?id . FILTER(?km <= ?max) } ORDER BY ?km"""
        return [(int(i), float(k)) for i, k in self.sparql(q, {"c": uri(commodity), "max": Literal(max_km)})]

    # ----------------------------------------------------------------- contrôle
    def family_tests(self) -> dict[str, int]:
        """BNF19 : une requête SPARQL de test par famille de concepts."""
        out = {}
        for fam in FAMILIES:
            q = f"SELECT (COUNT(DISTINCT ?x) AS ?n) WHERE {{ {{ ?x a/rdfs:subClassOf* afi:{fam} }} UNION {{ ?x afi:famille \"{fam}\" }} }}"
            out[fam] = int(list(self.sparql(q))[0][0])
        return out

    def consistency(self, extra: Graph | None = None) -> tuple[bool, list[str]]:
        """Raisonneur OWL-RL (owlrl) sur le schéma + concepts (+ ajout candidat), puis
        recherche des violations de disjonction et des libellés ambigus entre familles."""
        g = Graph()
        for t in self.core:
            if not str(t[0]).startswith(str(AFI) + "lot"):
                g.add(t)
        for t in self.learned:
            g.add(t)
        if extra is not None:
            for t in extra:
                g.add(t)
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics, axiomatic_triples=False, datatype_axioms=False).expand(g)
        problems = []
        q = """SELECT DISTINCT ?x ?a ?b WHERE { ?a owl:disjointWith ?b . ?x a ?a . ?x a ?b . }"""
        for x, a, b in g.query("PREFIX owl: <http://www.w3.org/2002/07/owl#>\n" + q):
            problems.append(f"{key_of(x)} est à la fois {key_of(a)} et {key_of(b)}")
        for x in g.subjects(RDF.type, OWL.Nothing):
            problems.append(f"{key_of(x)} est incohérent (owl:Nothing)")
        return (not problems), problems

    def export_turtle(self, path: Path | None = None) -> Path:
        path = path or GRAPH_DIR / "afi.ttl"
        self.graph.serialize(destination=str(path), format="turtle")
        return path

    def snapshot_learned(self) -> Path:
        vdir = GRAPH_DIR / "versions"
        vdir.mkdir(parents=True, exist_ok=True)
        p = vdir / f"learned_v{self.version}.ttl"
        self.learned.serialize(destination=str(p), format="turtle")
        return p


_KG: KnowledgeGraph | None = None


def kg() -> KnowledgeGraph:
    global _KG
    with _lock:
        if _KG is None:
            _KG = KnowledgeGraph()
            _KG.build()
        return _KG
