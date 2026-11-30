"""Nejah parle les mêmes langues que Dalila, avec ses outils : détection, registre dialectal, vocabulaire."""
import pytest

from nejah.agent import langue
from nejah.agent.agent import Agent
from nejah.config import settings
from nejah.llm.base import ResultatMoteur
from nejah.registry import Registre

from .test_agent import audit_temporaire  # noqa: F401  (journal d'audit temporaire)


class MoteurQuiNote:
    nom, local = "externe", False

    def __init__(self):
        self.consignes: list[str] = []

    def repondre(self, consignes, historique, message, outils, executer):
        self.consignes.append(consignes)
        return ResultatMoteur(texte="باهي", moteur=self.nom, appels=[])


@pytest.mark.parametrize("texte, attendu", [
    ("شنوة الأوراق اللي لازمني باش نعمل صفقة", ("tn", "arab")),
    ("chnowa el khtaya mta3 el ta2khir 3la marché b 100 000 DT ?", ("tn", "latn")),
    ("aslema najeh", ("tn", "latn")),                     # salutation seule, sans le « 3 »
    ("واش راني نقدر نزيد avenant على الصفقة ؟", ("dz", "arab")),
    ("شني نبي نعرف قداه الضمان ؟", ("ly", "arab")),
    ("ما هي لجنة مراقبة الصفقات المختصة ؟", ("ar", "arab")),
    ("Quelle commission est compétente pour 350 000 DT ?", ("fr", "latn")),
    ("What is the threshold for a call for tenders?", ("en", "latn")),
    ("Wie hoch ist die Vertragsstrafe?", ("de", "latn")),
    ("Gecikme cezası ne kadar?", ("tr", "latn")),
])
def test_les_8_langues_de_dalila(texte, attendu):
    assert langue.detecter(texte) == attendu


def test_message_court_garde_la_langue_de_la_conversation():
    assert langue.detecter("ok", "tn", "latn") == ("tn", "latn")


def test_consigne_dialecte_reprend_le_registre_de_dalila_et_le_vocabulaire():
    c = langue.consigne("tn", "arab")
    assert "dialecte tunisien" in c and "lettres arabes" in c and "pas en arabe standard" in c
    assert "Tu es Nejah, un HOMME" in c and "jamais comme Dalila" in c and "كرّاس الشروط" in c and "خطايا التأخير" in c
    assert sum(1 for l in c.splitlines() if l.startswith("- ")) >= 25      # exemples de Dalila + glossaire
    lat = langue.consigne("tn", "latn")
    assert "arabizi" in lat and "kras echourout" in lat and "3 = ع" in lat
    assert "[[LECTURE]]" in lat and "[[LECTURE]]" not in c          # résumé parlé en lettres arabes seulement pour l'arabizi
    assert "algérien" in langue.consigne("dz", "latn") and "libyen" in langue.consigne("ly", "arab")
    assert "Deutsch" in langue.consigne("de") and "Türkçe" in langue.consigne("tr")
    assert langue.consigne(None) == ""


def test_exemples_sont_des_phrases_de_dalila_dans_le_bon_dialecte():
    for lang, script in (("tn", "arab"), ("tn", "latn"), ("dz", "latn"), ("ly", "arab")):
        ex = langue._exemples_dalila(lang, script)
        assert len(ex) >= 3 and all(len(x.split()) >= 6 and "Dalila" not in x for x in ex)


def test_agent_suit_la_langue_et_l_ecriture_de_chaque_message():
    m = MoteurQuiNote()
    agent = Agent(Registre.charger(settings.assistants_file), m, None)
    r = agent.repondre("قدّاش الخطايا متاع التأخير على صفقة ب 100 ألف دينار ؟", session_id=None, lang="ar")
    assert (r.langue, r.script) == ("tn", "arab") and "dialecte tunisien" in m.consignes[-1]
    r = agent.repondre("ok", session_id=r.session_id, lang="ar")
    assert r.langue == "tn" and "dialecte tunisien" in m.consignes[-1]
    r = agent.repondre("w kifech nrod el caution ? 3andi marché m3a fournisseur", session_id=r.session_id, lang="ar")
    assert (r.langue, r.script) == ("tn", "latn") and "arabizi" in m.consignes[-1]
    r = agent.repondre("Wie hoch ist die Vertragsstrafe bei 75 Tagen Verzug?", session_id=r.session_id, lang="fr")
    assert r.langue == "de" and "Deutsch" in m.consignes[-1]
