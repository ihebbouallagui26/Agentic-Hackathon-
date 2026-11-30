"""Service HTTP de l'agent Dalila (module communication + module administration).

Contrat compatible avec la carte publique Laravel : POST /carte/chatbot
  entrée  : message (≤500), history (≤20), lang, contexte {page, zone_id, lot_id, favoris}
  sortie  : message (balises [[ZONE]] [[LOT]] [[CHOIX]] [[PDF]]), log_id, source, action
Démarrage : uvicorn app.main:app --port 8000   (voir README)
"""
from __future__ import annotations

import hmac
import logging
import time
import uuid
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import DIST, ROOT, STATIC, secret, settings
from app.data import db, store, vitrines

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("dalila")

app = FastAPI(title="Dalila — Agent IA de l'AFI", version="1.0",
              description="Agent multilingue (8 langues, tunisien et arabizi), voix, ontologie OWL/RDF, apprentissage contrôlé.")
app.add_middleware(CORSMiddleware, allow_origins=settings().get_path("security.cors_origins", ["*"]),
                   allow_methods=["GET", "POST"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")      # pages historiques, images, maquettes, envois
if (DIST / "assets").exists():                                           # application React compilée (npm run build)
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


# ----------------------------------------------------------------- sécurité
_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, per_minute: int = 40) -> None:
    ip = request.client.host if request.client else "?"
    q, now = _hits[ip], time.time()
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_minute:
        raise HTTPException(429, "Trop de requêtes, réessayez dans une minute.")
    q.append(now)


def admin(x_admin_token: str = Header(default="")) -> None:
    expected = secret(settings().get_path("security.admin_token_env", "DALILA_ADMIN_TOKEN"))
    if not expected or x_admin_token != expected:
        raise HTTPException(401, "Accès réservé aux agents de l'AFI.")


@app.exception_handler(Exception)
async def no_raw_errors(request: Request, exc: Exception):  # BNF4 : aucun message d'erreur brut
    log.exception("Erreur non gérée")
    return JSONResponse(status_code=200 if request.url.path == "/carte/chatbot" else 500, content={
        "message": "Je rencontre un souci technique. Vous pouvez contacter l'AFI : " + settings().get_path("app.contact", ""),
        "log_id": None, "source": "secours", "action": None})


@app.on_event("startup")
def warmup() -> None:
    from app.semantic.ontology import kg
    from app.semantic.search import index
    t0 = time.time()
    kg(), index(), db.zones()
    log.info("Dalila prête en %.1fs (graphe v%s, %d documents)", time.time() - t0, kg().version, len(index().docs))


# ----------------------------------------------------------------- conversation
class Msg(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class ChatIn(BaseModel):
    message: str = Field(default="", max_length=2000)
    history: list[Msg] = Field(default_factory=list, max_length=40)
    lang: str | None = None
    contexte: dict | None = None
    session_id: str | None = Field(default=None, max_length=64)
    voice: bool = False
    voice_lang: str | None = Field(default=None, max_length=5)   # langue reconnue par la dictée


def _client(request: Request) -> dict | None:
    """Client connecté (cookie HttpOnly) ou None pour un visiteur anonyme."""
    from app.comptes import service as comptes
    return comptes.depuis_jeton(request.cookies.get(comptes.COOKIE))


def _conversation(sid: str | None, user: dict | None) -> str:
    """Une conversation n'est accessible qu'à son propriétaire ; sinon on en ouvre une nouvelle."""
    from app.comptes import service as comptes
    sid = (sid or "")[:64] or uuid.uuid4().hex
    owner = comptes.proprietaire(sid)
    if owner is not None and (not user or owner != user["id"]):
        return uuid.uuid4().hex
    return sid


@app.post("/carte/chatbot")
def chatbot(body: ChatIn, request: Request):
    rate_limit(request)
    from app.agent.agent import agent
    user = _client(request)
    sid = _conversation(body.session_id, user)
    hist = [m.model_dump() for m in body.history][-settings().get_path("app.max_history", 20):]
    out = agent().handle(body.message, sid, history=hist, lang_hint=body.lang, contexte=body.contexte, voice=body.voice,
                          voice_lang=body.voice_lang, user=user)
    out["session_id"] = sid
    return out


@app.post("/carte/chatbot/flux")
def chatbot_flux(body: ChatIn, request: Request):
    """Comme /carte/chatbot, mais la démarche de Dalila arrive étape par étape (une ligne JSON par événement),
    pour l'afficher sous le message pendant l'attente. Le dernier événement contient la réponse complète."""
    import json as _json
    from fastapi.responses import StreamingResponse
    rate_limit(request)
    from app.agent.agent import agent
    user = _client(request)
    sid = _conversation(body.session_id, user)

    def flux():
        try:
            for ev in agent().handle_stream(body.message, sid, lang_hint=body.lang, contexte=body.contexte,
                                            voice=body.voice, voice_lang=body.voice_lang, user=user):
                if ev["type"] == "resultat":
                    ev["data"]["session_id"] = sid
                yield _json.dumps(ev, ensure_ascii=False) + "\n"
        except Exception:
            log.exception("Flux de réponse interrompu")
            yield _json.dumps({"type": "erreur"}) + "\n"

    return StreamingResponse(flux(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class AvisIn(BaseModel):
    log_id: int
    avis: int = Field(ge=0, le=1)          # 1 utile, 0 pas utile
    commentaire: str | None = Field(default=None, max_length=500)


@app.post("/carte/chatbot/avis")
def avis(body: AvisIn):
    from app.core.security import anonymize
    ok = store.set_feedback(body.log_id, body.avis, anonymize(body.commentaire) if body.commentaire else None)
    return {"ok": ok}


class FormIn(BaseModel):
    session_id: str
    form: dict
    champs: dict = {}
    lang: str | None = None


def _suite_officielle(zone: dict | None, v: str) -> list[str]:
    """Étapes qui suivent le dépôt, tirées de la fiche officielle AFI de la zone (intérieur ou littoral)."""
    from app.agent import tools
    from app.agent.agent import _steps_of
    from app.lang.i18n import t
    z = db.zone(zone["id"]) if zone and zone.get("id") else None
    if not z:
        return [t("form_after_unknown", v)]
    card = tools.service_card("svc_acquisition", devreg=z.dev_regional, want="conditions")
    # le dépôt lui-même est déjà dans « ce qu'il vous reste à faire »
    deja = ("dépôt d'une demande", "le promoteur dépose", "dépôt de la demande")
    etapes = [(a, b) for a, b in _steps_of(card["details"]) if not a.lower().startswith(deja)]
    if not etapes:
        return [t("form_after_unknown", v)]
    cas = t("opt_devreg" if z.dev_regional else "opt_littoral", v)
    return [t("form_official", v, cas=cas), *(f"- {a} : {b}" if b else f"- {a}" for a, b in etapes), "",
            t("source", v, v=card["source"])]


@app.post("/carte/chatbot/formulaire/confirmer")
def confirm_form(body: FormIn, request: Request):
    """BF11 : le promoteur confirme lui-même ; le service contrôle les champs saisis, garde une copie de la
    demande et donne une référence, mais n'effectue aucun dépôt automatique."""
    from app.data import demandes
    from app.lang.i18n import t, variant
    rate_limit(request, 20)
    st = store.session_get(body.session_id)
    v = variant(st.get("lang", body.lang or "fr"), st.get("script", "latn"))
    try:
        d = demandes.enregistrer(body.session_id, body.form, body.champs)
    except ValueError as e:
        return JSONResponse({"erreurs": e.args[0]}, status_code=422)
    store.log_turn(session_id=body.session_id, question="[confirmation du formulaire]", lang=st.get("lang"),
                   intent="formulaire_confirme", answer=f"demande confirmée par le promoteur — réf. {d['reference']}",
                   source="formulaire", understood=1)
    pieces = d["donnees"]["pieces_a_joindre"]
    etapes = [t("form_step_ref", v, ref=d["reference"]), t("form_step_apii", v)]
    if pieces:
        etapes.append(t("form_step_pieces", v, n=len(pieces), pieces=" · ".join(pieces)))
    etapes += [t("form_step_contact", v), t("form_step_place", v, lieu=t("place_afi", v))]
    lignes = [t("form_confirmed", v), "", t("form_next", v), *("- " + e for e in etapes), ""]
    lignes += _suite_officielle(d["donnees"].get("zone"), v)
    message = "\n".join(lignes)
    return {"message": message, "reference": d["reference"],
            "demande": d["donnees"], "statut": "confirmé par le promoteur — à déposer par lui"}


# ----------------------------------------------------------------- demandes d'acquisition (page de dépôt + Espace AFI)
@app.get("/demande")
def demande_page():
    return FileResponse(STATIC / "demande.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/demande/options")
def demande_options():
    """Zones et lots disponibles (base AFI) pour la page de dépôt."""
    from app.data import demandes
    par_zone: dict[int, list] = {}
    for l in db.lots_disponibles():
        par_zone.setdefault(l.zone_id, []).append({"id": l.id, "numero": l.num, "superficie_m2": l.surface})
    zones = [{"id": z.id, "nom": z.nom, "gouvernorat": z.gouv.get("fr") if isinstance(z.gouv, dict) else str(z.gouv),
              "developpement_regional": z.dev_regional, "prix_dt_m2": z.prix_m2,
              "lots": sorted(par_zone.get(z.id, []), key=lambda x: x["superficie_m2"] or 0)}
             for z in sorted(db.zones().values(), key=lambda z: z.nom)]
    return {"zones": zones, "pieces": demandes.PIECES, "max_piece_mo": demandes.MAX_PIECE // (1024 * 1024),
            "max_pieces": demandes.MAX_PIECES}


@app.post("/api/demandes")
async def demande_deposer(request: Request, champs: str = Form(...), session_id: str = Form(""), reference_chat: str = Form(""),
                          pieces: list[str] = Form([]), fichiers: list[UploadFile] = File([])):
    """Dépôt par le promoteur lui-même (il clique sur « Déposer ») : enregistré dans la base, suivi dans l'Espace AFI."""
    import json as _json
    from app.data import demandes
    rate_limit(request, 6)
    try:
        valeurs = _json.loads(champs)
        assert isinstance(valeurs, dict)
    except Exception:
        raise HTTPException(400, "Formulaire illisible.")
    contenus = []
    for i, f in enumerate(fichiers[: demandes.MAX_PIECES + 1]):
        contenus.append((pieces[i] if i < len(pieces) else "Autre pièce", f.filename or "fichier", await f.read(demandes.MAX_PIECE + 1)))
    sid = session_id.strip()[:64] or uuid.uuid4().hex
    try:
        d = demandes.deposer(sid, valeurs, contenus, reference_chat.strip() or None)
    except demandes.Refus as e:
        return JSONResponse({"erreurs": e.args[0]}, status_code=422)
    store.log_turn(session_id=sid, question="[dépôt de la demande d'acquisition]", intent="demande_deposee",
                   answer=f"demande déposée en ligne — réf. {d['reference']}", source="formulaire", understood=1)
    return {"reference": d["reference"], "complete_le_chat": d["complete_le_chat"],
            "pieces": [p["piece"] for p in d["donnees"]["pieces"]]}


class SuiviIn(BaseModel):
    statut: str
    note: str | None = None


@app.get("/api/admin/demandes", dependencies=[Depends(admin)])
def admin_demandes():
    from app.data import demandes
    return demandes.lister()


@app.post("/api/admin/demandes/{reference}", dependencies=[Depends(admin)])
def admin_demande_suivi(reference: str, body: SuiviIn):
    from app.data import demandes
    try:
        return {"demande": demandes.suivre(reference, body.statut, body.note)}
    except KeyError:
        raise HTTPException(404, "Demande introuvable.")
    except demandes.Refus as e:
        return JSONResponse({"erreurs": e.args[0]}, status_code=422)


@app.get("/api/admin/demandes/{reference}/pieces/{fichier}", dependencies=[Depends(admin)])
def admin_demande_piece(reference: str, fichier: str):
    from app.data import demandes
    chemin = demandes.fichier_piece(reference, fichier)
    if not chemin:
        raise HTTPException(404, "Pièce introuvable.")
    types = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg"}
    return FileResponse(chemin, media_type=types.get(chemin.suffix, "application/octet-stream"),
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


# ----------------------------------------------------------------- voix
@app.get("/api/voix/config")
def voice_config():
    from app.engines import speech
    c = settings().get_path("engines.speech", {})
    return {"stt": speech.stt_provider(), "tts": speech.tts_provider(), "locales": c.get("stt_locales", {}),
            "voices": c.get("tts_voices", {}), "keep_audio": c.get("keep_audio", False)}


@app.post("/api/voix/stt")
async def stt(request: Request, audio: UploadFile = File(...), lang: str = Form("auto"), last: str = Form("")):
    rate_limit(request, 30)
    from app.engines import speech
    data = await audio.read()
    if len(data) > 3_000_000:
        raise HTTPException(413, "Audio trop long (60 s maximum).")
    # Mode « Auto » : dernière langue de la conversation (ou anglais) + tunisien (prioritaire) + français.
    # ar-TN reconnaît aussi l'arabe standard ; 3 langues au plus (limite du palier gratuit Azure).
    active = settings().get_path("languages.active", [])
    first = last if last in active and last not in ("tn", "fr") else "en"
    cands = [x for x in [first, "tn", "fr"] if x in active]
    res = speech.transcribe(data, lang if lang in active else None, cands)
    del data  # BNF8 : l'audio n'est jamais conservé
    return res


class TtsIn(BaseModel):
    text: str = Field(max_length=3000)
    lang: str = "fr"
    voix: str = "femme"        # « homme » : voix de Nejah ; Dalila garde la voix de femme


@app.post("/api/voix/tts")
def tts(body: TtsIn, request: Request):
    rate_limit(request, 30)
    from app.engines import speech
    res = speech.synthesize(body.text, body.lang, body.voix if body.voix in speech.VOIX else "femme")
    if res is None:
        return Response(status_code=204)
    audio, mime = res
    return Response(content=audio, media_type=mime)


# ----------------------------------------------------------------- carte
@app.get("/api/zones")
def zones():
    return [z.public() for z in db.zones().values()]


def _lot_public(l, avec: set[int] | None = None) -> dict:
    z = db.zone(l.zone_id)
    avec = vitrines.lots_avec_vitrine() if avec is None else avec
    return {"id": l.id, "numero": l.num, "superficie_m2": l.surface, "zone_id": l.zone_id,
            "zone": z.nom if z else None, "prix_dt_m2": z.prix_m2 if z else None,
            "geom": db.lot_geom(l.zone_id, l.num), "vitrine": l.id in avec}


@app.get("/api/zones/{zone_id}/lots")
def zone_lots(zone_id: int):
    """Plan 3D d'une zone : lots disponibles (avec leur parcelle réelle quand le plan AFI l'a),
    autres parcelles (vendues ou réservées, en contexte) et contour de la zone."""
    avec = vitrines.lots_avec_vitrine()
    lots = [_lot_public(l, avec) for l in db.lots_disponibles([zone_id])]
    dispo = {l["numero"].strip() for l in lots}
    plan = db.zone_plan(zone_id)
    autres = [{"numero": n, "geom": g} for n, g in plan.items() if n and n not in dispo]
    return {"lots": lots, "autres": autres, "contour": plan.get("")}


@app.get("/api/lots/{lot_id}")
def lot_detail(lot_id: int):
    l = db.lot(lot_id)
    if not l:
        return JSONResponse({"error": "lot introuvable"}, status_code=404)
    return _lot_public(l)


@app.get("/api/lots/{lot_id}/vitrine")
def lot_vitrine(lot_id: int):
    """Photos (par espace) et modèle 3D éventuel du lot, ajoutés depuis le tableau de bord AFI."""
    return vitrines.get(lot_id) or {"lot_id": lot_id, "titre": None, "type": "usine", "type_libelle": "Usine",
                                    "description": None, "modele_url": None, "medias": []}


@app.get("/api/health")
def health():
    from app.engines import speech
    from app.engines.llm import llm
    from app.semantic.ontology import kg
    from app.engines.llm import stats as llm_stats
    return {"ok": True, "llm": llm().provider if llm().available else "aucun (mode sans IA)", "llm_last_error": llm().last_error,
            "llm_modeles": llm_stats(),
            "voix": {"stt": speech.stt_provider(), "tts": speech.tts_provider()}, "graphe_version": kg().version,
            "zones": len(db.zones())}


# ----------------------------------------------------------------- administration (agent de l'AFI)
@app.get("/api/admin/journal", dependencies=[Depends(admin)])
def journal(limit: int = 200):
    return store.query("SELECT * FROM learning_journal ORDER BY id DESC LIMIT ?", (limit,))


@app.post("/api/admin/journal/{jid}/annuler", dependencies=[Depends(admin)])
def rollback(jid: int):
    from app.learning.loop import rollback as rb
    if not rb(jid):
        raise HTTPException(404, "Ajout introuvable ou déjà annulé.")
    return {"ok": True}


@app.post("/api/admin/apprendre", dependencies=[Depends(admin)])
def learn_now():
    from app.learning.loop import run_learning_cycle
    return run_learning_cycle()


@app.get("/api/admin/candidats", dependencies=[Depends(admin)])
def candidates():
    return store.query("SELECT word, concept, lang, COUNT(DISTINCT session_id) conversations, GROUP_CONCAT(DISTINCT origin) origines, "
                       "MAX(processed) traite FROM learning_candidates GROUP BY word, concept, lang ORDER BY conversations DESC")


@app.get("/api/admin/besoins", dependencies=[Depends(admin)])
def needs():
    """Analyse des besoins (BF12, BF24) : intentions, questions sans réponse, dialecte mal compris."""
    return {
        "intentions": store.query("SELECT intent, COUNT(*) n FROM logs GROUP BY intent ORDER BY n DESC"),
        "langues": store.query("SELECT lang, script, COUNT(*) n, ROUND(AVG(understood)*100,1) compris_pct FROM logs GROUP BY lang, script ORDER BY n DESC"),
        "sans_reponse": store.query("SELECT id, ts, lang, question, intent FROM logs WHERE intent IN ('hors_donnees','service_non_couvert') ORDER BY id DESC LIMIT 100"),
        "dialecte_mal_compris": store.query("SELECT id, ts, lang, script, question, unknown_tokens, avis FROM logs WHERE lang IN ('tn','dz','ly') "
                                            "AND (understood=0 OR avis=0) ORDER BY id DESC LIMIT 100"),
        "avis_negatifs": store.query("SELECT id, ts, lang, question, avis_commentaire FROM logs WHERE avis=0 ORDER BY id DESC LIMIT 100"),
        "concepts_frequents": _concept_counts(),
    }


def _concept_counts():
    import json
    from collections import Counter
    c = Counter()
    for r in store.query("SELECT concepts FROM logs"):
        c.update(json.loads(r["concepts"] or "[]"))
    return c.most_common(30)


@app.get("/api/admin/sources", dependencies=[Depends(admin)])
def sources_status():
    from app.sources.reader import status
    return {"urls": status(), "citees_sans_lecture": settings().get_path("sources.cited_only", [])}


@app.post("/api/admin/sources/relire", dependencies=[Depends(admin)])
def sources_refresh(name: str | None = None):
    from app.sources.reader import read_source, refresh_all
    if name:
        entry = next((e for e in settings().get_path("sources.urls", []) if e["name"] == name), None)
        if not entry:
            raise HTTPException(404, "Source inconnue (seules les URL de la configuration sont lues).")
        res = read_source(entry)
        from app.semantic.search import rebuild
        rebuild()
        return res
    return refresh_all(force=True)


@app.get("/api/admin/ontologie", dependencies=[Depends(admin)])
def ontology():
    from app.semantic.ontology import kg
    ok, problems = kg().consistency()
    return {"version": kg().version, "triplets": len(kg().core) + len(kg().learned), "libelles_appris": len(kg().learned) // 2,
            "familles": kg().family_tests(), "coherente": ok, "problemes": problems}


@app.get("/api/admin/ontologie.ttl", dependencies=[Depends(admin)])
def ontology_ttl():
    from app.semantic.ontology import kg
    p = kg().export_turtle()
    return FileResponse(p, media_type="text/turtle", filename="afi-ontologie.ttl")


class SparqlIn(BaseModel):
    query: str = Field(max_length=4000)


@app.post("/api/admin/sparql", dependencies=[Depends(admin)])
def sparql(body: SparqlIn):
    from app.semantic.ontology import kg
    q = body.query.strip()
    if not q.upper().lstrip().startswith(("SELECT", "ASK", "PREFIX")) or any(w in q.upper() for w in ("INSERT", "DELETE", "LOAD", "CLEAR", "DROP")):
        raise HTTPException(400, "Lecture seule : SELECT ou ASK.")
    res = kg().sparql(q)
    return {"vars": [str(v) for v in res.vars or []], "rows": [[str(x) if x is not None else None for x in row] for row in list(res)[:200]]}


@app.get("/api/admin/mesures", dependencies=[Depends(admin)])
def metrics():
    import json
    rows = store.query("SELECT id, ts, label, data FROM metrics ORDER BY id DESC LIMIT 20")
    for r in rows:
        r["data"] = json.loads(r["data"])
    live = store.query("SELECT COUNT(*) n, ROUND(AVG(latency_ms)) ms_moy, MAX(latency_ms) ms_max, ROUND(AVG(understood)*100,1) compris_pct, "
                       "SUM(avis=1) utiles, SUM(avis=0) pas_utiles FROM logs")[0]
    return {"evaluations": rows, "production": live}


@app.post("/api/admin/evaluer", dependencies=[Depends(admin)])
def evaluate(label: str = "evaluation"):
    from app.learning.evaluate import run
    res = run(label=label)
    return {"summary": res["summary"], "consistency": res["consistency"],
            "echecs": [r for r in res["rows"] if not (r["lang_ok"] and r["intent_ok"] and r["facts_ok"] and r["numbers_ok"])]}


@app.get("/api/admin/moteurs", dependencies=[Depends(admin)])
def engines():
    from app.engines import speech
    from app.engines.llm import llm
    c = settings()
    return {"llm": {"provider": llm().provider, "disponible": llm().available, "modeles": llm().models, "derniere_erreur": llm().last_error,
                    "appels": llm().calls, "dernier_modele": llm().last_model, "par_modele": __import__("app.engines.llm", fromlist=["stats"]).stats()},
            "voix": {"stt": speech.stt_provider(), "tts": speech.tts_provider(), "azure": speech.azure_ready()},
            "langues_actives": c.get_path("languages.active"), "embeddings": c.get_path("engines.embeddings.provider")}


# ----------------------------------------------------------------- vitrines 3D des lots (agent de l'AFI)
def _lot_ou_404(lot_id: int):
    l = db.lot(lot_id)
    if not l:
        raise HTTPException(404, "Lot introuvable dans la base AFI.")
    return l


@app.get("/api/admin/vitrines", dependencies=[Depends(admin)])
def admin_vitrines():
    out = []
    for v in vitrines.lister():
        l = db.lot(v["lot_id"])
        z = db.zone(l.zone_id) if l else None
        out.append({**v, "numero": l.num if l else "?", "superficie_m2": l.surface if l else None,
                    "zone": z.nom if z else None, "zone_id": l.zone_id if l else v.get("zone_id")})
    return {"vitrines": out, "espaces": vitrines.ESPACES, "types": vitrines.TYPES}


@app.post("/api/admin/lots/{lot_id}/vitrine", dependencies=[Depends(admin)])
def admin_vitrine_fiche(lot_id: int, titre: str = Form(""), type: str = Form("usine"), description: str = Form("")):
    l = _lot_ou_404(lot_id)
    vitrines.enregistrer(lot_id, l.zone_id, titre, type, description)
    return vitrines.get(lot_id)


@app.post("/api/admin/lots/{lot_id}/medias", dependencies=[Depends(admin)])
async def admin_vitrine_images(lot_id: int, fichiers: list[UploadFile] = File(...), espace: str = Form("exterieur"),
                               legende: str = Form("")):
    l = _lot_ou_404(lot_id)
    if not vitrines.store.query("SELECT 1 FROM lot_vitrines WHERE lot_id=?", (lot_id,)):
        vitrines.enregistrer(lot_id, l.zone_id, None, "usine", None)
    ajoutees, refus = [], []
    for f in fichiers[:20]:
        try:
            ajoutees.append(vitrines.ajouter_image(lot_id, await f.read(vitrines.MAX_IMAGE + 1), espace, legende))
        except vitrines.Refus as e:
            refus.append({"fichier": f.filename, "raison": str(e)})
    return {"ajoutees": ajoutees, "refus": refus, "vitrine": vitrines.get(lot_id)}


@app.post("/api/admin/lots/{lot_id}/modele", dependencies=[Depends(admin)])
async def admin_vitrine_modele(lot_id: int, fichier: UploadFile = File(...)):
    l = _lot_ou_404(lot_id)
    try:
        url = vitrines.definir_modele(lot_id, l.zone_id, await fichier.read(vitrines.MAX_MODELE + 1))
    except vitrines.Refus as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"modele_url": url, "vitrine": vitrines.get(lot_id)}


@app.post("/api/admin/lots/{lot_id}/modele/retirer", dependencies=[Depends(admin)])
def admin_vitrine_modele_retirer(lot_id: int):
    vitrines.retirer_modele(lot_id)
    return vitrines.get(lot_id) or {}


class MediaMaj(BaseModel):
    espace: str | None = None
    legende: str | None = None


@app.post("/api/admin/medias/{media_id}", dependencies=[Depends(admin)])
def admin_media_modifier(media_id: int, body: MediaMaj):
    return {"ok": vitrines.modifier_media(media_id, body.espace, body.legende)}


@app.post("/api/admin/medias/{media_id}/supprimer", dependencies=[Depends(admin)])
def admin_media_supprimer(media_id: int):
    return {"ok": vitrines.supprimer_media(media_id)}


# ----------------------------------------------------------------- pages
def _page_historique(name: str) -> Response:
    """Page historique servie seule (sans React) : CSS et JS versionnés par leur date de modification."""
    html = (STATIC / name).read_text(encoding="utf-8")
    for asset in ("style.css", "app.js", "lot3d.js"):
        v = int((STATIC / asset).stat().st_mtime)
        html = html.replace(f"/static/{asset}\"", f"/static/{asset}?v={v}\"")
    return Response(html, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-cache"})


def _app_react(fallback: str) -> Response:
    """Application React (accueil 3D, carte, Espace AFI) ; si elle n'est pas compilée, la page historique."""
    index = DIST / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return _page_historique(fallback) if fallback.endswith("carte.html") else FileResponse(STATIC / fallback)


@app.get("/")
def home():
    return _app_react("carte.html")


@app.get("/carte")
def carte_page():
    return _app_react("carte.html")


@app.middleware("http")
async def no_stale_assets(request: Request, call_next):
    """Feuilles de style et scripts : revalidation à chaque chargement (léger en local, jamais périmé)."""
    resp = await call_next(request)
    if request.url.path.startswith("/static/") and request.url.path.endswith((".css", ".js", ".html")):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/voix")
def voices_page():
    return FileResponse(STATIC / "voices.html")


@app.get("/admin")
def admin_page():
    return _app_react("admin.html")


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return "User-agent: *\nDisallow: /api/admin\n"


# ----------------------------------------------------------------- marchés publics (Espace AFI)
# Les marchés publics sont gérés par Nejah (agent marchés publics) : registre, saisie et tableau de bord DG
# sont servis sous /api/nejah (voir _monter_nejah) ; Dalila n'a plus de copie des marchés.


# ----------------------------------------------------------------- données de l'AFI (import d'un export SQL)
@app.get("/api/admin/donnees", dependencies=[Depends(admin)])
def admin_donnees():
    from app.data import importer
    return {"active": importer.chemin_actif().name, "versions": importer.versions(), "historique": importer.historique()}


@app.post("/api/admin/donnees/import", dependencies=[Depends(admin)])
def admin_donnees_import(fichier: UploadFile = File(...)):
    # fonction synchrone : FastAPI l'exécute dans un fil à part, la carte reste disponible pendant l'import
    from app.data import importer
    data = fichier.file.read(importer.MAX_BYTES + 1)
    try:
        return importer.importer(data, fichier.filename or "")
    except importer.ImportRefuse as e:
        return JSONResponse({"error": str(e)}, status_code=400)


class VersionIn(BaseModel):
    fichier: str = Field(max_length=80)


@app.post("/api/admin/donnees/restaurer", dependencies=[Depends(admin)])
def admin_donnees_restaurer(body: VersionIn):
    from app.data import importer
    try:
        return importer.restaurer(body.fichier)
    except importer.ImportRefuse as e:
        return JSONResponse({"error": str(e)}, status_code=400)


# ----------------------------------------------------------------- orchestration LangGraph (schémas)
@app.get("/api/admin/graphes", dependencies=[Depends(admin)])
def admin_graphes():
    from app.agent.graphe import ACTIONS, schemas
    return {"schemas": schemas(), "actions": ACTIONS}



# ----------------------------------------------------------------- comptes clients (connexion Google uniquement)
class GoogleIn(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)     # jeton d'identité renvoyé par le bouton Google


class ProfilIn(BaseModel):
    nom: str | None = Field(default=None, max_length=40)
    oublier_projet: bool = False


def _avec_cookie(request: Request, data: dict, token: str | None) -> JSONResponse:
    from app.comptes import service as comptes
    resp = JSONResponse(data)
    if token:
        resp.set_cookie(comptes.COOKIE, token, max_age=comptes.SESSION_TTL, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/")
    else:
        resp.delete_cookie(comptes.COOKIE, path="/")
    return resp


def _compte_action(fn):
    from app.comptes import service as comptes
    try:
        return fn()
    except comptes.CompteErreur as e:
        return JSONResponse({"error": str(e)}, status_code=400)


def _exiger_client(request: Request) -> dict:
    user = _client(request)
    if not user:
        raise HTTPException(401, "Connectez-vous.")
    return user


@app.post("/api/compte/google")
def compte_google(body: GoogleIn, request: Request):
    """« Continuer avec Google » : le jeton signé par Google est vérifié côté serveur, puis notre session est ouverte."""
    rate_limit(request, per_minute=10)
    from app.comptes import service as comptes

    def go():
        user, token, nouveau = comptes.connecter_google(body.credential)
        return _avec_cookie(request, {"user": user, "nouveau": nouveau}, token)
    return _compte_action(go)


@app.post("/api/compte/deconnexion")
def compte_deconnexion(request: Request):
    from app.comptes import service as comptes
    comptes.deconnecter(request.cookies.get(comptes.COOKIE))
    return _avec_cookie(request, {"ok": True}, None)


@app.get("/api/compte/moi")
def compte_moi(request: Request):
    from app.comptes import service as comptes
    user = _client(request)
    cid = comptes.client_id()      # identifiant public de l'application Google (pas un secret)
    if not user:
        return {"user": None, "google_client_id": cid}
    return {"user": user, "conversations": comptes.conversations(user["id"]), "google_client_id": cid}


@app.get("/api/compte/conversations/{conv_id}")
def compte_conversation(conv_id: str, request: Request):
    from app.comptes import service as comptes
    user = _exiger_client(request)
    return _compte_action(lambda: {"id": conv_id, "messages": comptes.messages(user["id"], conv_id)})


@app.post("/api/compte/conversations/{conv_id}/supprimer")
def compte_conversation_supprimer(conv_id: str, request: Request):
    from app.comptes import service as comptes
    user = _exiger_client(request)
    return _compte_action(lambda: (comptes.supprimer_conversation(user["id"], conv_id), {"ok": True})[1])


@app.post("/api/compte/profil")
def compte_profil(body: ProfilIn, request: Request):
    from app.comptes import service as comptes
    user = _exiger_client(request)
    prof = dict(user["profil"])
    if body.oublier_projet:
        prof.pop("project", None)
    return {"user": comptes.maj_profil(user["id"], nom=body.nom, profil=prof)}


@app.post("/api/compte/supprimer")
def compte_supprimer(request: Request):
    from app.comptes import service as comptes
    user = _exiger_client(request)
    comptes.supprimer_compte(user["id"])
    return _avec_cookie(request, {"ok": True}, None)


# ----------------------------------------------------------------- Nejah, l'agent marchés publics (2e agent de l'AFI)
def _monter_nejah() -> None:
    """Monte l'API de Nejah sous /api/nejah, réservée aux agents de l'AFI (même code d'accès que l'Espace AFI).

    Si Nejah ne peut pas démarrer (dépendance ou base indisponible), Dalila continue de fonctionner normalement.
    """
    try:
        from nejah.demarrage import preparer_base
        from nejah.main import app as nejah_app
        etat = preparer_base()
        log.info("Nejah prêt : %s", etat)
    except Exception:
        log.exception("Nejah n'a pas pu démarrer : le reste de Dalila fonctionne")
        return

    async def reserve_agents_afi(scope, receive, send):
        """Enveloppe ASGI : chaque requête vers Nejah doit porter le code d'accès de l'Espace AFI.
        (Une enveloppe plutôt qu'un middleware ajouté à Nejah : elle marche même si l'application Nejah a déjà démarré.)"""
        if scope["type"] == "http":
            expected = secret(settings().get_path("security.admin_token_env", "DALILA_ADMIN_TOKEN"))
            entetes = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            if not expected or not hmac.compare_digest(entetes.get("x-admin-token", ""), expected):
                await JSONResponse({"detail": "Accès réservé aux agents de l'AFI."}, status_code=401)(scope, receive, send)
                return
        await nejah_app(scope, receive, send)

    app.mount("/api/nejah", reserve_agents_afi)


_monter_nejah()
