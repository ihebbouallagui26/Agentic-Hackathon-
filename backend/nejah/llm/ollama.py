"""Moteur local Ollama : les données ne quittent pas la machine. Utilisé pour tout contenu confidentiel."""
import json

import httpx

from nejah.llm.base import MAX_TOURS_OUTILS, AppelOutil, Executeur, MoteurIndisponible, ResultatMoteur


def sans_raisonnement(texte: str) -> str:
    """Retire le raisonnement interne de certains modèles (balises <think>...</think>)."""
    if "</think>" in texte:
        texte = texte.rsplit("</think>", 1)[1]
    return texte.replace("<think>", "").strip()


class MoteurOllama:
    local = True

    def __init__(self, url: str, modele: str, delai_s: float = 180.0):
        self.nom = f"ollama:{modele}"
        self._url, self._modele, self._delai = url.rstrip("/"), modele, delai_s

    def repondre(self, consignes, historique, message, outils, executer: Executeur) -> ResultatMoteur:
        messages = [{"role": "system", "content": consignes}, *historique, {"role": "user", "content": message}]
        declarations = [{"type": "function", "function": o} for o in outils]

        appels: list[AppelOutil] = []
        for _ in range(MAX_TOURS_OUTILS):
            try:
                r = httpx.post(f"{self._url}/api/chat", timeout=self._delai, json={
                    "model": self._modele, "messages": messages, "tools": declarations,
                    "stream": False, "think": False, "options": {"temperature": 0.2},
                })
            except httpx.HTTPError as e:
                raise MoteurIndisponible(f"Ollama injoignable : {type(e).__name__}")
            if r.status_code != 200:
                raise MoteurIndisponible(f"Ollama a répondu {r.status_code}")

            msg = r.json().get("message", {})
            demandes = msg.get("tool_calls") or []
            if not demandes:
                return ResultatMoteur(texte=sans_raisonnement(msg.get("content") or ""), moteur=self.nom, appels=appels)

            messages.append(msg)
            for d in demandes:
                nom = d["function"]["name"]
                args = d["function"].get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args or "{}")
                resultat = executer(nom, args)
                appels.append(AppelOutil(nom, args, resultat))
                messages.append({"role": "tool", "tool_name": nom, "content": json.dumps(resultat, ensure_ascii=False)})
        raise MoteurIndisponible("Trop d'appels d'outils successifs")
