"""Agent Dalila : comprend, décide, enchaîne les outils, rédige dans la langue du visiteur.

Étapes 2 à 7 du processus (section III) :
  compréhension (nlu) → décision (plan) → recherche des faits (tools) → rédaction (gabarits
  dans la langue + traduction verrouillée des textes de la base) → réponse (texte, boutons,
  zones cliquables, lecture vocale) → journal.
Le moteur d'IA n'est jamais la source d'un chiffre ; s'il tombe en panne, la réponse part
quand même, en texte (BNF4).
"""
from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from app.agent import advisor, tools
from app.agent.nlu import Criteria, Understanding, understand
from app.agent import projet
from app.config import settings
from app.core.security import clean_input, looks_like_injection
from app.data import db, store
from app.engines.llm import llm
from app.lang.arabizi import to_arabic
from app.lang.i18n import LANG_TAG, SPOKEN_UNITS, is_rtl, service_name, t, variant
from app.lang.text import norm
from app.semantic.ontology import kg

log = logging.getLogger("dalila.agent")
Block = tuple[str, object]  # ("tpl", fn(v)->str) | ("fr", texte français à traduire)


# ----------------------------------------------------------------- mise en forme
def fmt(n: float | int | None) -> str:
    if n is None:
        return "?"
    n = round(float(n), 1)
    s = f"{int(n):,}".replace(",", " ") if n == int(n) else f"{n:,.1f}".replace(",", " ")
    return s


LECTURE_MAX = 330   # ≈ 25 s de voix : au-delà, Dalila lit l'essentiel et renvoie à l'écran


def _part_arabe(s: str) -> float:
    lettres = [c for c in s if c.isalpha()]
    return sum("\u0600" <= c <= "\u06FF" for c in lettres) / len(lettres) if lettres else 0.0


def speech_court(text: str, sv: str) -> str:
    """Texte lu à voix haute, dans UNE seule langue et assez court pour être écouté.

    - les lignes écrites dans une autre écriture que la réponse (adresse, sigles, contact en français dans une
      réponse en arabe…) ne sont pas lues : la voix ne passe jamais d'une langue à une autre ; elles restent à l'écran ;
    - réponse longue : l'essentiel (≈ 25 s, coupé en fin de phrase), puis « vous pouvez voir le reste ici »
      et une question pour continuer (celle de la réponse si elle en pose une, sinon « dites-moi sur quoi je peux vous guider »).
    """
    rtl = sv in ("ar", "tn", "dz", "ly")
    lines = [re.sub(r"[ \t]+", " ", x).strip(" ,") for x in text.split("\n")]
    lines = [x for x in lines if x and any(c.isalpha() for c in x)]
    lines = [x for x in lines if (_part_arabe(x) >= 0.4) == rtl]
    if not lines:
        return ""
    question = lines[-1] if lines[-1].endswith(("?", "؟")) else ""
    if sum(len(x) + 1 for x in lines) <= LECTURE_MAX:
        return "\n".join(lines)
    gardees, total = [], 0
    for x in (lines[:-1] if question else lines):
        reste = LECTURE_MAX - total
        if len(x) <= reste:
            gardees.append(x)
            total += len(x) + 1
            continue
        # la ligne qui dépasse est coupée en fin de phrase, jamais au milieu d'un mot
        morceau = ""
        for ph in re.split(r"(?<=[.!?؟;:])\s+", x):
            if len(morceau) + len(ph) + 1 > reste:
                break
            morceau = (morceau + " " + ph).strip()
        if morceau and (not gardees or len(morceau) > 40):
            gardees.append(morceau)
        elif not gardees:                      # une seule très longue phrase : coupée au dernier mot entier
            gardees.append(x[:reste].rsplit(" ", 1)[0].rstrip(",;:") + "…")
        break
    while len(gardees) > 1 and gardees[-1].endswith((":", "：")):   # titre d'une liste qui ne sera pas lue
        gardees.pop()
    return "\n".join(gardees + [t("speech_more", sv), question or t("speech_guide", sv)])


def arab_variant(v: str) -> str:
    return v[:-2] if v.endswith("_l") else v


def gname(gid: int, v: str) -> str:
    lang = "ar" if is_rtl(v) else v if v in ("fr", "en", "de", "tr") else "fr"
    return tools.gouv_name(gid, lang)


def zname(z: db.Zone, v: str) -> str:
    return (z.nom_ar or z.nom) if is_rtl(v) else z.nom


def ztag(z: db.Zone, v: str) -> str:
    return f"[[ZONE:{z.id}:{zname(z, v)}]]"


_LOT_WORD = {"fr": "Lot", "en": "Plot", "de": "Los", "tr": "Parsel", "ar": "قطعة", "tn": "قطعة", "dz": "قطعة", "ly": "قطعة"}


def lottag(l: db.Lot, v: str) -> str:
    return f"[[LOT:{l.id}:{_LOT_WORD.get(v, 'Lot')} {l.num}]]"


def price(z: db.Zone, v: str) -> str:
    return t("price_m2", v, p=fmt(z.prix_m2)) if z.prix_m2 is not None else t("price_request", v)


def cname(key: str, v: str) -> str:
    """Libellé d'un concept de l'ontologie dans la variante (avec replis dialecte → arabe / français)."""
    chain = {"tn_l": ["aeb-Latn", "fr"], "dz_l": ["arq-Latn", "aeb-Latn", "fr"], "ly_l": ["ayl-Latn", "aeb-Latn", "fr"],
             "tn": ["aeb", "ar"], "dz": ["arq", "ar"], "ly": ["ayl", "ar"]}.get(v, [LANG_TAG.get(v, v), "fr"])
    for tag in chain:
        lab = kg().label(key, tag, fallback=tag)
        if lab != key:
            return lab
    return key


# ----------------------------------------------------------------- réponse
@dataclass
class Plan:
    blocks: list[Block] = field(default_factory=list)
    choices: list[tuple[Callable[[str], str], dict]] = field(default_factory=list)
    source: str = "agent"
    intent: str = "inconnu"
    steps: list[str] = field(default_factory=list)
    zones: list[int] = field(default_factory=list)
    form: dict | None = None
    open_zone: int | None = None
    understood: bool = True

    def say(self, fn: Callable[[str], str]) -> None:
        self.blocks.append(("tpl", fn))

    def say_fr(self, text: str) -> None:
        if text and text.strip():
            self.blocks.append(("fr", text.strip()))

    def choice(self, label_fn: Callable[[str], str], action: dict) -> None:
        self.choices.append((label_fn, action))


