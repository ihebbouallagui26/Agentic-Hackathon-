"""Seconde lecture Gemini : seulement quand Azure doute du tounsi ; jamais bloquante ; jamais d'invention."""
import time

import pytest

from app.engines import speech

WAV = b"RIFF" + b"\x00" * 40 + b"\x00\x01" * 16000 * 2      # ~2 s d'audio


def _az(**par_lang):
    def rec(wav, lang):
        text, conf = par_lang.get(lang, ("", 0.0))
        return {"lang": lang, "locale": speech._cfg()["stt_locales"].get(lang, lang), "status": "Success" if text else "NoMatch",
                "text": text, "confidence": conf}
    return rec


@pytest.fixture
def moteur(monkeypatch):
    monkeypatch.setattr(speech, "azure_ready", lambda: True)
    monkeypatch.setattr(speech, "secret", lambda k: "cle-de-test")
    monkeypatch.setitem(speech._cfg(), "gemini_stt", True)
    speech._STT_PAUSE.update(jusqua=0.0, echecs=0)
    appels = []

    def gem(texte, lang="tn", delai=0.0):
        def f(wav):
            appels.append(1)
            time.sleep(delai)
            return {"text": texte, "lang": lang, "locale": "ar-TN"} if texte else None
        monkeypatch.setattr(speech, "_gemini_stt", f)
    return gem, appels


def test_azure_sur_de_lui_gemini_pas_attendu(moteur, monkeypatch):
    gem, _ = moteur
    gem("ne doit pas servir", delai=3)
    monkeypatch.setattr(speech, "_recognize", _az(tn=("يعيشك", 0.95), fr=("", 0), en=("Yaishoka", 0.1)))
    t0 = time.time()
    r = speech.transcribe(WAV, None, ["en", "tn", "fr"])
    assert r["text"] == "يعيشك" and r["engine"] == "azure" and time.time() - t0 < 1


def test_darja_melee_de_francais_lue_par_gemini(moteur, monkeypatch):
    gem, _ = moteur
    gem("نحب terrain في Sfax")
    monkeypatch.setattr(speech, "_recognize", _az(tn=("نحن teen facebooks", 0.55), fr=("Fox.", 0.44), en=("Nah butelin", 0.05)))
    r = speech.transcribe(WAV, None, ["en", "tn", "fr"])
    assert r["text"] == "نحب terrain في Sfax" and r["engine"] == "gemini" and r["lang"] == "tn"


def test_arabe_translittere_par_gemini_ecarte(moteur, monkeypatch):
    gem, _ = moteur
    gem("à salamatou najah, channouwa hiya lajnat mouraqabat as-safaqat?", lang="ar")
    monkeypatch.setattr(speech, "_recognize", _az(tn=("عسلامة نجاح، شنوة هي لجنة مراقبة الصفقات؟", 0.67)))
    r = speech.transcribe(WAV, None, ["tn"])
    assert r["engine"] == "azure" and r["text"].startswith("عسلامة")


def test_gemini_en_echec_azure_garde(moteur, monkeypatch):
    gem, _ = moteur
    gem("")
    monkeypatch.setattr(speech, "_recognize", _az(tn=("نحب نشر أرضا", 0.6)))
    r = speech.transcribe(WAV, None, ["tn"])
    assert r["text"] == "نحب نشر أرضا" and r["engine"] == "azure"


def test_gemini_trop_lent_azure_garde(moteur, monkeypatch):
    gem, _ = moteur
    gem("trop tard", delai=2)
    monkeypatch.setitem(speech._cfg(), "gemini_stt_timeout_s", 0.5)
    monkeypatch.setattr(speech, "_recognize", _az(tn=("نحب نشر أرضا", 0.6)))
    r = speech.transcribe(WAV, None, ["tn"])
    assert r["engine"] == "azure"


def test_langue_imposee_autre_que_tounsi_pas_de_gemini(moteur, monkeypatch):
    gem, appels = moteur
    gem("ne doit pas servir")
    monkeypatch.setattr(speech, "_recognize", _az(fr=("je cherche un terrain", 0.5)))
    r = speech.transcribe(WAV, "fr", None)
    assert r["text"] == "je cherche un terrain" and not appels


def test_silence_gemini_n_invente_rien(moteur, monkeypatch):
    gem, _ = moteur
    gem("phrase inventée")
    monkeypatch.setattr(speech, "_recognize", _az())
    r = speech.transcribe(WAV, None, ["en", "tn", "fr"])
    assert r["status"] == "silence" and not r["text"]


def test_texte_trop_long_pour_l_audio_ecarte(monkeypatch):
    import json

    class Rep:
        status_code = 200

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps({"texte": "كلام " * 200, "langue": "tn"})}]}}]}
    monkeypatch.setattr(speech, "secret", lambda k: "cle-de-test")
    monkeypatch.setattr(speech.httpx, "post", lambda *a, **k: Rep())
    speech._STT_PAUSE.update(jusqua=0.0, echecs=0)
    assert speech._gemini_stt(b"RIFF" + b"\x00" * 40 + b"\x00\x01" * 16000) is None     # 1 s d'audio, 1000 caractères
