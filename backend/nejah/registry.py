"""Registre des assistants, chargé depuis config/assistants.yaml.

Ajouter un assistant ne demande aucune modification du code : il suffit
d'ajouter une entrée dans le fichier YAML.
"""
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml


def _normaliser(texte: str) -> str:
    """Minuscules sans accents latins, pour comparer les mots-clés (l'arabe est conservé)."""
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c))


@dataclass
class Assistant:
    id: str
    nom: str
    description: str
    mots_cles: list[str] = field(default_factory=list)
    outils: list[str] = field(default_factory=list)
    actif: bool = True

    def score(self, question: str) -> int:
        q = _normaliser(question)
        return sum(1 for m in self.mots_cles if _normaliser(m) in q)


@dataclass
class Registre:
    nom_agent: str
    role: str
    refus: dict[str, str]
    assistants: list[Assistant]

    @classmethod
    def charger(cls, chemin: Path) -> "Registre":
        donnees = yaml.safe_load(chemin.read_text(encoding="utf-8"))
        agent = donnees["agent"]
        return cls(
            nom_agent=agent["nom"],
            role=agent["role"].strip(),
            refus=agent["perimetre_refus"],
            assistants=[Assistant(**a) for a in donnees["assistants"] if a.get("actif", True)],
        )

    def aiguiller(self, question: str) -> Assistant | None:
        """Choisit l'assistant le plus pertinent ; None si la question sort du périmètre.

        Aiguillage provisoire par mots-clés : il sera remplacé par la compréhension
        sémantique (embeddings bge-m3) à une étape suivante.
        """
        scores = [(a.score(question), a) for a in self.assistants]
        meilleur_score, meilleur = max(scores, key=lambda s: s[0], default=(0, None))
        return meilleur if meilleur_score > 0 else None