class Agent:
    def __init__(self):
        self.cfg = settings()
        self._learn_counter = 0
        self._graphe = None

    # ------------------------------------------------------------- graphes LangGraph
    @property
    def graphe(self):
        if self._graphe is None:
            from app.agent.graphe import construire_conversation
            self._graphe = construire_conversation(self)
        return self._graphe

    # ------------------------------------------------------------- point d'entrée
    def handle(self, message: str, session_id: str, history: list[dict] | None = None, lang_hint: str | None = None,
               contexte: dict | None = None, voice: bool = False, voice_lang: str | None = None, user: dict | None = None) -> dict:
        """Une conversation = un passage dans le graphe : comprendre → decider → (action) → rediger → journaliser."""
        out = self.graphe.invoke({"message": message, "session_id": session_id, "lang_hint": lang_hint,
                                  "contexte": contexte or {}, "voice": voice, "voice_lang": voice_lang, "user": user})
        return out["resultat"]

    def handle_stream(self, message: str, session_id: str, lang_hint: str | None = None, contexte: dict | None = None,
                      voice: bool = False, voice_lang: str | None = None, user: dict | None = None):
        """Même passage dans le graphe que handle(), mais chaque étape est envoyée dès qu'elle se termine :
        le chat affiche la démarche de Dalila en direct (« en cours » puis « fait », avec les détails)."""
        from app.agent.graphe import TITRES, decrire, suivant
        t0 = time.time()
        S = {"message": message, "session_id": session_id, "lang_hint": lang_hint, "contexte": contexte or {},
             "voice": voice, "voice_lang": voice_lang, "user": user}
        yield {"type": "en_cours", "node": "comprendre", "titre": TITRES["comprendre"]}
        nb_steps = 0
        for chunk in self.graphe.stream(dict(S), stream_mode="updates"):
            for node, upd in chunk.items():
                S.update(upd or {})
                ms = int((time.time() - t0) * 1000)
                if node != "journaliser":
                    yield {"type": "etape", "node": node, "titre": TITRES.get(node, node), "details": decrire(node, S, nb_steps), "ms": ms}
                plan = S.get("plan")
                nb_steps = len(plan.steps) if plan is not None else 0
                nxt = suivant(node, S)
                if nxt and nxt != "journaliser":
                    yield {"type": "en_cours", "node": nxt, "titre": TITRES.get(nxt, nxt)}
        yield {"type": "resultat", "data": S["resultat"]}

    # ---- nœud « comprendre » : langue, concepts, critères, bouton cliqué
    def n_comprendre(self, S: dict) -> dict:
        t0 = time.time()
        max_chars = self.cfg.get_path("app.max_message_chars", 500)
        msg = clean_input(S.get("message") or "", max_chars)
        state = store.session_get(S["session_id"])
        user = S.get("user")
        memo = []
        if user and not state.get("profil_charge"):
            # Mémoire : une nouvelle conversation d'un client connecté reprend son prénom et son projet
            prof = user.get("profil") or {}
            if user.get("nom"):
                state["nom"] = user["nom"]
            if prof.get("project") and not projet.connu(state):   # le projet dit dans cette conversation reste prioritaire
                state["project"] = {**dict(prof["project"]), **(state.get("project") or {})}
            state["profil_charge"] = True
            memo = [k for k in ("nom", "project") if state.get(k)]
        lang_hint, voice_lang = S.get("lang_hint"), S.get("voice_lang")
        prev_lang = state.get("lang") or (lang_hint if lang_hint in self.cfg.get_path("languages.active", []) else None)
        pending = state.get("pending", {})
        act = (pending.get(norm(msg)) or _GLOBAL_CHOICES.get(norm(msg))) if msg else None
        if act:  # clic sur un bouton (ou texte identique) : la langue reste celle de la conversation
            u = understand(msg, prev_lang, allow_llm=False)
            u.lang, u.script = state.get("lang", u.lang), state.get("script", u.script)
        else:
            u = understand(msg, prev_lang)
            # Message très court (un nombre, « ok ») : on garde la langue de la conversation
            if prev_lang and len(msg.split()) <= 1 and not u.link.mentions:
                u.lang, u.script = prev_lang, state.get("script", u.script)
            # Question dictée en tunisien (ar-TN) : la transcription ressemble souvent à de l'arabe
            # standard ; la langue PARLÉE fait foi, on répond donc en dialecte.
            if voice_lang in ("tn", "dz", "ly") and u.script == "arab" and u.lang == "ar":
                u.lang = voice_lang
        active = self.cfg.get_path("languages.active", [])
        if u.lang not in active:
            u.lang = self.cfg.get_path("languages.default", "fr")
        v = variant(u.lang, u.script)
        state["lang"], state["script"] = u.lang, u.script
        plan = Plan()
        plan.steps.append(self._describe_understanding(u))
        if memo:
            plan.steps.append("mémoire du client chargée : " + ", ".join({"nom": "prénom", "project": "projet"}[k] for k in memo))
        if msg and not act and not state.get("titre"):
            state["titre"] = re.sub(r"\s+", " ", msg)[:60]      # titre de la conversation (historique du client)
        nom = _prenom(msg)
        if nom:      # « ena esmi Iheb » : gardé pour la conversation (et le profil), jamais envoyé à l'IA
            state["nom"] = nom
            plan.steps.append("prénom mémorisé (non transmis à l'IA)")
        return {"t0": t0, "msg": msg, "session": state, "act": act, "u": u, "v": v, "plan": plan}

    # ---- nœud « decider » : arête conditionnelle vers un nœud d'action (règles + ontologie, pas le LLM)
    def n_decider(self, S: dict) -> dict:
        u, state, plan = S["u"], S["session"], S["plan"]
        # réponse concise : conseils, hypothèses et scénarios seulement si la question en demande
        # (un clic sur un bouton garde le choix de la question d'origine)
        if not S.get("act"):
            texte = " ".join(x for x in (u.text, u.pivot_fr) if x)
            state["conseil"] = demande_conseil(texte)
            state["organisme"] = demande_organisme(texte)
            if state["conseil"]:
                plan.steps.append("le client demande un conseil → conseils inclus")
        try:
            if S.get("act"):
                plan.steps.append(f"choix du visiteur : {S['act'].get('do')}")
                route, args = self._route_action(S["act"], state)
            else:
                route, args = self._route(u, state, S["v"], S.get("contexte") or {})
        except Exception:
            log.exception("Erreur de routage")
            route, args = "accueil", {}
        upd = {}
        try:
            route, args, upd = self._projet_d_abord(route, args, S)
        except Exception:
            log.exception("Erreur de la question projet")
        plan.steps.append(f"graphe : decider → {route}")
        return {"route": route, "route_args": args, "session": state, "plan": plan, **upd}

    def _projet_d_abord(self, route: str, args: dict, S: dict) -> tuple[str, dict, dict]:
        """Avant de proposer des lots, Dalila connaît le projet : la maquette 3D montrée sera adaptée (usine,
        entrepôt, atelier, bureaux). Le projet vient du message, de la mémoire du client ou de sa réponse."""
        u, state, plan = S["u"], S["session"], S["plan"]
        if route == "reprise_recherche":          # bouton « Entrepôt / logistique »… : on reprend la question d'origine
            plan.steps.append(f"projet choisi par le client → bâtiment « {state['project']['type']} »")
            return self._reprendre(S)
        proj = state.setdefault("project", {})
        typ, sect = projet.detecter(" ".join(x for x in (u.text, u.pivot_fr) if x), u.sectors)
        if typ and not S.get("act"):
            if proj.get("type") != typ:
                plan.steps.append(f"projet reconnu dans le message → bâtiment « {typ} »")
            proj["type"] = typ
            if sect:
                proj["sector"] = sect
        # Réponse libre à « A7kili 3la projet mte3ek » : le texte décrit le projet, puis on reprend la question d'origine
        if state.get("expect") == "project_type" and not S.get("act"):
            state["expect"] = None
            proj.setdefault("type", typ or "usine")
            proj["description"] = u.anon[:160]
            plan.steps.append(f"projet décrit par le client → bâtiment « {proj['type']} »")
            return self._reprendre(S)
        # « Mon projet est une boîte de développement web » : le client décrit son projet sans autre demande
        # → on le note (mémoire) et on propose la suite, au lieu de chercher une réponse dans la base de connaissances
        if typ and not S.get("act") and route in ("connaissances", "accueil", "projet", "besoins") and \
                (projet.PARLE_PROJET.search(u.text or "") or state.get("expect") == "project"):
            state["expect"] = None
            proj["description"] = u.anon[:160]
            plan.steps.append(f"projet décrit par le client → bâtiment « {typ} »")
            return "projet_note", {}, {}
        # « Quel est le prix à Sousse ? », « Où se trouve la zone de Bizerte ? », « Quels lots à Sfax ? » : une question
        # d'information reçoit sa réponse (zones, prix, lots disponibles) ; le projet n'est demandé qu'avant de
        # CHOISIR des lots pour le client (superficie, proximité, budget…).
        c = u.crit
        # « Combien coûte un lot de 2000 m² à Nabeul ? » : une question de prix reçoit les lots et leur prix
        texte = " ".join(x for x in (u.text, u.pivot_fr) if x)
        lieu = bool(u.gouvs or u.zones)
        prix_demande = route == "recherche_lots" and not S.get("act") and "prix" in u.keys() and lieu
        # « Je cherche un lot à Sousse » est une recherche (le projet est demandé) ; « Quels lots à Sousse ? » une information
        apercu = prix_demande or (route == "recherche_lots" and not S.get("act") and lieu and not _RECHERCHE.search(texte)
                                  and not c.any_surface() and not c.price_max_m2
                  and not c.budget_total and "moins_cher" not in u.keys() and state.get("expect") != "surface"
                  and not [x for x in u.commodities if x in ("port", "aeroport", "gare", "autoroute", "route_nationale")])
        if apercu:
            plan.steps.append("question d'information (prix, lieu, disponibilité) → réponse directe, sans demander le projet")
        if route in ("recherche_lots", "recherche", "budget") and not projet.connu(state) and not apercu:
            state["reprendre"] = {"message": S["msg"], "route": route, "args": args}
            state["expect"] = "project_type"
            return "projet_d_abord", {}, {}
        return route, args, {}

    def _reprendre(self, S: dict) -> tuple[str, dict, dict]:
        """Reprend la question posée avant « parlez-moi de votre projet », avec le projet maintenant connu."""
        state = S["session"]
        rep = state.pop("reprendre", None)
        if not rep:
            return "demander_surface", {}, {}
        u0 = understand(rep["message"], state.get("lang"))
        u0.lang, u0.script = S["u"].lang, S["u"].script
        route, args = self._route(u0, state, S["v"], S.get("contexte") or {})
        if route not in ("recherche_lots", "recherche", "budget"):
            route, args = rep["route"], rep["args"]
        S["plan"].steps.append(f"reprise de la question : « {u0.anon[:60]} »")
        return route, args, {"u_action": u0}

    # ---- nœuds d'action : un outil métier chacun ; une panne devient une réponse de secours (BNF4)
    def n_agir(self, node: str, S: dict) -> dict:
        u, state, plan, v = S.get("u_action") or S["u"], S["session"], S["plan"], S["v"]
        try:
            self._execute(node, S.get("route_args") or {}, u, state, plan, v, S.get("contexte") or {})
        except Exception:
            log.exception("Erreur de l'agent (nœud %s)", node)
            steps = plan.steps
            plan = Plan(source="secours", intent="erreur", understood=False)
            plan.steps = steps + [f"nœud {node} en échec : réponse de secours"]
            plan.say(lambda vv: t("no_info", vv))
            self._contact(plan)
        return {"plan": plan, "session": state}

    # ---- nœud « rediger » : texte dans la langue du visiteur (traduction verrouillée), boutons, voix
    def n_rediger(self, S: dict) -> dict:
        u, state, plan, v, msg = S["u"], S["session"], S["plan"], S["v"], S["msg"]
        if looks_like_injection(msg):
            plan.steps.append("garde-fou : consigne cachée détectée dans la question, ignorée")
        explained = _explained_words(u)
        if explained and plan.intent not in ("accueil",):
            plan.blocks.insert(0, ("fr", "[[SEC:compris]]J'ai compris : " + " ; ".join(explained) + ". [[SEC:/]]"))
            plan.steps.append(f"mots expliqués par l'IA → {explained}")
        text, translated_ok = self._render(plan, u.lang, u.script, v)
        # boutons -> balises [[CHOIX:…]] + mémorisation pour le tour suivant
        pend, labels = {}, []
        for label_fn, action in plan.choices:
            label = label_fn(v)
            labels.append(label)
            pend[norm(label)] = action
        state["pending"] = pend
        if labels:
            text += "\n" + "".join(f"[[CHOIX:{lab}]]" for lab in labels)
        speech = self._speech(plan, u.lang, u.script, v) if S.get("voice") else None
        return {"text": text, "translated": translated_ok, "labels": labels, "speech": speech, "session": state}

    # ---- nœud « journaliser » : journal, candidats d'apprentissage, mémoire de la conversation
    def n_journaliser(self, S: dict) -> dict:
        u, state, plan, v, text = S["u"], S["session"], S["plan"], S["v"], S["text"]
        session_id = S["session_id"]
        latency = int((time.time() - S["t0"]) * 1000)
        log_id = store.log_turn(session_id=session_id, question=u.anon, lang=u.lang, script=u.script,
                                intent=plan.intent, concepts=sorted(u.keys()), unknown_tokens=u.link.unknown,
                                confidence=u.lang_conf, answer=text, source=plan.source,
                                action=str(plan.open_zone or ""), latency_ms=latency,
                                understood=int(plan.understood))
        if u.used_llm and u.llm_synonyms and u.link.unknown:
            from app.learning.loop import record_pivot_candidates
            record_pivot_candidates(log_id, session_id, u.lang, u.link.unknown, u.llm_synonyms)
        state.setdefault("turns", 0)
        state["turns"] += 1
        user = S.get("user")
        proposer = False
        if not user and projet.connu(state) and not state.get("compte_propose") and state["turns"] >= 2:
            proposer = state["compte_propose"] = True      # « créez votre espace pour que je m'en souvienne »
        store.session_set(session_id, state)
        self._maybe_learn()
        proj = state.get("project") or {}
        resultat = {
            "projet": {"type": proj["type"], "label": projet.libelle(proj["type"], v)} if projet.connu(state) else None,
            "nom": state.get("nom"), "proposer_compte": proposer,
        }
        if user:
            from app.comptes import service as comptes
            comptes.apres_tour(user, session_id, S.get("message") or "", state, {**resultat, "message": text,
                               "lang": u.lang, "script": u.script, "rtl": is_rtl(v), "source": plan.source, "intent": plan.intent,
                               "choices": S.get("labels") or [], "zones": plan.zones})
        return {"resultat": {**resultat,
            "message": text, "log_id": log_id, "source": plan.source,
            "action": {"open_zone": plan.open_zone} if plan.open_zone else None,
            "lang": u.lang, "script": u.script, "rtl": is_rtl(v), "variant": v,
            "choices": S.get("labels") or [], "zones": plan.zones, "form": plan.form, "speech_text": S.get("speech"),
            "tts_locale": self.cfg.get_path(f"engines.speech.stt_locales.{u.lang}", "fr-FR"),
            "voice_notice": t("voice_fallback", v) if u.lang in ("tn", "dz", "ly") else None,
            "steps": plan.steps, "intent": plan.intent, "latency_ms": latency,
            "llm_used": u.used_llm, "translated": S.get("translated", True),
        }}

    # ------------------------------------------------------------- décision
    def _route(self, u: Understanding, state: dict, v: str, ctx: dict) -> tuple[str, dict]:
        """Arête conditionnelle du graphe : choisit le nœud à exécuter (sans l'exécuter)."""
        k = u.keys()
        c = u.crit
        bare_number = re.fullmatch(r"\s*[\d\s.,]+\s*", u.text or "")
        if bare_number and state.get("expect") == "surface":
            try:
                c.surface = float(re.sub(r"[^\d]", "", u.text))
            except ValueError:
                pass
        if c.jobs:
            state.setdefault("project", {})["jobs"] = c.jobs
        if c.budget_total:
            state.setdefault("project", {})["budget"] = c.budget_total
        lotish = {"Lot", "superficie", "prix", "disponibilite", "moins_cher", "proche"} & k
        if not u.text.strip() or ("salutation" in k and k <= {"salutation"} and not c.any_surface()):
            return "accueil", {}
        # Marchés publics de l'AFI (passation, exécution, synthèse DG) : hors du périmètre de Dalila (cas d'usage 1,
        # investisseurs) ; ils relèvent de Nejah, l'agent interne de l'Espace AFI (cas d'usage 2). Avant le parcours
        # « terrain », sinon « l'AFI souhaite acquérir 50 ordinateurs » serait pris pour l'achat d'un lot.
        if est_marche_public(" ".join(x for x in (u.text, u.pivot_fr) if x)):
            return "marches_publics", {}
        # « nheb nechri lot 16, 9adech takelfa ? » / « prix du lot 16 » : le prix de CE lot (avant la fiche de démarche)
        num = _numero_lot(" ".join(x for x in (u.text, u.pivot_fr) if x))
        attendu = state.pop("lot_attendu", None)
        if not num and attendu and (u.zones or u.gouvs) and not c.any_surface():
            return "prix_lot", {"numero": attendu, "zones": u.zones, "gouvs": u.gouvs,
                                "texte": " ".join(x for x in (u.text, u.pivot_fr) if x)}
        if num and ("prix" in k or "svc_acquisition" in u.services or _ACHAT.search(u.text or "")) and not ({"pieces", "procedure"} & k):
            return "prix_lot", {"numero": num, "zones": u.zones or ([int(ctx["zone_id"])] if ctx.get("zone_id") else []),
                                "gouvs": u.gouvs, "texte": " ".join(x for x in (u.text, u.pivot_fr) if x)}
        if _TABLE.search(u.text) and (state.get("last_service") or {"pieces", "procedure"} & k or u.services):
            return "tableau", {}
        if c.budget_total and not c.any_surface() and not ({"pieces", "procedure", "declaration_apii"} & k):
            return "budget", {"zones": u.zones}
        if len(u.gouvs) >= 2 and not c.any_surface() and not u.services:
            return "comparer_regions", {}
        # « Combien pour acheter 3000 m² près du port ? » : des critères chiffrés priment sur la démarche
        if c.any_surface() and (lotish or u.commodities or u.gouvs or u.services) and not ({"pieces", "procedure", "declaration_apii"} & k)                 and not u.sectors and all(sv == "svc_acquisition" for sv in u.services):
            return "recherche_lots", {"zones": u.zones}
        if u.services:
            return "demarche", {"svc": u.services[0]}
        if u.needs and not (lotish and c.any_surface()):
            return "besoins", {"needs": u.needs}
        if "contact" in k and not lotish and not u.sectors:
            return "contact", {}
        if u.sectors:
            return "secteur", {"sector": u.sectors[0]}
        if {"subvention", "exoneration"} & k:
            return "avantages", {}
        if {"pieces", "procedure", "declaration_apii"} & k and not c.any_surface():
            return "demarche", {"svc": "svc_acquisition", "want": "pieces" if "pieces" in k else "conditions"}
        if "comparer" in k:
            return "comparer_zones", {}
        zones = u.zones or ([int(ctx["zone_id"])] if ctx.get("zone_id") and not u.gouvs and (lotish or not k) else [])
        if zones and not c.any_surface() and not u.commodities:
            return "fiche_zone", {"zone_id": zones[0]}
        if lotish or u.gouvs or c.any_surface() or u.commodities or zones or c.price_max_m2 or c.budget_total:
            return "recherche_lots", {"zones": zones}
        return "connaissances", {}


    def _route_action(self, act: dict, state: dict) -> tuple[str, dict]:
        """Clic sur un bouton : met à jour la mémoire de la conversation puis choisit le nœud."""
        do = act.get("do")
        if do == "find_lot":
            return "demander_surface", {}
        if do == "service_menu":
            return "besoins", {"needs": ["besoin_document"], "full_menu": True}
        if do == "incentives":
            return "avantages", {}
        if do == "ask_project":
            return "projet", {}
        if do == "surface":
            s = state.setdefault("search", {})
            s.update({"surface": None, "surface_min": act.get("min"), "surface_max": act.get("max")})
            return "recherche", {}
        if do == "search":
            s = state.setdefault("search", {})
            s.update({k: act[k] for k in ("gouvs", "near") if k in act})
            if not any(s.get(x) for x in ("surface", "surface_min", "surface_max")) and state.get("project", {}).get("surface"):
                s["surface"] = state["project"]["surface"]
            return "recherche", {}
        if do == "widen":
            state.setdefault("search", {})["gouvs"] = None
            return "recherche", {}
        if do == "service":
            return "demarche", {"svc": act["svc"], "want": act.get("want", "conditions"), "devreg": act.get("devreg")}
        if do == "not_covered":
            return "non_couvert", {}
        if do == "compare":
            return "comparer_selection", {"zones": act["zones"]}
        if do == "zone_lots":
            state["search"] = {"zones": [act["zone"]]}
            return "recherche", {}
        if do == "projet_type":
            proj = state.setdefault("project", {})
            proj["type"] = act["type"]
            state["expect"] = None
            return "reprise_recherche", {}
        if do == "prefill":
            return "formulaire", {}
        if do == "prix_lot":
            return "prix_lot", {"numero": act["numero"], "zones": [act["zone"]]}
        return "accueil", {}

    def _execute(self, node: str, kw: dict, u: Understanding, state: dict, plan: Plan, v: str, ctx: dict) -> None:
        """Corps d'un nœud d'action du graphe : appelle l'outil métier correspondant."""
        if node == "accueil":
            return self._greet(plan, state.get("nom"))
        if node == "projet_note":
            plan.intent, plan.source = "projet_note", "guide"
            typ = state["project"]["type"]
            plan.say(lambda vv: t("projet_note", vv, p=projet.libelle(typ, vv)))
            if typ == "bureaux":
                # fiche AFI : « le projet doit s'inscrire dans les activités autorisées dans la zone industrielle »
                plan.say(lambda vv: t("projet_bureaux", vv))
            plan.say(lambda vv: t("projet_suite", vv))
            plan.choice(lambda vv: t("choice_find_lot", vv), {"do": "find_lot"})
            plan.choice(lambda vv: t("choice_incentives", vv), {"do": "incentives"})
            plan.choice(lambda vv: t("choice_service", vv), {"do": "service_menu"})
            return None
        if node == "projet_d_abord":
            plan.intent, plan.source = "qualification_projet", "guide"
            if state.get("nom"):
                plan.say(lambda vv: t("hello_name", vv, n=state["nom"]))
            plan.say(lambda vv: t("ask_project_type", vv))
            for typ in projet.TYPES:
                plan.choice(lambda vv, typ=typ: projet.libelle(typ, vv), {"do": "projet_type", "type": typ})
            return None
        if node == "tableau":
            return self._table(u, state, plan, v)
        if node == "budget":
            return self._budget(u, state, plan, v, zones=kw.get("zones") or [])
        if node == "comparer_regions":
            return self._compare_regions(u, state, plan, v)
        if node == "recherche_lots":
            return self._lots(u, state, plan, v, kw.get("zones") or [])
        if node == "demarche":
            return self._service(kw["svc"], u, state, plan, v, want=kw.get("want") or "conditions", devreg=kw.get("devreg"))
        if node == "besoins":
            return self._need(kw["needs"], u, state, plan, v, full_menu=kw.get("full_menu", False))
        if node == "contact":
            plan.intent, plan.source = "contact", "base"
            return self._contact(plan, intro=False)
        if node == "secteur":
            return self._sector(kw["sector"], u, state, plan, v)
        if node == "avantages":
            return self._incentives(u, state, plan, v)
        if node == "comparer_zones":
            return self._compare(u, state, plan, v)
        if node == "fiche_zone":
            return self._zone_info(kw["zone_id"], plan, v, state)
        if node == "connaissances":
            return self._knowledge(u, plan, v)
        if node == "demander_surface":
            return self._ask_surface(plan, state)
        if node == "projet":
            plan.intent, plan.source = "qualification", "guide"
            state["expect"] = "project"
            return plan.say(lambda vv: t("ask_project", vv))
        if node == "recherche":
            return self._run_search(state, plan, v)
        if node == "non_couvert":
            return self._not_covered(u, plan, v)
        if node == "marches_publics":
            plan.intent, plan.source = "hors_perimetre_marches", "secours"
            plan.steps.append("marchés publics de l'AFI : hors du périmètre de Dalila → orientation vers Nejah (agent interne) et le contact AFI")
            plan.say(lambda vv: t("procurement_scope", vv))
            return self._contact(plan, intro=False)
        if node == "comparer_selection":
            return self._compare_ids(kw["zones"], plan, v, state)
        if node == "formulaire":
            return self._prefill(state, plan, v)
        if node == "prix_lot":
            return self._prix_lot(kw["numero"], kw.get("zones") or [], kw.get("gouvs") or [], state, plan, v, kw.get("texte", ""))
        raise ValueError(f"nœud inconnu : {node}")

    # ------------------------------------------------------------- actions (boutons)
    # ------------------------------------------------------------- flux
    def _greet(self, plan: Plan, nom: str | None = None) -> None:
        plan.intent, plan.source = "accueil", "guide"
        if nom:
            plan.say(lambda v: t("hello_name", v, n=nom))
        plan.say(lambda v: t("greet", v))
        plan.choice(lambda v: t("choice_find_lot", v), {"do": "find_lot"})
        plan.choice(lambda v: t("choice_service", v), {"do": "service_menu"})
        plan.choice(lambda v: t("choice_incentives", v), {"do": "incentives"})
        plan.choice(lambda v: t("choice_project", v), {"do": "ask_project"})

    def _ask_surface(self, plan: Plan, state: dict) -> None:
        plan.intent, plan.source = "recherche_terrain", "guide"
        state["expect"] = "surface"
        plan.say(lambda v: t("ask_surface", v))
        plan.choice(lambda v: t("surf_small", v), {"do": "surface", "min": None, "max": 2000})
        plan.choice(lambda v: t("surf_mid", v), {"do": "surface", "min": 2000, "max": 5000})
        plan.choice(lambda v: t("surf_big", v), {"do": "surface", "min": 5000, "max": None})

    def _lots(self, u: Understanding, state: dict, plan: Plan, v: str, zones: list[int]) -> None:
        c, k = u.crit, u.keys()
        near = [x for x in u.commodities if x in ("port", "aeroport", "gare", "autoroute", "route_nationale")]
        s = state.setdefault("search", {})
        # On complète la recherche précédente plutôt que de la remplacer (dialogue guidé)
        new = {"gouvs": u.gouvs or None, "zones": zones or None, "near": near or None, "cheapest": "moins_cher" in k,
               "surface": c.surface, "surface_min": c.surface_min, "surface_max": c.surface_max,
               "price_max_m2": c.price_max_m2, "budget_total": c.budget_total, "max_km": c.max_km}
        refine = state.get("expect") == "surface" or (not u.gouvs and not zones and not near and s)
        # « Non, plutôt à Monastir » / « Et à Sfax ? » : on change le lieu, on garde les autres critères
        correction = bool(s) and not refine and _is_correction(u.text) and not c.any_surface()
        if correction:
            for key in ("gouvs", "zones", "near"):
                s[key] = new[key]
            plan.steps.append("correction du visiteur : nouveau lieu, superficie et prix conservés")
            if any(s.get(x) for x in ("surface", "surface_min", "surface_max", "price_max_m2", "budget_total")):
                plan.say(lambda vv: t("correction_kept", vv))
        for key, val in new.items():
            if correction:
                break
            if val or not refine:
                s[key] = val
        if c.any_surface():
            state.setdefault("project", {})["surface"] = c.surface or c.surface_max or c.surface_min
        has_surface = any(s.get(x) for x in ("surface", "surface_min", "surface_max"))
        only_price = "prix" in k and not has_surface and not near and not s.get("cheapest")
        if only_price or (not has_surface and not near and not s.get("cheapest") and (s.get("gouvs") or s.get("zones"))):
            return self._zone_list(s.get("gouvs"), plan, v, state, ask_surface=not only_price)
        if not has_surface and not near and not s.get("cheapest") and not s.get("price_max_m2") and not s.get("budget_total"):
            return self._ask_surface(plan, state)
        state["expect"] = None
        return self._run_search(state, plan, v)

    def _run_search(self, state: dict, plan: Plan, v: str) -> None:
        s = state.get("search", {})
        plan.intent, plan.source = "recherche_terrain", "lots"
        res = tools.search_lots(gouvs=s.get("gouvs"), zone_ids=s.get("zones"), surface=s.get("surface"),
                                surface_min=s.get("surface_min"), surface_max=s.get("surface_max"), near=s.get("near"),
                                max_km=s.get("max_km"), cheapest=bool(s.get("cheapest")), price_max_m2=s.get("price_max_m2"),
                                budget_total=s.get("budget_total"))
        plan.steps.append(f"outil rechercher_lots({_fmt_params(res.params)}) → {len(res.lots)} lots sur {res.zones_considered} zones")
        if s.get("cheapest"):
            plan.steps.append("outil comparer_prix → tri par prix au m² puis prix du lot")
        if not res.lots:
            plan.understood = True
            plan.say(lambda vv: t("no_lots", vv))
            if s.get("gouvs"):
                plan.choice(lambda vv: t("widen", vv), {"do": "widen"})
            self._contact(plan)
            return
        if "distance" in res.relaxed:
            plan.say(lambda vv: t("relaxed_distance", vv, km=fmt(s.get("max_km") or tools.DEFAULT_NEAR_KM)))
        if "surface" in res.relaxed:
            plan.say(lambda vv: t("relaxed_surface", vv))

        def crit(vv: str) -> str:
            parts = ""
            if s.get("surface"):
                parts += t("crit_surface", vv, s=fmt(s["surface"]))
            elif s.get("surface_min") and s.get("surface_max"):
                parts += t("crit_surface_min", vv, s=fmt(s["surface_min"])) + t("crit_surface_max", vv, s=fmt(s["surface_max"]))
            elif s.get("surface_max"):
                parts += t("crit_surface_max", vv, s=fmt(s["surface_max"]))
            elif s.get("surface_min"):
                parts += t("crit_surface_min", vv, s=fmt(s["surface_min"]))
            for n in s.get("near") or []:
                parts += t("crit_near", vv, c=cname(n, vv))
            if s.get("gouvs"):
                parts += t("crit_gouv", vv, g=", ".join(gname(g, vv) for g in s["gouvs"]))
            if s.get("cheapest"):
                parts += t("crit_cheap", vv)
            return parts

        lots = res.lots
        plan.say(lambda vv: t("lots_intro", vv, n=len(lots), crit=crit(vv)))
        for h in lots:
            def line(vv, h=h):
                extra = ""
                if h.distance is not None and s.get("near"):
                    extra = " — " + t("dist", vv, c=cname(s["near"][0], vv), km=fmt(h.distance))
                if h.zone.dev_regional:
                    extra += " — " + t("devreg", vv)
                return t("lot_line", vv, lot=lottag(h.lot, vv), surface=fmt(h.lot.surface), zone=ztag(h.zone, vv),
                         gouv=gname(h.zone.gouv_id, vv), price=price(h.zone, vv), extra=extra)
            plan.say(line)
        if any(h.zone.dev_regional for h in lots):
            plan.say(lambda vv: t("devreg_note", vv))
        # « Mes conseils » et les hypothèses : seulement si le client demande un conseil (sinon : les lots demandés, sans plus)
        if state.get("conseil"):
            tips = advisor.after_search(lots, s, lambda z: ztag(z, v), lambda l: lottag(l, v))
            plan.steps.append(f"conseiller : {len(tips)} option(s) calculée(s) (total, proximité, régional, extension)")
            plan.say_fr("\n".join((["[[SEC:conseils]]Mes conseils"] + tips if tips else [])
                                   + ["[[SEC:hypotheses]]" + advisor.hypotheses(s, s.get("sector")) + " [[SEC:/]]"]))
        zids = list(dict.fromkeys(h.zone.id for h in lots))
        plan.zones = zids
        plan.open_zone = zids[0]
        state["last_zones"], state["last_lots"] = zids, [h.lot.id for h in lots]
        if len(zids) >= 2:
            plan.choice(lambda vv: t("more_lots", vv), {"do": "compare", "zones": zids})
        plan.choice(lambda vv: t("prefill_offer", vv), {"do": "prefill"})
        plan.choice(lambda vv: t("show_pieces", vv), {"do": "service", "svc": "svc_acquisition", "want": "pieces",
                                                      "devreg": lots[0].zone.dev_regional})

    def _budget(self, u: Understanding, state: dict, plan: Plan, v: str, zones: list[int] | None = None) -> None:
        """« J'ai 200 000 DT, que puis-je acheter ? » : options calculées par zone + conseil."""
        plan.intent, plan.source = "budget", "lots"
        near = [x for x in u.commodities if x in ("port", "aeroport", "gare", "autoroute")]
        hits, lines = advisor.budget_plan(u.crit.budget_total, u.gouvs or None, near or None,
                                          lambda z: ztag(z, v), lambda l: lottag(l, v))
        plan.steps.append(f"conseiller budget({fmt(u.crit.budget_total)} DT, gouvernorats={u.gouvs}) → {len(hits)} options")
        plan.say_fr("\n".join(lines))
        state.setdefault("search", {})["budget_total"] = u.crit.budget_total
        if hits:
            plan.zones = list(dict.fromkeys(h.zone.id for h in hits))
            plan.open_zone = plan.zones[0]
            state["last_zones"], state["last_lots"] = plan.zones, [h.lot.id for h in hits]
            plan.choice(lambda vv: t("prefill_offer", vv), {"do": "prefill"})
        plan.choice(lambda vv: t("choice_incentives", vv), {"do": "incentives"})

    def _compare_regions(self, u: Understanding, state: dict, plan: Plan, v: str) -> None:
        """« Sousse wala Sfax ? » : comparaison argumentée des gouvernorats + recommandation."""
        plan.intent, plan.source = "comparaison", "zone"
        needs = list(u.commodities)
        if u.sectors:
            adv = tools.sector_advice(u.sectors[0])
            needs = needs + [c for c in adv["commodites"] if c not in needs]
            state.setdefault("project", {})["sector"] = u.sectors[0]
        zids, lines = advisor.compare_regions(u.gouvs, needs, lambda z: ztag(z, v))
        plan.steps.append(f"conseiller comparer_regions({u.gouvs}, besoins={needs}) → {zids}")
        plan.say_fr("\n".join(lines))
        plan.zones = zids
        plan.open_zone = zids[0] if zids else None
        state["last_zones"] = zids
        state["search"] = {"gouvs": u.gouvs, "near": [n for n in needs if n in ("port", "autoroute", "aeroport")][:1] or None}
        plan.choice(lambda vv: t("surf_small", vv), {"do": "surface", "min": None, "max": 2000})
        plan.choice(lambda vv: t("surf_mid", vv), {"do": "surface", "min": 2000, "max": 5000})
        plan.choice(lambda vv: t("surf_big", vv), {"do": "surface", "min": 5000, "max": None})

    def _zone_list(self, gouvs, plan: Plan, v: str, state: dict, ask_surface: bool = True) -> None:
        plan.intent, plan.source = "zones", "zone"
        zs = tools.list_zones(gouvs=gouvs, sort="price")
        plan.steps.append(f"outil lister_zones(gouvernorats={gouvs}) → {len(zs)} zones avec lots disponibles")
        if not zs:
            plan.say(lambda vv: t("no_lots", vv))
            self._contact(plan)
            return
        plan.say(lambda vv: t("zones_intro", vv, crit=t("crit_gouv", vv, g=", ".join(gname(g, vv) for g in gouvs)) if gouvs else ""))
        for z in zs:
            plan.say(lambda vv, z=z: t("zone_line", vv, zone=ztag(z, vv), gouv=gname(z.gouv_id, vv), price=price(z, vv), n=z.lots_dispo,
                                       extra=(" — " + t("devreg", vv)) if z.dev_regional else ""))
        plan.zones = [z.id for z in zs]
        plan.open_zone = zs[0].id
        state["last_zones"] = plan.zones
        if ask_surface:
            state["expect"] = "surface"
            plan.say(lambda vv: t("ask_surface", vv))
            plan.choice(lambda vv: t("surf_small", vv), {"do": "surface", "min": None, "max": 2000})
            plan.choice(lambda vv: t("surf_mid", vv), {"do": "surface", "min": 2000, "max": 5000})
            plan.choice(lambda vv: t("surf_big", vv), {"do": "surface", "min": 5000, "max": None})
        elif len(zs) >= 2:
            plan.choice(lambda vv: t("more_lots", vv), {"do": "compare", "zones": plan.zones[:4]})

    def _zone_info(self, zid: int, plan: Plan, v: str, state: dict) -> None:
        z = db.zone(zid)
        plan.intent, plan.source = "fiche_zone", "zone"
        if not z:
            return self._knowledge_fallback(plan)
        plan.steps.append(f"outil fiche_zone({zid})")
        plan.say(lambda vv: t("zone_head", vv, zone=ztag(z, vv), gouv=gname(z.gouv_id, vv)))
        plan.say(lambda vv: "- " + t("z_price", vv, v=price(z, vv)))
        plan.say(lambda vv: "- " + t("z_lots", vv, v=z.lots_dispo, s=fmt(z.surface_dispo)))
        plan.say(lambda vv: "- " + t("z_area", vv, v=fmt(z.sup_total)))
        if z.distances:
            plan.say(lambda vv: "- " + t("z_access", vv, v="; ".join(
                t("dist", vv, c=f"{cname(cn, vv)} {nm}".strip(), km=fmt(km)) for cn, (nm, km) in sorted(z.distances.items(), key=lambda x: x[1][1]))))
        if z.reseaux:
            nets = {k2: val for k2, val in z.reseaux.items() if k2 in ("electricite", "eau", "gaz", "telephone")}
            plan.say(lambda vv: "- " + t("z_networks", vv, v="; ".join(f"{cname(k2, vv)} {val}" for k2, val in nets.items())))
        if z.dev_regional:
            plan.say(lambda vv: "- " + t("devreg", vv) + " : " + t("devreg_note", vv))
        for d in z.documents[:2]:
            plan.say(lambda vv, d=d: "- " + t("z_docs", vv, v=f"[[PDF:/{d['fichier']}:{d['type'].replace('_', ' ')}]]"))
        plan.zones, plan.open_zone = [z.id], z.id
        state["last_zones"] = [z.id]
        if z.lots_dispo:
            plan.choice(lambda vv: t("lots_in_zone", vv), {"do": "zone_lots", "zone": z.id})
        plan.choice(lambda vv: t("show_pieces", vv), {"do": "service", "svc": "svc_acquisition", "want": "pieces", "devreg": z.dev_regional})

    def _compare(self, u: Understanding, state: dict, plan: Plan, v: str) -> None:
        ids = list(u.zones)
        for g in u.gouvs:
            ids += [z.id for z in tools.list_zones(gouvs=[g], limit=2)]
        if len(ids) < 2:
            ids = state.get("last_zones", [])
        if len(ids) < 2:
            return self._lots(u, state, plan, v, [])
        return self._compare_ids(ids, plan, v, state)

    def _compare_ids(self, ids: list[int], plan: Plan, v: str, state: dict) -> None:
        zs = tools.compare_zones(ids)[:5]
        plan.intent, plan.source = "comparaison", "zone"
        plan.steps.append(f"outil comparer_zones({[z.id for z in zs]}) → tri par prix")
        plan.say(lambda vv: t("compare_head", vv))
        for z in zs:
            def line(vv, z=z):
                acc = ", ".join(t("dist", vv, c=cname(cn, vv), km=fmt(z.distances[cn][1]))
                                for cn in ("port", "aeroport", "autoroute") if cn in z.distances)
                extra = (" — " + acc if acc else "") + ((" — " + t("devreg", vv)) if z.dev_regional else "")
                return t("zone_line", vv, zone=ztag(z, vv), gouv=gname(z.gouv_id, vv), price=price(z, vv), n=z.lots_dispo, extra=extra)
            plan.say(line)
        priced = [z for z in zs if z.prix_m2 is not None]
        if priced:
            b = priced[0]
            plan.say(lambda vv: t("best_price", vv, zone=ztag(b, vv), p=price(b, vv)))
        plan.zones = [z.id for z in zs]
        plan.open_zone = zs[0].id if zs else None
        plan.choice(lambda vv: t("prefill_offer", vv), {"do": "prefill"})

    def _sector(self, sector: str, u: Understanding, state: dict, plan: Plan, v: str) -> None:
        """BF20 + cas « décrire son projet » : raisonnement sur le graphe, puis zones adaptées."""
        plan.intent, plan.source = "conseil_projet", "ontologie"
        proj = state.setdefault("project", {})
        proj["sector"] = sector
        proj["type"] = projet.SECTEUR_TYPE.get(sector, proj.get("type") or "usine")
        if u.crit.any_surface():
            proj["surface"] = u.crit.surface or u.crit.surface_max or u.crit.surface_min
        adv = tools.sector_advice(sector)
        plan.steps.append(f"SPARQL conseil_secteur({sector}) → organismes {[o['key'] for o in adv['organismes']]}, commodités {adv['commodites']}")
        # la commodité demandée par le client (« près d'un port ») passe avant celle que conseille le secteur
        acces = ("port", "aeroport", "gare", "autoroute")
        main = next((c for c in u.commodities if c in acces), None) or next((c for c in adv["commodites"] if c in acces), None)
        if main and main in adv["commodites"]:
            adv["commodites"] = [main] + [c for c in adv["commodites"] if c != main]
        # réponse concise : des lots demandés (superficie + lieu) → les lots seulement ; l'organisme à contacter si le
        # client le demande ; les critères à privilégier (et leurs raisons) si le client demande un conseil
        conseil, va_chercher = state.get("conseil"), bool(proj.get("surface") and (u.gouvs or main))
        if not va_chercher or conseil or state.get("organisme"):
            plan.say(lambda vv: t("sector_head", vv, s=cname(sector, vv)))
        if state.get("organisme"):
            for o in adv["organismes"]:
                plan.say(lambda vv, o=o: "- " + t("sector_org", vv, o=o["key"], r=o["url"]))
                why = adv["explications"].get(o["key"]) or o["role"]
                plan.say_fr("  " + why)
            if not conseil and not proj.get("surface"):
                return                          # « Quels organismes contacter ? » : les organismes, rien de plus
        if conseil:
            for com in adv["commodites"][:2]:
                plan.say(lambda vv, com=com: "- " + t("sector_com", vv, c=cname(com, vv)))
                if adv["explications"].get(com):
                    plan.say_fr("  " + adv["explications"][com])
        if main and not va_chercher:
            near = tools.nearest_zones_with_lots(main, u.gouvs or None, limit=4)
            plan.steps.append(f"SPARQL zones_proches({main}) → {[z.id for z, _ in near]}")
            if near:
                plan.say(lambda vv: t("sector_zones", vv, c=cname(main, vv)))
                for z, km in near:
                    plan.say(lambda vv, z=z, km=km: t("zone_line", vv, zone=ztag(z, vv), gouv=gname(z.gouv_id, vv), price=price(z, vv),
                                                      n=z.lots_dispo, extra=" — " + t("dist", vv, c=cname(main, vv), km=fmt(km))))
                plan.zones = [z.id for z, _ in near]
                plan.open_zone = plan.zones[0]
                state["last_zones"] = plan.zones
                if any(z.dev_regional for z, _ in near):
                    plan.say(lambda vv: t("devreg_note", vv))
        state["search"] = {"near": [main] if main else None, "gouvs": u.gouvs or None,
                           "surface": proj.get("surface"), "sector": sector}
        if proj.get("surface") and (u.gouvs or main):
            return self._run_search(state, plan, v)
        paths = advisor.sector_paths(adv["commodites"], u.gouvs or None, lambda z: ztag(z, v)) if conseil else []
        if paths:
            plan.steps.append("conseiller : scénarios logistique / coût")
            plan.say_fr("\n".join(paths))
        if not u.gouvs and plan.zones:
            plan.say(lambda vv: t("ask_region", vv))
            for gid in list(dict.fromkeys(db.zone(z).gouv_id for z in plan.zones))[:4]:
                plan.choice(lambda vv, gid=gid: gname(gid, vv), {"do": "search", "gouvs": [gid], "near": [main] if main else None})
        elif not proj.get("surface"):
            self._ask_surface(plan, state)
            plan.intent, plan.source = "conseil_projet", "ontologie"

    def _incentives(self, u: Understanding, state: dict, plan: Plan, v: str) -> None:
        plan.intent, plan.source = "incitations", "zone"
        # « Gabès fiha subvention ou non ? » : réponse directe pour le lieu demandé (oui / non / en partie),
        # tirée des données de l'AFI (zone de développement régional ou non) ; pas de texte général ni d'extrait hors sujet
        lieux = u.gouvs or ([db.zone(u.zones[0]).gouv_id] if u.zones and db.zone(u.zones[0]) else [])
        if lieux:
            return self._incentives_lieu(lieux, u, state, plan, v)
        plan.source = "connaissances"
        q = " ".join(filter(None, [u.anon, u.pivot_fr, "subvention prime avantages incitations investissement développement régional"]))
        hits = tools.kb_search(q, k=2, kinds=("kb", "learned"))
        plan.steps.append(f"recherche_semantique(incitations) → {[h.doc.id for h in hits]}")
        plan.say(lambda vv: t("incent_head", vv))
        plan.say(lambda vv: "- " + t("devreg_note", vv))
        dz = tools.list_zones(dev_regional=True, sort="price", limit=50)
        names = dz[:4]
        if dz:                                    # jamais « 0 zones …, dont : » suivi de rien
            plan.say(lambda vv: "- " + t("devreg_count", vv, n=len(dz), z=", ".join(f"{ztag(z, vv)} ({price(z, vv)})" for z in names)))
        # l'extrait de la base n'est montré que s'il parle bien des avantages au terrain ou à l'investissement
        # (pas des pièces à fournir, ni des fonds propres exigés, ni d'un service qui porte « Avantages » dans son nom)
        extrait = _excerpt(hits[0].doc.text, 600) if hits and hits[0].score > 0.15 else ""
        debut = extrait[:400]
        pertinent = bool(re.search(r"\bprimes?\b|incitation|subvention|exon[ée]r|déduit|aide de l'[ée]tat|"
                                   r"منح|امتياز|حوافز|تشجيع", debut, re.I))
        hors_sujet = re.search(r"documents? requis|pièces|fonds propres|capitaux propres|schéma de financement", debut, re.I)
        if extrait and (not pertinent or hors_sujet):
            plan.steps.append("extrait de la base écarté : il ne parle pas des avantages demandés")
            extrait = ""
        if extrait:
            plan.say_fr(extrait)
            src = hits[0].doc.url or tools.SERVICES_URL
            plan.say(lambda vv: t("source", vv, v=src))
        plan.zones = [z.id for z in names]
        plan.choice(lambda vv: t("choice_find_lot", vv), {"do": "find_lot"})

    def _prix_lot(self, num: str, zones: list[int], gouvs: list[int], state: dict, plan: Plan, v: str, texte: str = "") -> None:
        """Prix d'un lot précis : surface × prix au m² de sa zone. Un même numéro existe dans plusieurs zones :
        la zone citée (ou ouverte sur la carte, ou celle de la conversation) tranche ; sinon on montre chaque possibilité."""
        plan.intent, plan.source = "prix_lot", "lots"
        tous = [l for l in db.lots_disponibles() if l.num.strip().lstrip("0") == num.lstrip("0")]
        if not zones and texte:                 # « القطعة 16 في الحاجب العيون » : nom de zone cité (français ou arabe, avec « ال »)
            from app.lang.text import norm, norm_arabic
            t_ar = " " + norm_arabic(texte) + " "
            t_fr = " " + norm(texte) + " "
            for l in tous:
                z = db.zone(l.zone_id)
                fr = norm(z.nom or "")
                ar = norm_arabic(z.nom_ar or "")
                if (len(fr) >= 4 and f" {fr} " in t_fr) or (len(ar) >= 3 and (f" {ar} " in t_ar or f" ال{ar} " in t_ar
                                                                              or f" {ar.removeprefix('ال')} " in t_ar)):
                    zones = zones + [z.id]
            if zones:
                plan.steps.append(f"zone citée dans le message → {zones}")
        choix = [l for l in tous if (not zones or l.zone_id in zones) and (not gouvs or db.zone(l.zone_id).gouv_id in gouvs)]
        if not choix and not zones and not gouvs and state.get("last_zones"):
            choix = [l for l in tous if l.zone_id in state["last_zones"]] or tous
        elif not zones and not gouvs:
            proches = [l for l in tous if l.zone_id in (state.get("last_zones") or [])]
            choix = proches or tous
        plan.steps.append(f"outil lots_disponibles(numéro={num}) → {len(tous)} lot(s), {len(choix)} retenu(s)")
        if not choix:
            ou = lambda vv: t("lot_cost_in", vv, z=", ".join(ztag(db.zone(z), vv) for z in zones) if zones  # noqa: E731
                              else ", ".join(gname(g, vv) for g in gouvs)) if (zones or gouvs) else ""
            plan.say(lambda vv: t("lot_cost_none", vv, n=num, ou=ou(vv)))
            if tous:
                choix = tous                    # le numéro existe ailleurs : on le montre
            else:
                plan.choice(lambda vv: t("choice_find_lot", vv), {"do": "find_lot"})
                return

        def total(l, vv):
            z = db.zone(l.zone_id)
            return t("lot_cost_total", vv, t=fmt(l.surface * z.prix_m2)) if z.prix_m2 is not None else t("price_request", vv)

        if len(choix) == 1:
            l = choix[0]
            z = db.zone(l.zone_id)
            cle = "lot_cost_one" if z.prix_m2 is not None else "lot_cost_request"
            plan.say(lambda vv: t(cle, vv, lot=lottag(l, vv), zone=ztag(z, vv), gouv=gname(z.gouv_id, vv),
                                  surface=fmt(l.surface), pm=price(z, vv), total=total(l, vv)))
            if z.dev_regional:
                plan.say(lambda vv: t("devreg_note", vv))
            state["selected_lot"] = l.id
            plan.choice(lambda vv: t("prefill_offer", vv), {"do": "prefill"})
        else:
            plan.say(lambda vv: t("lot_cost_many", vv, n=num, k=len(choix)))
            for l in sorted(choix, key=lambda x: (db.zone(x.zone_id).prix_m2 is None, x.surface * (db.zone(x.zone_id).prix_m2 or 0))):
                z = db.zone(l.zone_id)
                plan.say(lambda vv, l=l, z=z: t("lot_cost_line", vv, lot=lottag(l, vv), zone=ztag(z, vv), gouv=gname(z.gouv_id, vv),
                                                surface=fmt(l.surface), pm=price(z, vv), total=total(l, vv)))
            plan.say(lambda vv: t("lot_cost_which", vv))
            state["lot_attendu"] = num          # la réponse « f sejnane » donnera le prix de CE lot
            for l in choix[:4]:
                z = db.zone(l.zone_id)
                plan.choice(lambda vv, z=z: zname(z, vv), {"do": "prix_lot", "numero": num, "zone": z.id})
        plan.zones = list(dict.fromkeys(l.zone_id for l in choix))
        plan.open_zone = plan.zones[0]
        state["last_zones"], state["last_lots"] = plan.zones, [l.id for l in choix]

    def _incentives_lieu(self, gouvs: list[int], u: Understanding, state: dict, plan: Plan, v: str) -> None:
        zs = tools.list_zones(gouvs=gouvs, sort="price", limit=50)
        oui = [z for z in zs if z.dev_regional]
        non = [z for z in zs if not z.dev_regional]
        plan.steps.append(f"outil lister_zones(gouvernorats={gouvs}) → {len(oui)} zone(s) de développement régional sur {len(zs)}")
        g = lambda vv: ", ".join(gname(x, vv) for x in gouvs)                     # noqa: E731
        noms = lambda lst, vv: ", ".join(ztag(z, vv) for z in lst[:4])          # noqa: E731
        est = lambda lst, vv: (("sont" if len(lst) > 1 else "est") if vv == "fr" else ("are" if len(lst) > 1 else "is"))  # noqa: E731
        if not zs:
            plan.say(lambda vv: t("incent_none", vv, g=g(vv)))
            plan.choice(lambda vv: t("choice_incentives", vv), {"do": "incentives"})
            return
        if oui and not non:
            plan.say(lambda vv: t("incent_yes", vv, g=g(vv), z=noms(oui, vv), est=est(oui, vv)))
        elif oui:
            plan.say(lambda vv: t("incent_mixed", vv, g=g(vv), z=noms(oui, vv), zn=noms(non, vv), est=est(oui, vv)))
        else:
            neg = lambda vv: ("ne sont" if len(non) > 1 else "n'est") if vv == "fr" else est(non, vv)   # noqa: E731
            plan.say(lambda vv: t("incent_no", vv, g=g(vv), z=noms(non, vv), est=neg(vv), p=price(non[0], vv)))
        plan.say(lambda vv: t("incent_other", vv))
        plan.zones = [z.id for z in zs]
        plan.open_zone = (oui or zs)[0].id
        state["last_zones"] = plan.zones
        plan.choice(lambda vv: t("choice_find_lot", vv), {"do": "find_lot"})

    def _need(self, needs: list[str], u: Understanding, state: dict, plan: Plan, v: str, full_menu: bool = False) -> None:
        """BF22 : guider vers le bon service, par une question à choix, sans que le visiteur en connaisse le nom."""
        plan.intent, plan.source = "orientation_service", "guide"
        cands: list[str] = []
        for n in needs:
            cands += [s for s in kg().services_for_need(n) if s not in cands]
        # Plusieurs besoins (« banque » + « papier ») : on garde les services communs
        if len(needs) > 1 and not full_menu:
            common = [s for s in cands if all(s in kg().services_for_need(n) for n in needs)]
            cands = common or cands
        plan.steps.append(f"graphe besoin→services : {needs} → {cands}")
        if len(cands) == 1 and not full_menu:
            return self._service(cands[0], u, state, plan, v)
        opts = {"svc_hypotheque": "opt_hypotheque", "svc_mainlevee": "opt_mainlevee", "svc_situation_fonciere": "opt_situation",
                "svc_copie_conforme": "opt_copie", "svc_acte_precision": "opt_titre"}
        plan.say(lambda vv: t("svc_ask", vv))
        order = cands if not full_menu else list(opts)
        for s in order:
            if s in opts:
                plan.choice(lambda vv, s=s: t(opts[s], vv), {"do": "service", "svc": s})
        if full_menu:
            for s in ("svc_acquisition", "svc_enchere", "svc_autorisation_vente"):
                plan.choice(lambda vv, s=s: service_name(s, vv), {"do": "service", "svc": s})
        plan.choice(lambda vv: t("opt_other", vv), {"do": "not_covered"})

    def _service(self, svc: str, u: Understanding, state: dict, plan: Plan, v: str, want: str = "conditions",
                 devreg: bool | None = None) -> None:
        plan.intent, plan.source = "service", "base"
        if "pieces" in u.keys():
            want = "pieces"
        ctx_zone = None
        if svc == "svc_acquisition" and devreg is None:
            zs = [db.zone(z) for z in (u.zones or state.get("last_zones", [])[:1])]
            zs = [z for z in zs if z]
            if zs:
                devreg = zs[0].dev_regional
                ctx_zone = zs[0]
            elif u.gouvs:
                from app.data.reference import GOUVERNORATS
                devreg = GOUVERNORATS[u.gouvs[0]]["region"] == "interieur"
            else:
                plan.say(lambda vv: t("svc_found", vv, s=service_name(svc, vv)))
                plan.say(lambda vv: t("ask_acq_region", vv))
                plan.choice(lambda vv: t("opt_devreg", vv), {"do": "service", "svc": svc, "want": want, "devreg": True})
                plan.choice(lambda vv: t("opt_littoral", vv), {"do": "service", "svc": svc, "want": want, "devreg": False})
                state["last_service"] = {"svc": svc, "want": want, "devreg": None}
                return
        state["last_service"] = {"svc": svc, "want": want, "devreg": devreg}
        card = tools.service_card(svc, devreg=devreg, want=want)
        plan.steps.append(f"outil fiche_service({svc}, {want}) → fiches {card['kb_ids']}")
        plan.say(lambda vv: t("svc_found", vv, s=service_name(svc, vv)))
        if ctx_zone:
            # « cette même zone » : on rappelle la zone de la conversation et pourquoi la procédure s'applique
            z = ctx_zone
            plan.zones, plan.open_zone = [z.id], z.id
            plan.steps.append(f"référence au contexte → zone {z.id} ({'développement régional' if z.dev_regional else 'littoral'})")
            plan.say(lambda vv: "- " + t("ctx_zone", vv, z=ztag(z, vv)) + " " + t("ctx_devreg" if z.dev_regional else "ctx_littoral", vv))
        if card["fees"]:
            plan.say(lambda vv: "- " + t("card_fees", vv, v=card["fees"]))
        plan.say(lambda vv: "- " + t("card_place", vv, v=t("place_afi", vv)))
        plan.say(lambda vv: t("card_details", vv))
        plan.say_fr(_fiche_concise(card["details"], comment=bool(_COMMENT.search(" ".join(x for x in (u.text, u.pivot_fr) if x)))))
        plan.say(lambda vv: t("source", vv, v=card["source"]))
        if svc == "svc_acquisition":
            plan.choice(lambda vv: t("prefill_offer", vv), {"do": "prefill"})
            if want != "pieces":
                plan.choice(lambda vv: t("show_pieces", vv), {"do": "service", "svc": svc, "want": "pieces", "devreg": devreg})

    def _table(self, u: Understanding, state: dict, plan: Plan, v: str) -> None:
        """« Résume-moi les étapes sous forme de tableau » : la dernière démarche, en tableau d'étapes.

        Si la zone n'est pas encore connue, on présente les deux cas (intérieur / littoral) au lieu de reposer la question.
        """
        plan.intent, plan.source = "synthese_tableau", "base"
        last = dict(state.get("last_service") or {})
        svc = (u.services or [last.get("svc") or "svc_acquisition"])[0]
        want = "pieces" if "pieces" in u.keys() else last.get("want", "conditions")
        devreg = last.get("devreg")
        if devreg is None and svc == "svc_acquisition":
            zs = [z for z in (db.zone(x) for x in (u.zones or state.get("last_zones", [])[:1])) if z]
            devreg = zs[0].dev_regional if zs else None
        cases = [devreg] if devreg is not None or svc != "svc_acquisition" else [True, False]
        plan.steps.append(f"synthèse en tableau de la démarche {svc} ({want}), cas : {cases}")
        plan.say(lambda vv: t("table_intro", vv, s=service_name(svc, vv)))
        for case in cases:
            card = tools.service_card(svc, devreg=case, want=want)
            rows = _steps_of(card["details"])
            if not rows:
                continue
            head = t("opt_devreg" if case else "opt_littoral", "fr") if svc == "svc_acquisition" and case is not None else t("table_steps", "fr")
            plan.say_fr("[[SEC:tableau]]" + head + "\n" + "\n".join(f"- {a} : {b}" if b else f"- {a}" for a, b in rows) + " [[SEC:/]]")
        state["last_service"] = {"svc": svc, "want": want, "devreg": devreg}
        if svc == "svc_acquisition":
            plan.choice(lambda vv: t("prefill_offer", vv), {"do": "prefill"})

    def _prefill(self, state: dict, plan: Plan, v: str) -> None:
        plan.intent, plan.source = "demande_acquisition", "formulaire"
        form = tools.prefill_form(state)
        plan.steps.append("outil preremplir_demande → brouillon (aucun dépôt sans confirmation)")
        plan.form = form
        plan.say(lambda vv: t("form_ready", vv))
        if form.get("zone"):
            z = db.zone(form["zone"]["id"])
            plan.zones, plan.open_zone = [z.id], z.id
            lot = form.get("lot")
            plan.say(lambda vv: "- " + ztag(z, vv) + (f" — {lottag(db.lot(lot['id']), vv)} — {fmt(lot['superficie_m2'])} m²" if lot else ""))

    def _knowledge(self, u: Understanding, plan: Plan, v: str) -> None:
        """Questions générales : base de connaissances puis extraits de sources (BF14), sinon AFI (BF6)."""
        fr_labels = " ".join(kg().label(m.key, "fr") for m in u.link.mentions)
        q = " ".join(filter(None, [u.anon, u.pivot_fr, fr_labels]))
        hits = tools.kb_search(q, k=3)
        plan.steps.append(f"recherche_semantique → {[(h.doc.id, round(h.score, 2)) for h in hits]}")
        best = hits[0] if hits else None
        threshold = 0.28 if u.link.mentions else 0.34
        if best and best.score >= threshold:
            plan.intent = "connaissance"
            plan.source = "connaissances" if best.doc.kind in ("kb", "learned") else "sources"
            plan.say(lambda vv: t("kb_intro" if best.doc.kind != "source" else "src_intro", vv))
            plan.say_fr(_excerpt(best.doc.text, 900))
            if best.doc.url:
                plan.say(lambda vv: t("source", vv, v=best.doc.url))
            return
        if re.search(r"attestation|autorisation|permis|licen[cs]e|certificat|شهادة|ترخيص|رخصة|genehmigung|bescheinigung|izin|belge|ruk?h?sa", u.text, re.I):
            return self._not_covered(u, plan, v)
        # Réponse argumentée seulement pour une question du domaine (terrain, projet, démarche…) :
        # « la météo à Paris » reste hors sujet et part vers le contact AFI (BF6)
        ans = advisor.open_answer(u.anon, u.pivot_fr, [h.doc.text for h in hits]) if u.link.mentions else None
        if ans:
            plan.intent, plan.source, plan.understood = "conseil_ouvert", "conseil", True
            plan.steps.append("conseiller : réponse argumentée appuyée sur les fiches AFI (aucun chiffre non sourcé)")
            plan.say_fr("[[SEC:ia]]" + ans.strip() + " [[SEC:/]]")
            self._contact(plan)
            return
        self._knowledge_fallback(plan, off_topic=not u.link.mentions)

    def _knowledge_fallback(self, plan: Plan, off_topic: bool = False) -> None:
        # Même intention « hors_donnees » (journal, tableau de bord, apprentissage) ;
        # seul le message change : refus poli + rappel du domaine quand la question n'a aucun lien avec l'AFI.
        plan.intent, plan.source, plan.understood = "hors_donnees", "secours", False
        plan.say(lambda vv: t("off_topic" if off_topic else "no_info", vv))
        self._contact(plan, intro=False)

    def _not_covered(self, u: Understanding, plan: Plan, v: str) -> None:
        plan.intent, plan.source, plan.understood = "service_non_couvert", "secours", False
        plan.say(lambda vv: t("not_covered", vv))
        self._contact(plan, intro=False)

    def _contact(self, plan: Plan, intro: bool = False) -> None:
        contact = self.cfg.get_path("app.contact")
        plan.say(lambda vv: f"{t('contact_label', vv)} : {contact}")

    # ------------------------------------------------------------- rédaction
    def _render(self, plan: Plan, lang: str, script: str, v: str) -> tuple[str, bool]:
        lines, ok, fr_note = [], True, False
        # Les paragraphes à traduire partent en parallèle : le temps de réponse = la traduction la plus longue
        fr_texts = [str(p) for k, p in plan.blocks if k != "tpl"]
        translated: dict[int, str | None] = {}
        if v != "fr" and fr_texts:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(6, len(fr_texts))) as ex:
                outs = list(ex.map(lambda txt: llm().translate_locked(txt, lang, script)[0], fr_texts))
            translated = dict(enumerate(outs))
        i_fr = 0
        for kind, payload in plan.blocks:
            if kind == "tpl":
                lines.append(payload(v))
            else:
                text = str(payload)
                if v != "fr":
                    out = translated.get(i_fr)
                    if out:
                        text = out
                    else:
                        ok, fr_note = False, True
                i_fr += 1
                lines.append(text)
        if fr_note:
            note = t("fr_only", v)
            if note:
                lines.append(note)
        return "\n".join(x for x in lines if x is not None), ok

    def _speech(self, plan: Plan, lang: str, script: str, v: str) -> str:
        """Texte à lire : lettres arabes pour les dialectes (même en arabizi), unités prononcées."""
        sv = arab_variant(v)
        text, _ = self._render(plan, lang, "arab" if sv != v else script, sv)
        if sv == v and script == "latn" and lang in ("tn", "dz", "ly"):
            text = to_arabic(text)
        text = re.sub(r"\[\[(?:ZONE|LOT):\d+:([^\]]*)\]\]", r"\1", text)
        text = re.sub(r"\[\[PDF:[^:]*:([^\]]*)\]\]", r"\1", text)
        text = re.sub(r"\[\[CHOIX:[^\]]*\]\]", "", text)
        text = re.sub(r"\[\[SEC:[^\]]*\]\]", "", text)
        text = re.sub(r"https?://\S+|www\.\S+", "", text)
        text = re.sub(r"(?<=\d) (?=\d{3}\b)", "", text)
        units = SPOKEN_UNITS.get(lang, SPOKEN_UNITS["fr"])
        for u_, spoken in units.items():
            text = text.replace(" " + u_, spoken).replace(u_, spoken)
        text = text.replace("—", ",").replace("\n- ", "\n")
        return speech_court(text, sv)

    def _describe_understanding(self, u: Understanding) -> str:
        c = {k: v for k, v in u.crit.__dict__.items() if v is not None}
        meth = {m.key: m.method for m in u.link.mentions}
        return (f"comprendre : langue={u.lang}/{u.script} concepts={meth} critères={c}"
                + (f" pivot_fr=« {u.pivot_fr} »" if u.pivot_fr else ""))

    def _maybe_learn(self) -> None:
        self._learn_counter += 1
        n = self.cfg.get_path("learning.run_every_n_logs", 5)
        if self._learn_counter % n == 0:
            from app.learning.loop import run_learning_cycle
            threading.Thread(target=run_learning_cycle, daemon=True).start()


