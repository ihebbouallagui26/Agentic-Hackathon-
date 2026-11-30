"""Moteur Gemini de Nejah : un modèle saturé ou trop lent passe la main au suivant (comme Dalila)."""
import httpx
import pytest

from nejah.llm import gemini
from nejah.llm.base import MoteurIndisponible

OK = {"candidates": [{"content": {"parts": [{"text": "Aslema, ana Nejah."}]}}]}


class Rep:
    def __init__(self, code, corps=None):
        self.status_code, self._corps = code, corps or {}

    def json(self):
        return self._corps


def _faux_reseau(monkeypatch, comportements):
    vus = []

    def post(url, **k):
        modele = url.split("/models/")[1].split(":")[0]
        vus.append(modele)
        c = comportements[modele]
        if isinstance(c, Exception):
            raise c
        return Rep(c, OK if c == 200 else None)
    monkeypatch.setattr(gemini.httpx, "post", post)
    return vus


def _moteur():
    return gemini.MoteurGemini("cle", "principal", delai_s=1, secours=["secours"])


def test_modele_sature_le_suivant_repond(monkeypatch):
    vus = _faux_reseau(monkeypatch, {"principal": 503, "secours": 200})
    m = _moteur()
    r = m.repondre("consignes", [], "aslema najeh", [], lambda n, a: {})
    assert r.texte == "Aslema, ana Nejah." and r.moteur == "gemini:secours" and vus == ["principal", "secours"]
    # le modèle qui a répondu passe en tête : l'appel suivant ne réattend pas le modèle saturé
    m.repondre("consignes", [], "chnowa el khtaya ?", [], lambda n, a: {})
    assert vus[-1] == "secours" and len(vus) == 3


def test_modele_trop_lent_le_suivant_repond(monkeypatch):
    _faux_reseau(monkeypatch, {"principal": httpx.ReadTimeout("lent"), "secours": 200})
    assert _moteur().repondre("c", [], "aslema", [], lambda n, a: {}).moteur == "gemini:secours"


def test_tous_indisponibles_erreur_claire(monkeypatch):
    _faux_reseau(monkeypatch, {"principal": 503, "secours": httpx.ReadTimeout("lent")})
    with pytest.raises(MoteurIndisponible, match="principal a répondu 503 ; secours injoignable"):
        _moteur().repondre("c", [], "aslema", [], lambda n, a: {})


def test_erreur_de_requete_pas_de_relais(monkeypatch):
    vus = _faux_reseau(monkeypatch, {"principal": 400, "secours": 200})
    with pytest.raises(MoteurIndisponible, match="400"):
        _moteur().repondre("c", [], "aslema", [], lambda n, a: {})
    assert vus == ["principal"]
