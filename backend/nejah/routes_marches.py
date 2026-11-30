"""Points d'accès des marchés : tableau de bord DG, marchés critiques, recherche, fiche."""
from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from nejah.donnees import analyse

router = APIRouter(prefix="/marches", tags=["Marchés de l'AFI"])


def _executer(fonction, *args, **kwargs):
    try:
        return fonction(*args, **kwargs)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Base des marchés inaccessible.")


@router.get("/tableau-de-bord")
def tableau_de_bord():
    return _executer(analyse.tableau_de_bord)


@router.get("/critiques")
def critiques(limite: int = 10):
    return _executer(analyse.marches_critiques, limite)


@router.get("")
def rechercher(texte: str | None = None, phase: str | None = None, mode: str | None = None):
    return _executer(analyse.rechercher_marches, texte, phase, mode)


@router.get("/fiche")
def fiche(reference: str):
    return _executer(analyse.detail_marche, reference)