def _explained_words(u: Understanding) -> list[str]:
    """Mots du visiteur que les règles ne connaissaient pas et que l'IA a expliqués : « 5obz » = pain (agroalimentaire)."""
    if not u.used_llm:
        return []
    unk = {norm(w) for w in u.link.unknown}
    out = []
    for syn in u.llm_synonyms:
        mot, sens = str(syn.get("mot", "")).strip(), str(syn.get("sens", "")).strip()
        if not mot or not sens or norm(mot) not in unk or norm(mot) == norm(sens):
            continue
        concept = str(syn.get("concept") or "")
        # On n'affiche que les mots qui ont changé la compréhension (rattachés à un concept utile)
        if concept not in kg().family or concept in ("projet", "Lot", "prix", "superficie", "disponibilite", "comparer", "moins_cher"):
            continue
        lab = kg().label(concept, "fr")
        out.append(f"« {mot} » = {sens}" + (f" ({lab})" if lab and norm(lab) != norm(sens) else ""))
    return out[:4]


_CORRECTION = re.compile(
    r"\b(non|pardon|plut[oô]t|finalement|en fait|je me suis tromp|au lieu|instead|actually|rather|sorry|"
    r"lala|lee|bel 3aks|3ou?dh|stattdessen|yerine|hayır|aslında)\b|"
    r"(?<![ء-ي])(لا|بالعكس|عوض|بدلا|سامحني)(?![ء-ي])", re.I)   # lettres arabes seulement (« ، » ponctue)


