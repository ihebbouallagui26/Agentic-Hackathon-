"""Moteur Gemini (API REST). Réservé aux données NON confidentielles.

La clé est transmise dans l'en-tête x-goog-api-key, jamais dans l'URL (pas de fuite dans les journaux).
"""
import copy

import httpx

from nejah.llm.base import MAX_TOURS_OUTILS, AppelOutil, Executeur, MoteurIndisponible, ResultatMoteur

URL = "https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"


def _schema_gemini(schema: dict) -> dict:
    """Convertit un schéma JSON en schéma Gemini (types en majuscules, champs non pris en charge retirés)."""
    s = copy.deepcopy(schema)
    s.pop("additionalProperties", None)
    if "type" in s:
        s["type"] = s["type"].upper()
    if "properties" in s:
        s["properties"] = {k: _schema_gemini(v) for k, v in s["properties"].items()}
    if "items" in s:
        s["items"] = _schema_gemini(s["items"])
    return s


class MoteurGemini:
    local = False

    def __init__(self, cle: str, modele: str, delai_s: float = 60.0, secours: list[str] | None = None):
        self._cle, self._delai = cle, delai_s
        # modèles essayés dans l'ordre ; celui qui a répondu en dernier passe en tête (moins d'attente ensuite)
        self._modeles = [modele] + [m for m in (secours or []) if m != modele]
        self._modele = modele
        self.nom = f"gemini:{modele}"

    def _appeler(self, corps: dict) -> dict:
        if not self._cle:
            raise MoteurIndisponible("Clé Gemini absente de .env")
        erreurs = []
        for modele in list(self._modeles):
            try:
                r = httpx.post(URL.format(modele=modele), json=corps, timeout=httpx.Timeout(self._delai, connect=8.0),
                               headers={"x-goog-api-key": self._cle})
            except httpx.HTTPError as e:
                erreurs.append(f"{modele} injoignable : {type(e).__name__}")
                continue
            if r.status_code in (429, 500, 502, 503, 504):      # saturé ou en panne : modèle suivant
                erreurs.append(f"{modele} a répondu {r.status_code}")
                continue
            if r.status_code != 200:
                raise MoteurIndisponible(f"Gemini ({modele}) a répondu {r.status_code}")
            if modele != self._modeles[0]:
                self._modeles.remove(modele)
                self._modeles.insert(0, modele)
            self._modele, self.nom = modele, f"gemini:{modele}"
            return r.json()
        raise MoteurIndisponible("Gemini indisponible : " + " ; ".join(erreurs))

    def repondre(self, consignes, historique, message, outils, executer: Executeur) -> ResultatMoteur:
        contenus = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in historique]
        contenus.append({"role": "user", "parts": [{"text": message}]})
        declarations = []
        for o in outils:
            d = {"name": o["name"], "description": o["description"]}
            if o["parameters"].get("properties"):
                d["parameters"] = _schema_gemini(o["parameters"])
            declarations.append(d)

        appels: list[AppelOutil] = []
        for _ in range(MAX_TOURS_OUTILS):
            reponse = self._appeler({
                "systemInstruction": {"parts": [{"text": consignes}]},
                "contents": contenus,
                "tools": [{"functionDeclarations": declarations}],
                "generationConfig": {"temperature": 0.2},
            })
            try:
                contenu = reponse["candidates"][0]["content"]
            except (KeyError, IndexError):
                raise MoteurIndisponible("Réponse Gemini vide ou bloquée")
            parties = contenu.get("parts", [])
            demandes = [p["functionCall"] for p in parties if "functionCall" in p]
            if not demandes:
                texte = "".join(p.get("text", "") for p in parties if not p.get("thought")).strip()
                return ResultatMoteur(texte=texte, moteur=self.nom, appels=appels)

            # On renvoie le contenu du modèle tel quel (conserve les signatures de raisonnement).
            contenus.append(contenu)
            retours = []
            for d in demandes:
                resultat = executer(d["name"], d.get("args", {}) or {})
                appels.append(AppelOutil(d["name"], d.get("args", {}) or {}, resultat))
                retours.append({"functionResponse": {"name": d["name"], "response": resultat}})
            contenus.append({"role": "user", "parts": retours})
        raise MoteurIndisponible("Trop d'appels d'outils successifs")
