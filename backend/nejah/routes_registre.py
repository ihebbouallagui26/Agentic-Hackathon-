"""Registre des marchés (Espace AFI) : liste complète, saisie, mise à jour de l'avancement, suppression."""
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

from nejah.donnees import registre

router = APIRouter(prefix="/registre", tags=["Registre des marchés"])


class SaisieMarche(BaseModel):
    reference: str | None = Field(default=None, max_length=80)
    objet: str | None = Field(default=None, max_length=1000)
    nature: str | None = Field(default=None, pattern=r"^(travaux|fournitures|services|etudes)$")
    titulaire: str | None = Field(default=None, max_length=200)
    montant: float | None = Field(default=None, ge=0, le=1e12)
    date_commencement: date | None = None
    duree_j: int | None = Field(default=None, gt=0, le=10000)
    physique: float | None = Field(default=None, ge=0, le=100)
    financier: float | None = Field(default=None, ge=0, le=100)
    statut: str | None = Field(default=None, pattern=r"^(en_cours|arrete|reception_provisoire)$")
    situation: str | None = Field(default=None, max_length=1000)


def _executer(f, *a):
    try:
        return f(*a)
    except registre.SaisieInvalide as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Base des marchés inaccessible.")


def _donnees(b: SaisieMarche) -> dict:
    d = b.model_dump(exclude_unset=True)
    if d.get("date_commencement"):
        d["date_commencement"] = d["date_commencement"].isoformat()
    return d


@router.get("")
def lister():
    return _executer(lambda: {"marches": registre.lister(), "synthese": registre.synthese(),
                              "natures": registre.NATURES, "statuts": registre.STATUTS})


@router.post("")
def creer(b: SaisieMarche):
    return {"marche": _executer(registre.creer, _donnees(b))}


@router.post("/{mid}")
def modifier(mid: int, b: SaisieMarche):
    return {"marche": _executer(registre.modifier, mid, _donnees(b))}


@router.post("/{mid}/supprimer")
def supprimer(mid: int):
    _executer(registre.supprimer, mid)
    return {"ok": True}