# Vocabulaire propre aux marchés publics de l'AFI (cas d'usage 2, Nejah) : un investisseur n'emploie pas ces termes.
_MP_FORT = re.compile(
    r"march[ée]s? publics?|appels? d.offres?|\bsoumission(?:naire)?s?\b|d[ée]comptes?\b|ordres? de service|"
    r"commission (?:d.ouverture|d.[ée]valuation|de contr[ôo]le|d.achats)|(?:comparer|classer|[ée]valuer) (?:des|les|ces) offres|"
    r"\boffres? (?:financi|techni)|\btuneps\b|2014-1039|r[ée]ception (?:provisoire|d[ée]finitive)|r[èe]glement d[ée]finitif|"
    r"public procurement|\btenders?\b|\bbids?\b|صفق(?:ة|ات)|طلبات? العروض|إذن بالشروع|اذن بالشروع|"
    r"(?:offre|soumissionnaire)s? [A-Z]\s*[:=]", re.I)
_MP_MARCHE = re.compile(r"\bmarch[ée]s?\b", re.I)
_MP_CONTEXTE = re.compile(r"r[ée]alis[ée]|avancement|d[ée]lai contractuel|retard|critiques?|direction g[ée]n[ée]rale|"
                          r"ordinateurs|pr[ée]parer (?:ce|un|le)|titulaire|p[ée]nalit|ex[ée]cution|passation|attribu", re.I)
