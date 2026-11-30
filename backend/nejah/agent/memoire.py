"""Mémoire de conversation (en mémoire vive pour l'instant ; sera persistée en base à l'étape suivante)."""
import uuid
from dataclasses import dataclass, field
from threading import Lock

MAX_MESSAGES = 20


@dataclass
class Session:
    id: str
    historique: list[dict] = field(default_factory=list)
    confidentielle: bool = False
    langue: str | None = None          # dernière langue détectée (8 langues de Dalila)
    script: str | None = None          # écriture : arab ou latn (arabizi)

    def ajouter(self, question: str, reponse: str) -> None:
        self.historique += [{"role": "user", "content": question}, {"role": "assistant", "content": reponse}]
        self.historique = self.historique[-MAX_MESSAGES:]


class Memoire:
    def __init__(self):
        self._sessions: dict[str, Session] = {}
        self._verrou = Lock()

    def obtenir(self, session_id: str | None) -> Session:
        with self._verrou:
            if session_id and session_id in self._sessions:
                return self._sessions[session_id]
            s = Session(id=str(uuid.uuid4()))
            self._sessions[s.id] = s
            return s
