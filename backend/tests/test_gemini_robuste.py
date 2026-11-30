"""Appels Gemini : réponse tronquée refusée, saturation retentée, secours, suivi (sans réseau)."""
import httpx
import pytest

from app.engines import llm as L


class FakeResp:
    def __init__(self, status, finish="STOP", text="bonjour"):
        self.status_code, self._finish, self._text = status, finish, text

    def json(self):
        return {"candidates": [{"finishReason": self._finish, "content": {"parts": [{"text": self._text}]}}]}


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setattr(L, "secret", lambda name: "cle-de-test")
    e = L.LLM()
    e.provider, e.models, e.timeout = "gemini", ["principal", "secours"], 20
    L._stats.clear()
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    return e


def _script(monkeypatch, responses):
    calls = []

    class C:
        def post(self, url, json=None, headers=None, timeout=None):
            model = url.split("/models/")[1].split(":")[0]
            calls.append((model, json["generationConfig"]["maxOutputTokens"]))
            r = responses.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
    monkeypatch.setattr(L, "_http", lambda: C())
    return calls


def test_reponse_tronquee_redemandee_avec_plus_de_place(engine, monkeypatch):
    calls = _script(monkeypatch, [FakeResp(200, "MAX_TOKENS", "phrase coup"), FakeResp(200, "STOP", "phrase complète")])
    assert engine.generate("x", max_tokens=300) == "phrase complète"
    assert calls == [("principal", 300), ("principal", 600)]


def test_saturation_retentee_puis_secours(engine, monkeypatch):
    calls = _script(monkeypatch, [FakeResp(503), FakeResp(503), FakeResp(200, "STOP", "ok du secours")])
    assert engine.generate("x") == "ok du secours"
    assert [c[0] for c in calls] == ["principal", "principal", "secours"]
    st = L.stats()
    assert st["principal"]["echecs"] == {"saturé": 2} and st["secours"]["reussis"] == 1


def test_delai_depasse_et_refus_de_securite(engine, monkeypatch):
    _script(monkeypatch, [httpx.ReadTimeout("lent"), httpx.ReadTimeout("lent"), FakeResp(200, "SAFETY", "")])
    assert engine.generate("x") is None
    assert "refus" in engine.last_error