_MP_PAS_MARCHE = re.compile(r"[ée]tude de march[ée]|march[ée]s? (?:local|locaux|national|international|internationaux|[àa] l.export|cible)", re.I)


def est_marche_public(texte: str) -> bool:
    if _MP_FORT.search(texte):
        return True
    return bool(_MP_MARCHE.search(texte) and _MP_CONTEXTE.search(texte) and not _MP_PAS_MARCHE.search(texte))


_TABLE = re.compile(r"tableau|r[ée]sum|synth[eè]se|r[ée]capitul|\btable\b|summar|tabelle|zusammenfass|tablo|özet|"
                    r"جدول|لخص|ملخص|خلاصة|tableau|lakhes|5alas|khales", re.I)


_COMMENT = re.compile(r"comment|étapes?|etapes?|déroul|how (do|can|to)|steps|kifech|kifach|kifeh|كيفاش|كيف|خطوات|مراحل|wie |nasıl", re.I)


def _fiche_concise(details: str, comment: bool = False) -> str:
    """Fiche AFI résumée : une ligne par point (pas le texte intégral). « Comment acheter ? » → les étapes ;
    sinon → les conditions. Le détail complet reste disponible (« Résume-moi les étapes sous forme de tableau »)."""
    fiches = [f for f in re.split(r"\n\s*\n", details or "") if f.strip()]
    etapes = [f for f in fiches if re.match(r"\s*[ÉéEe]tapes", f)]
    autres = [f for f in fiches if f not in etapes]
    choix = (etapes or autres) if comment else (autres or etapes)
    texte = "\n\n".join(choix)
    lignes = _steps_of(texte)
    if len(lignes) < 2:                     # fiche sans liste numérotée : on la garde, raccourcie
        return _excerpt(texte, 600)
    titre = choix[0].strip().split("\n")[0].strip()
    titre = titre if titre.endswith(":") and len(titre) < 120 else ""
    corps = [f"{i}) {a}" + (f" : {b}" if b and len(b) <= 90 else "") for i, (a, b) in enumerate(lignes, 1)]
    return "\n".join(([titre] if titre else []) + corps)


