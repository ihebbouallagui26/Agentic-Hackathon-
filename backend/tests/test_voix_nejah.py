"""Nejah parle avec une voix d'homme ; Dalila garde sa voix de femme ; aucune voix de l'un n'est rejouée pour l'autre."""
from fastapi.testclient import TestClient

from app.engines import speech


def test_profils_de_voix():
    f, h = speech._profil("femme"), speech._profil("homme")
    assert f["gemini_tts_voice"] == "Sulafat" and f["tts_voices"]["fr"] == "fr-FR-DeniseNeural"
    assert h["gemini_tts_voice"] == "Charon"
    assert h["tts_voices"]["fr"] == "fr-FR-HenriNeural" and h["tts_voices"]["tn"] == "ar-TN-HediNeural" and h["tts_voices"]["en"] == "en-US-GuyNeural"
    assert "male" in h["gemini_tts_style"]["tn"] and "female" not in h["gemini_tts_style"]["tn"]
    assert speech._profil("inconnue") is speech._cfg()          # valeur inattendue : voix de Dalila


def test_route_tts_transmet_la_voix(monkeypatch):
    from app.main import app
    vu = []
    monkeypatch.setattr(speech, "synthesize", lambda text, lang, voix="femme": vu.append(voix) or (b"ID3", "audio/mpeg"))
    c = TestClient(app)
    c.post("/api/voix/tts", json={"text": "Bonjour", "lang": "fr", "voix": "homme"})
    c.post("/api/voix/tts", json={"text": "Bonjour", "lang": "fr"})
    c.post("/api/voix/tts", json={"text": "Bonjour", "lang": "fr", "voix": "robot"})
    assert vu == ["homme", "femme", "femme"]


def test_cache_separe_par_voix(monkeypatch, tmp_path):
    lus = []
    monkeypatch.setattr(speech, "_azure_tts", lambda text, lang, c=None: lus.append(c["tts_voices"][lang]) or b"ID3" + c["tts_voices"][lang].encode())
    monkeypatch.setattr("app.config.data_path", lambda rel: tmp_path / rel)
    (tmp_path / "data/cache/tts").mkdir(parents=True)
    a = speech.synthesize("Phrase de test unique 42", "fr", "femme")[0]
    b = speech.synthesize("Phrase de test unique 42", "fr", "homme")[0]
    assert a != b and lus == ["fr-FR-DeniseNeural", "fr-FR-HenriNeural"]
