"""Points d'accès HTTP du moteur de règles (utilisés par l'agent et par l'interface)."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from nejah.regles.avancement import ResultatAvancement, analyser_avancement
from nejah.regles.delais import Echeance, calculer_echeance, lister_delais
from nejah.regles.penalites import ResultatPenalites, calculer_penalites
from nejah.regles.seuils import ResultatProcedure, verifier_procedure

router = APIRouter(prefix="/regles", tags=["Moteur de règles (décret 2014-1039)"])


def _executer(fonction, *args, **kwargs):
    try:
        return fonction(*args, **kwargs)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


class DemandeProcedure(BaseModel):
    categorie: str = Field(..., examples=["fournitures_informatique"])
    montant_ttc: Decimal = Field(..., gt=0, examples=[150000])


class DemandeEcheance(BaseModel):
    delai_id: str = Field(..., examples=["avis_commission_controle"])
    date_declencheur: date
    aujourd_hui: date | None = None


class DemandePenalites(BaseModel):
    montant_ht: Decimal = Field(..., gt=0)
    montant_final_ht: Decimal = Field(..., gt=0)
    taux: str = Field(..., examples=["1/1000"])
    jours_retard: int = Field(..., ge=0)
    jours_suspension: int = Field(0, ge=0)


class DemandeAvancement(BaseModel):
    avancement_pct: float = Field(..., ge=0, le=100, examples=[40])
    delai_ecoule_pct: float = Field(..., ge=0, le=200, examples=[65])
    duree_contractuelle_jours: int | None = Field(None, gt=0, examples=[360])


@router.post("/procedure", response_model=ResultatProcedure)
def procedure(d: DemandeProcedure):
    return _executer(verifier_procedure, d.categorie, d.montant_ttc)


@router.get("/delais")
def delais():
    return lister_delais()


@router.post("/echeance", response_model=Echeance)
def echeance(d: DemandeEcheance):
    return _executer(calculer_echeance, d.delai_id, d.date_declencheur, d.aujourd_hui)


@router.post("/penalites", response_model=ResultatPenalites)
def penalites(d: DemandePenalites):
    return _executer(calculer_penalites, d.montant_ht, d.montant_final_ht, d.taux, d.jours_retard, d.jours_suspension)


@router.post("/avancement", response_model=ResultatAvancement)
def avancement(d: DemandeAvancement):
    return _executer(analyser_avancement, d.avancement_pct, d.delai_ecoule_pct, d.duree_contractuelle_jours)