def _steps_of(details: str) -> list[tuple[str, str]]:
    """Fiche « 1) … 2) … » -> lignes (étape courte, précision). Une liste à puces sert de repli."""
    parts = re.split(r"(?:^|\n)\s*\d+\s*[).]\s*", details or "")
    # une étape = sa première ligne, sans le titre de la fiche suivante qui s'y colle parfois (« … (ANPE). Étapes … : »)
    steps = [re.sub(r"\.\s+[^.]+:\s*$", "", p.strip().split("\n")[0]).strip().rstrip(".") for p in parts[1:] if p.strip()] or \
        [p.strip("-• ").strip() for p in (details or "").split("\n") if p.strip().startswith(("-", "•"))]
    rows = []
    for s in steps:
        s = re.sub(r"\s+", " ", s)
        m = re.match(r"^(.{6,70}?)\s*(?::|;|—| selon ces crit[eè]res :)\s+(.+)$", s)
        rows.append((m.group(1).strip(), m.group(2).strip()) if m else (s, ""))
    return rows[:12]


def _prenom(text: str) -> str | None:
    """« je m'appelle Iheb », « ena esmi Iheb », « اسمي … » → prénom (une ou deux formes, sans chiffres)."""
    from app.core.security import _NAME_INTRO
    m = _NAME_INTRO.search(text or "")
    if not m:
        return None
    nom = m.group(2).strip(" .,!?'-")
    mots = [w for w in nom.split() if not re.search(r"\d", w)][:2]
    if not mots or norm(mots[0]) in ("et", "w", "wa", "and", "je", "ena", "n7eb", "nheb"):
        return None
    if len(mots) == 2 and norm(mots[1]) in ("et", "w", "wa", "and", "je", "n7eb", "nheb", "nhab", "veux", "want", "cherche"):
        mots = mots[:1]
    return " ".join(w[:1].upper() + w[1:] for w in mots)[:40]


