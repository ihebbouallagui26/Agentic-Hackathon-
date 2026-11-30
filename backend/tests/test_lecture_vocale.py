"""Lecture vocale : une seule langue par réponse, réponses longues raccourcies avec renvoi à l'écran."""
import uuid

from app.agent.agent import LECTURE_MAX, _part_arabe, agent, speech_court
from app.engines import speech
from app.lang.i18n import t

LONG_FR = "\n".join(f"Zone industrielle numéro {i} : 120 dinars le mètre carré, 3 lots disponibles, proche de l'autoroute." for i in range(1, 10))


def test_reponse_courte_lue_en_entier():
    assert speech_court("Bonjour.\nComment puis-je vous aider ?", "fr") == "Bonjour.\nComment puis-je vous aider ?"


def test_reponse_longue_renvoie_a_l_ecran_et_propose_son_aide():
    s = speech_court("Voici les zones :\n" + LONG_FR, "fr")
    assert len(s) < LECTURE_MAX + 160
    assert s.endswith(t("speech_more", "fr") + "\n" + t("speech_guide", "fr"))
    assert "numéro 9" not in s


def test_reponse_longue_garde_sa_propre_question():
    s = speech_court("Voici les zones :\n" + LONG_FR + "\nDans quelle région voulez-vous investir ?", "fr")
    assert s.endswith(t("speech_more", "fr") + "\nDans quelle région voulez-vous investir ?")
    assert t("speech_guide", "fr") not in s


def test_une_seule_longue_phrase_est_coupee_proprement():
    s = speech_court("mot " * 200, "fr")
    premiere = s.split("\n")[0]
    assert premiere.endswith("…") and len(premiere) <= LECTURE_MAX + 1


def test_pas_de_changement_de_langue_dans_la_voix():
    # réponse en tounsi suivie du contact en français : la voix tunisienne ne lit pas le français
    texte = "تنجم تتصل بالوكالة العقارية الصناعية.\nContact AFI : 9 et 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère"
    s = speech_court(texte, "tn")
    assert "Contact" not in s and all(_part_arabe(l) >= 0.4 for l in s.split("\n"))
    # et l'inverse : la voix française ne lit pas une ligne en arabe
    assert "الوكالة" not in speech_court("Voici l'adresse.\nالوكالة العقارية الصناعية", "fr")


def test_phrases_de_fin_dans_toutes_les_langues():
    for v in ("fr", "en", "ar", "de", "tr", "tn", "dz", "ly"):
        s = speech_court("\n".join([LONG_FR] * 2) if v not in ("ar", "tn", "dz", "ly") else "\n".join(["منطقة صناعية فيها برشا قطع متوفرة بسوم مناسب قريبة من الطريق السيارة"] * 12), v)
        assert t("speech_more", v) in s and t("speech_guide", v) in s, v


def test_reponse_de_dalila_lue_dans_sa_langue():
    for q, rtl in [("Quels sont les avantages pour investir dans une zone de développement régional ?", False),
                   ("ما هي الحوافز المتاحة للاستثمار في المناطق الصناعية؟", True)]:
        r = agent().handle(q, "t-" + uuid.uuid4().hex[:6], voice=True)
        lignes = r["speech_text"].split("\n")
        assert all((_part_arabe(l) >= 0.4) == rtl for l in lignes), lignes


def test_gemini_en_panne_une_seule_voix(monkeypatch):
    appels = []
    monkeypatch.setattr(speech, "_gemini_tts_appel", lambda text, lang, c=None: appels.append(text))
    monkeypatch.setitem(speech._GEMINI_PAUSE, "jusqua", 0.0)
    assert speech._gemini_tts("ligne 1", "tn") is None
    assert speech._gemini_tts("ligne 2", "tn") is None      # pas de nouvel essai : toute la réponse passe par Azure
    assert appels == ["ligne 1"]
