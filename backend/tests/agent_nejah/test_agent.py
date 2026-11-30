"""Tests de l'agent avec de faux moteurs : aucun appel réseau, comportement déterministe."""
import pytest

from nejah.agent import audit
from nejah.agent.agent import Agent
from nejah.agent.confidentialite import est_confidentiel
from nejah.agent.outils import declarations, executer
from nejah.config import settings
from nejah.llm.base import AppelOutil, MoteurIndisponible, ResultatMoteur
from nejah.registry import Registre


class FauxMoteur:
    def __init__(self, nom, local, panne=False, outil=None):
        self.nom, self.local, self.panne, self.outil = nom, local, panne, outil
        self.recus: list[str] = []

    def repondre(self, consignes, historique, message, outils, executer):
        self.recus.append(message)
        if self.panne:
            raise MoteurIndisponible("panne simulée")
        appels = []
        if self.outil:
            nom, args = self.outil
            appels.append(AppelOutil(nom, args, executer(nom, args)))
        return ResultatMoteur(texte=f"réponse de {self.nom} (historique {len(historique)})", moteur=self.nom, appels=appels)


@pytest.fixture(autouse=True)
def audit_temporaire(tmp_path, monkeypatch):
    fichier = tmp_path / "audit.jsonl"
    monkeypatch.setattr(audit, "FICHIER", fichier)
    original = audit.journaliser
    monkeypatch.setattr("nejah.agent.agent.journaliser", lambda e: original(e, fichier))
    return fichier


def faire_agent(**kwargs):
    externe = FauxMoteur("externe", local=False, **kwargs.get("externe", {}))
    local = FauxMoteur("local", local=True, **kwargs.get("local", {}))
    return Agent(Registre.charger(settings.assistants_file), externe, local), externe, local


def test_question_normale_va_au_moteur_externe():
    agent, externe, local = faire_agent()
    r = agent.repondre("L'AFI souhaite acquérir 50 ordinateurs.")
    assert r.moteur == "externe" and not r.confidentiel
    assert local.recus == []


def test_contenu_confidentiel_ne_part_jamais_a_l_exterieur():
    agent, externe, local = faire_agent()
    r = agent.repondre("Compare les offres financières des soumissionnaires A et B.")
    assert r.confidentiel and r.moteur == "local"
    assert externe.recus == []


def test_session_confidentielle_le_reste():
    agent, externe, local = faire_agent()
    r1 = agent.repondre("Voici le rapport d'évaluation du lot 2.")
    r2 = agent.repondre("Résume-le.", session_id=r1.session_id)
    assert r2.confidentiel and externe.recus == []


def test_panne_externe_bascule_sur_local():
    agent, _, _ = faire_agent(externe={"panne": True})
    assert agent.repondre("Quels sont les délais de l'article 104 ?").moteur == "local"


def test_panne_totale_message_de_secours_sans_erreur_brute():
    agent, _, _ = faire_agent(externe={"panne": True}, local={"panne": True})
    r = agent.repondre("Quels sont les délais de l'article 104 ?")
    assert r.moteur == "aucun"
    assert "indisponible" in r.message and "panne" not in r.message


def test_confidentiel_en_panne_locale_ne_bascule_pas_vers_l_externe():
    agent, externe, _ = faire_agent(local={"panne": True})
    r = agent.repondre("Classement des offres : voici les prix proposés.")
    assert r.moteur == "aucun" and externe.recus == []


def test_memoire_de_conversation():
    agent, _, _ = faire_agent()
    r1 = agent.repondre("Marché de travaux à Sousse.")
    r2 = agent.repondre("Et concernant ce même marché, quelles sont les prochaines étapes ?", session_id=r1.session_id)
    assert "historique 2" in r2.message


def test_outil_appele_et_journalise(audit_temporaire):
    agent, _, _ = faire_agent(externe={"outil": ("analyser_avancement", {"avancement_pct": 40, "delai_ecoule_pct": 65})})
    r = agent.repondre("Le marché est réalisé à 40 % pour 65 % du délai.")
    assert r.outils[0]["resultat"]["niveau"] == "critique"
    assert "analyser_avancement" in audit_temporaire.read_text(encoding="utf-8")


def test_executeur_renvoie_les_erreurs_comme_donnees():
    assert "erreur" in executer("verifier_procedure", {"categorie": "voitures", "montant_ttc": 10})
    assert "erreur" in executer("outil_inexistant", {})
    assert "erreur" in executer("calculer_echeance", {"delai_id": "rapport_evaluation_interne", "date_declencheur": "2026-01-01"})


def test_declarations_outils_valides():
    noms = {d["name"] for d in declarations()}
    assert {"verifier_procedure", "calculer_echeance", "calculer_penalites", "analyser_avancement"} <= noms


@pytest.mark.parametrize("texte,attendu", [
    ("Aide-moi à préparer le marché de 50 ordinateurs", False),
    ("Quels sont les seuils de l'article 50 ?", False),
    ("Voici l'offre financière de la société X", True),
    ("تقرير التقييم جاهز", True),
    ("Le gérant a la CIN 09876543", True),
    ("Appelez le 98 123 456", True),
])
def test_detection_confidentialite(texte, attendu):
    assert est_confidentiel(texte) is attendu


# --- Étapes suivantes et recommandations ---
from nejah.agent import suggestions  # noqa: E402


def test_extraction_du_bloc_de_suggestions():
    texte = "Voici la réponse.\n\n[[SUGGESTIONS]]\n- Prépare le courrier.\n- 2. Calcule les délais.\n- Prépare le courrier."
    corps, s = suggestions.extraire(texte)
    assert corps == "Voici la réponse."
    assert s == ["Prépare le courrier.", "2. Calcule les délais."]   # dédoublonné, un seul préfixe retiré


def test_suggestions_sans_marqueur():
    assert suggestions.extraire("Réponse simple.") == ("Réponse simple.", [])


def test_repli_selon_outil_et_langue():
    assert suggestions.apres_outils(["verifier_procedure"], "ar")[0].startswith("ما هي")
    assert suggestions.apres_outils(["outil_inconnu"], "fr") == []


def test_agent_renvoie_les_suggestions_du_moteur():
    class MoteurSuggestions(FauxMoteur):
        def repondre(self, *a, **k):
            r = super().repondre(*a, **k)
            r.texte += "\n[[SUGGESTIONS]]\n- Étape A\n- Étape B"
            return r
    agent = Agent(Registre.charger(settings.assistants_file), MoteurSuggestions("externe", local=False), None)
    r = agent.repondre("Quels délais pour l'article 104 ?")
    assert r.suggestions == ["Étape A", "Étape B"]
    assert "[[SUGGESTIONS]]" not in r.message
    assert "[[SUGGESTIONS]]" not in agent.memoire.obtenir(r.session_id).historique[-1]["content"]


def test_agent_repli_si_le_moteur_ne_propose_rien():
    agent, _, _ = faire_agent(externe={"outil": ("analyser_avancement", {"avancement_pct": 40, "delai_ecoule_pct": 65})})
    r = agent.repondre("Analyse 40 % / 65 %.")
    assert len(r.suggestions) == 3


def test_recommandation_attachee_a_une_alerte():
    r = suggestions.recommandation("validite_expiree", "01/2025")
    assert "prorogation" in r["recommandation"] and "01/2025" in r["question_suivante"]
    assert suggestions.recommandation("code_inconnu", "X") == {}