# Le client demande-t-il un CONSEIL ? Sinon la réponse s'en tient à ce qui est demandé (lots, prix, zones) :
# pas de « Mes conseils », d'hypothèses, de scénarios ni d'organismes non demandés.
_CONSEIL = re.compile(
    r"conseil|recommand|meilleur|le mieux|mieux adapt|plus adapt|qu'est-ce que vous (me )?propos|choisir|votre avis|"
    r"lequel|laquelle|que me propose|advice|advise|recommend|\bbest\b|\bbetter\b|which (one|zone|lot|region)|"
    r"tna?s+a7|nsa7|ns7ni|nasa7|a7sen|ahsen|a7san|chnowa (ya3jbek|t9oul)|"
    r"ينصح|تنصح|نصيح|انصح|أنصح|الأفضل|الافضل|احسن|أحسن|افضل|أفضل|شنوة تقول|"
    r"empfehl|\bbeste\b|\bbesser\b|ratschlag|öner|tavsiye|en iyi|hangisi", re.I)
_ORGANISME = re.compile(r"organisme|qui contacter|à qui (je )?(dois|m'adresser|s'adresser)|m'adresser|\bapii\b|\bapia\b|\btia\b|"
                        r"chkoun|chkon|شكون|من أتصل|بمن|wer ist zuständig|kime başvur", re.I)


