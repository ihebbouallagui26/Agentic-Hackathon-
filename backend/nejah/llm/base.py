"""Interface commune des moteurs d'IA (Gemini, Ollama...).

Chaque moteur gère lui-même sa boucle d'appels d'outils dans son format natif.
Ajouter un moteur = écrire une classe qui respecte cette interface et la déclarer dans la configuration.
"""
from dataclasses import dataclass, field
from typing import Callable, Protocol

# Exécute un outil : (nom, arguments) -> résultat sérialisable
Executeur = Callable[[str, dict], dict]


@dataclass
class AppelOutil:
    nom: str
    arguments: dict
    resultat: dict


@dataclass
class ResultatMoteur:
    texte: str
    moteur: str
    appels: list[AppelOutil] = field(default_factory=list)


class MoteurIndisponible(Exception):
    """Le moteur n'a pas pu répondre (réseau, clé absente, quota...)."""


class Moteur(Protocol):
    nom: str
    local: bool  # True = les données ne quittent pas le serveur de l'AFI

    def repondre(self, consignes: str, historique: list[dict], message: str,
                 outils: list[dict], executer: Executeur) -> ResultatMoteur: ...


MAX_TOURS_OUTILS = 6
