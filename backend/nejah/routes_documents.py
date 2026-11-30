"""Contrôle d'un document de marché envoyé dans la discussion avec Nejah (bouton 📎).

Le fichier est lu en mémoire puis oublié (jamais écrit sur le disque) ; l'analyse est faite par règles,
sans moteur d'IA, et chaque contrôle est inscrit au journal d'audit (section XI du cahier des charges).
"""
from fastapi import APIRouter, File, HTTPException, UploadFile

from nejah.agent.audit import journaliser
from nejah.documents import en_markdown
from nejah.documents.analyse import MAX_BYTES, DocumentError, analyser, extraire_texte

router = APIRouter(prefix="/documents", tags=["Documents de marché"])


@router.post("/controler")
async def controler(fichier: UploadFile = File(...)):
    data = await fichier.read(MAX_BYTES + 1)
    nom = fichier.filename or "document"
    try:
        texte = extraire_texte(data, nom)
    except DocumentError as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        del data
    blocs, info = analyser(texte, nom)
    journaliser({"evenement": "controle_document", "fichier": nom, "type": info["type"], "alertes": info["alertes"]})
    return {"message": en_markdown(blocs), "type": info["type"], "alertes": info["alertes"], "manquantes": info["manquantes"]}
