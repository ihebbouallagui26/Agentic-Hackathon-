"""Orchestration de Nejah : choix du moteur, appel des outils, repli en cas de panne, journalisation."""
from dataclasses import asdict, dataclass, field

from nejah.agent import langue as langues, outils, suggestions
from nejah.agent.audit import journaliser
from nejah.agent.confidentialite import est_confidentiel
from nejah.agent.consignes import construire_consignes
from nejah.agent.memoire import Memoire
from nejah.llm.base import Moteur, MoteurIndisponible
from nejah.registry import Registre

MESSAGE_SECOURS = {
    "fr": "Le service d'IA est momentanément indisponible. Vous pouvez utiliser directement les calculateurs "
          "(procédure, délais, pénalités, avancement) ou réessayer dans quelques instants.",
    "ar": "خدمة الذكاء الاصطناعي غير متوفرة مؤقتا. يمكنكم استعمال الحاسبات مباشرة (الإجراءات، الآجال، غرامات التأخير، "
          "نسبة التقدم) أو إعادة المحاولة بعد لحظات.",
    "en": "The AI service is temporarily unavailable. You can use the calculators directly "
          "(procedure, deadlines, penalties, progress) or try again shortly.",
    "de": "Der KI-Dienst ist vorübergehend nicht verfügbar. Sie können die Rechner direkt nutzen "
          "(Verfahren, Fristen, Vertragsstrafen, Fortschritt) oder es gleich noch einmal versuchen.",
    "tr": "Yapay zekâ hizmeti geçici olarak kullanılamıyor. Hesaplayıcıları doğrudan kullanabilir "
          "(usul, süreler, gecikme cezaları, ilerleme) veya birazdan tekrar deneyebilirsiniz.",
    "tn": "خدمة الذكاء الاصطناعي موش متوفّرة توّا. تنجم تستعمل الحاسبات مباشرة (الإجراءات، الآجال، خطايا التأخير، "
          "التقدّم) ولا عاود بعد شوية.",
    "tn_l": "El service mta3 el IA mouch disponible taw. Tnajjem testa3mel les calculateurs direct (procédure, délais, "
            "khtaya, avancement) walla 3awed ba3d chwaya.",
    "dz": "خدمة الذكاء الاصطناعي ماشي متوفرة دروك. تقدر تستعمل الحاسبات مباشرة (الإجراءات، الآجال، غرامات التأخير، "
          "التقدم) ولا عاود من بعد.",
    "ly": "خدمة الذكاء الاصطناعي مش متوفرة توا. تقدر تستعمل الحاسبات مباشرة (الإجراءات، الآجال، غرامات التأخير، "
          "التقدم) ولا عاود بعد شوية.",
}


@dataclass
class ReponseAgent:
    session_id: str
    message: str
    assistant: str | None
    moteur: str
    confidentiel: bool
    outils: list[dict] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    langue: str | None = None
    script: str | None = None
    lecture_ia: str = ""


class Agent:
    def __init__(self, registre: Registre, moteur_externe: Moteur | None, moteur_local: Moteur | None):
        self.registre = registre
        self.externe = moteur_externe
        self.local = moteur_local
        self.memoire = Memoire()

    def _moteurs(self, confidentiel: bool) -> list[Moteur]:
        """Confidentiel : moteur local uniquement. Sinon : externe puis local en secours."""
        candidats = [self.local] if confidentiel else [self.externe, self.local]
        return [m for m in candidats if m is not None and (m.local or not confidentiel)]

    def repondre(self, message: str, session_id: str | None = None, lang: str = "fr",
                 confidentiel_force: bool = False) -> ReponseAgent:
        session = self.memoire.obtenir(session_id)
        if confidentiel_force or est_confidentiel(message):
            session.confidentielle = True

        assistant = self.registre.aiguiller(message)
        consignes = construire_consignes(self.registre.nom_agent, [a.nom for a in self.registre.assistants])
        # langue de ce message (derja comprise) : le modèle répond sinon en arabe standard à un message en tunisien
        session.langue, session.script = langues.detecter(message, session.langue, session.script)
        consignes += langues.consigne(session.langue, session.script)

        resultat, erreurs = None, []
        for moteur in self._moteurs(session.confidentielle):
            try:
                resultat = moteur.repondre(consignes, session.historique, message, outils.declarations(), outils.executer)
                break
            except MoteurIndisponible as e:
                erreurs.append(f"{moteur.nom}: {e}")

        if resultat is None or not resultat.texte:
            l_secours = session.langue or lang
            if l_secours == "tn" and session.script == "latn":
                l_secours = "tn_l"
            texte = MESSAGE_SECOURS.get(l_secours, MESSAGE_SECOURS["fr"])
            nom_moteur, appels, proposees, lecture_ia = "aucun", [], [], ""
        else:
            brut, lecture_ia = suggestions.extraire_lecture(resultat.texte)
            texte, proposees = suggestions.extraire(brut)
            nom_moteur, appels = resultat.moteur, [asdict(a) for a in resultat.appels]
            if not proposees:
                proposees = suggestions.apres_outils([a["nom"] for a in appels], session.langue or lang)
            session.ajouter(message, texte)

        journaliser({"session": session.id, "question": message, "confidentiel": session.confidentielle,
                     "moteur": nom_moteur, "outils": appels, "erreurs": erreurs, "reponse": texte})
        return ReponseAgent(session_id=session.id, message=texte, assistant=assistant.id if assistant else None,
                            moteur=nom_moteur, confidentiel=session.confidentielle, outils=appels,
                            suggestions=proposees, langue=session.langue, script=session.script,
                            lecture_ia=lecture_ia)
