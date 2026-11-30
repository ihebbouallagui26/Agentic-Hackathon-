"""Choix de la langue reconnue (dictée) : cas réels relevés dans les journaux, sans appel à Azure."""
from app.engines import speech


def _faux_azure(monkeypatch, resultats: dict):
    monkeypatch.setattr(speech, "azure_ready", lambda: True)
    locales = {"tn": "ar-TN", "fr": "fr-FR", "en": "en-US", "ar": "ar-SA"}

    def reco(wav, lang):
        texte, conf = resultats[lang]
        return {"lang": lang, "locale": locales[lang], "status": "Success", "text": texte, "confidence": conf}
    monkeypatch.setattr(speech, "_recognize", reco)


def test_tounsi_l_emporte_sur_un_anglais_absurde(monkeypatch):
    # journal réel : ar-TN 0.76, en-US 0.47 → l'anglais était choisi
    _faux_azure(monkeypatch, {
        "tn": ("نحب نعرف قداش سوم terrain في صفاقس", 0.76),
        "en": ("Nabonari for Kadesha Suman terrain in Sfax", 0.47),
        "fr": ("", 0.0),
    })
    r = speech.transcribe(b"", None, ["en", "tn", "fr"])
    assert r["locale"] == "ar-TN" and r["status"] == "ok"


def test_le_francais_bien_reconnu_reste_choisi(monkeypatch):
    # journal réel : fr-FR 0.89 face à ar-TN 0.58 (une phrase en français)
    _faux_azure(monkeypatch, {
        "tn": ("كال إي لو بري دو ماتر كاري", 0.58),
        "en": ("Kelly le pre do meter carry", 0.05),
        "fr": ("Quel est le prix du mètre carré à Enfidha ?", 0.89),
    })
    assert speech.transcribe(b"", None, ["en", "tn", "fr"])["locale"] == "fr-FR"


def test_tout_est_incertain_on_ne_devine_pas(monkeypatch):
    # journal réel : en 0.10, ar-TN 0.0, fr 0.14 → un texte français absurde était envoyé à Dalila
    _faux_azure(monkeypatch, {
        "tn": ("", 0.0),
        "en": ("Nah bunny", 0.10),
        "fr": ("Ah salem nabon", 0.14),
    })
    r = speech.transcribe(b"", None, ["en", "tn", "fr"])
    assert r["text"] == "" and r["status"] == "non_compris"


def test_l_anglais_bien_reconnu_reste_choisi(monkeypatch):
    _faux_azure(monkeypatch, {
        "tn": ("وات إيز ذا برايس", 0.55),
        "en": ("What is the price per square meter in Sousse?", 0.91),
        "fr": ("Ouate is ze praïce", 0.2),
    })
    assert speech.transcribe(b"", None, ["en", "tn", "fr"])["locale"] == "en-US"