# Le client cherche un terrain POUR LUI (le projet est alors demandé avant de choisir des lots)
_RECHERCHE = re.compile(r"je cherche|je recherche|je veux|j'ai besoin|je souhaite|il me faut|trouver|"
                        r"n7eb|nheb|n7ib|nlawej|nlaw[e]?j|نحب|نلوج|نبحث|أبحث|ابحث|أريد|اريد|"
                        r"\bi need\b|\bi want\b|looking for|ich suche|ich brauche|arıyorum|istiyorum", re.I)


_LOT_NUM = re.compile(r"(?:\blot|\blout|\bparcel(?:le)?|\bplot|\bgrundst[üu]ck|\bparsel|لوت|القطعة|قطعة|\b9at3a|\bgit3a)"
                      r"\s*(?:n[°o]\.?|num(?:[ée]ro)?|nr\.?|no\.?|رقم|عدد|ra9m|nomro|numro)?\s*(\d{1,4})\b"
                      r"(?!\s*(?:m²|m2|m\b|mètres?|metres?|متر|ha\b|hectares?|dt|dinars?|دينار))", re.I)
_ACHAT = re.compile(r"nechri|nchri|n?ech?tri|acheter|achat|\bbuy\b|kaufen|satın|نشري|شراء|اشتري|أشتري|ta9leb|takelfa|tkallef|"
                    r"t?kalf|يتكلف|تتكلف|كلفة|تكلفة|ycoute|coûte|coute|cost|kostet|maliyet", re.I)


def _numero_lot(texte: str) -> str | None:
    m = _LOT_NUM.search(texte or "")
    return m.group(1) if m else None


def demande_conseil(*textes: str | None) -> bool:
    return any(t and _CONSEIL.search(t) for t in textes)


def demande_organisme(*textes: str | None) -> bool:
    return any(t and _ORGANISME.search(t) for t in textes)


def _is_correction(text: str) -> bool:
    """Le visiteur corrige un critère (« Non, plutôt à Monastir ») ou enchaîne sur un autre lieu (« Et à Sfax ? »)."""
    t = (text or "").strip()
    short_follow = len(t.split()) <= 5 and re.match(r"^(et|w|and|und|ve|و)\b", t, re.I)
    return bool(_CORRECTION.search(t) or short_follow)


def _excerpt(text: str, n: int) -> str:
    text = re.sub(r"\n*\(Source\s*:[^)]*\)\s*$", "", (text or "").strip())
    if len(text) <= n:
        return text
    cut = text[:n]
    p = max(cut.rfind("\n"), cut.rfind(". "))
    return (cut[:p + 1] if p > n * 0.5 else cut).rstrip() + " …"


def _fmt_params(p: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in p.items() if v not in (None, False, [], ""))


def _global_choices() -> dict[str, dict]:
    """Boutons d'accueil reconnus dans toutes les langues, même sans tour précédent."""
    from app.lang.i18n import T
    acts = {"choice_find_lot": {"do": "find_lot"}, "choice_service": {"do": "service_menu"},
            "choice_incentives": {"do": "incentives"}, "choice_project": {"do": "ask_project"}}
    return {norm(label): act for key, act in acts.items() for label in T[key].values()}


_GLOBAL_CHOICES = _global_choices()
_AGENT: Agent | None = None


def agent() -> Agent:
    global _AGENT
    if _AGENT is None:
        _AGENT = Agent()
    return _AGENT
