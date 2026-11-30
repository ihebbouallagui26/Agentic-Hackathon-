"""API HTTP de Nejah, l'agent IA marchés publics de l'AFI."""
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from nejah.agent.agent import Agent
from nejah.config import settings
from nejah.llm.gemini import MoteurGemini
from nejah.llm.ollama import MoteurOllama
from nejah.registry import Registre
from nejah.routes_marches import router as router_marches
from nejah.routes_regles import router as router_regles
from nejah.routes_registre import router as router_registre
from nejah.routes_documents import router as router_documents

registre = Registre.charger(settings.assistants_file)
agent = Agent(
    registre,
    moteur_externe=MoteurGemini(settings.gemini_api_key.get_secret_value(), settings.gemini_model,
                                delai_s=settings.gemini_delai_s, secours=settings.gemini_modeles_secours),
    moteur_local=MoteurOllama(settings.ollama_url, settings.ollama_model),
)

app = FastAPI(title=f"{registre.nom_agent} — Agent IA marchés publics AFI", version="0.3.0")
app.include_router(router_regles)
app.include_router(router_marches)
app.include_router(router_registre)
app.include_router(router_documents)


class Question(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(None, description="Identifiant renvoyé par la réponse précédente, pour garder le contexte")
    lang: str = Field("fr", pattern="^(fr|ar|en|tn)$", description="Langue de l'interface (Nejah répond dans la langue du message)")
    confidentiel: bool = Field(False, description="Forcer le traitement local (aucun envoi vers un moteur externe)")


class OutilAppele(BaseModel):
    nom: str
    arguments: dict
    resultat: dict


class Reponse(BaseModel):
    session_id: str
    message: str
    assistant: str | None
    moteur: str
    confidentiel: bool
    outils: list[OutilAppele]
    suggestions: list[str] = []
    langue: str | None = None      # tn (derja), ar, fr, en : la voix de lecture suit la langue de la réponse
    lecture: str = ""              # version parlée (≈ 25 s, une seule langue), comme Dalila ; le reste reste à l'écran
    script: str | None = None      # écriture de la réponse : arab ou latn (arabizi)
    voix_langue: str | None = None # langue de la voix qui lit « lecture » (8 langues, voix d'homme)


@app.get("/", include_in_schema=False)
def accueil() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get("/health")
def health() -> dict:
    return {"statut": "ok", "agent": registre.nom_agent}


@app.get("/assistants")
def lister_assistants() -> list[dict]:
    return [
        {"id": a.id, "nom": a.nom, "description": a.description, "outils": a.outils}
        for a in registre.assistants
    ]


@app.post("/chat", response_model=Reponse)
def chat(q: Question) -> Reponse:
    r = agent.repondre(q.message, session_id=q.session_id, lang=q.lang, confidentiel_force=q.confidentiel)
    from nejah.agent.lecture import version_parlee
    lecture, voix_langue = version_parlee(r.message, r.langue, r.script, r.lecture_ia)
    champs = {k: v for k, v in r.__dict__.items() if k != "lecture_ia"}
    return Reponse(**champs, lecture=lecture, voix_langue=voix_langue)
