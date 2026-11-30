"""Comptes clients par compte Google, sessions de connexion, conversations et mémoire.

Théorie appliquée :
- connexion « Continuer avec Google » (OpenID Connect) : Google authentifie la personne et renvoie un jeton
  d'identité signé (JWT). Le serveur vérifie la signature avec les clés publiques de Google, l'émetteur, la date
  d'expiration et le destinataire (notre identifiant client), puis retrouve le client par son identifiant Google
  (`sub`, stable et unique). Aucun mot de passe, aucun SMS : rien de secret n'est stocké chez nous ;
- session : jeton aléatoire de 256 bits dans un cookie HttpOnly (illisible par JavaScript), dont la base ne
  garde que l'empreinte SHA-256 ; valable 30 jours, révocable (déconnexion) ;
- mémoire : le profil (prénom, projet) est relu au début de chaque nouvelle conversation et mis à jour après
  chaque réponse ; le prénom n'est jamais envoyé au moteur d'IA ;
- conversations : chaque conversation a son identifiant (comme ChatGPT/Claude) et l'historique de ses messages,
  visible seulement par son propriétaire ; le client peut tout effacer (suppression du compte).
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time

from app.config import settings
from app.data import store

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, google_sub TEXT UNIQUE NOT NULL, email TEXT,
       nom TEXT, photo TEXT, profil TEXT DEFAULT '{}', created REAL, last_login REAL)""",
    """CREATE TABLE IF NOT EXISTS auth_sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER, created REAL, expires REAL)""",
    """CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, user_id INTEGER, titre TEXT, created REAL, updated REAL)""",
    """CREATE TABLE IF NOT EXISTS conv_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id TEXT, role TEXT, content TEXT,
       payload TEXT, created REAL)""",
    "CREATE INDEX IF NOT EXISTS idx_conv_user ON conversations(user_id, updated)",
    "CREATE INDEX IF NOT EXISTS idx_msg_conv ON conv_messages(conv_id, id)",
]
_ready = False
_lock = threading.Lock()
SESSION_TTL = 30 * 86400
COOKIE = "dalila_auth"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


class CompteErreur(ValueError):
    pass


def _init() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        # Ancienne version (téléphone + mot de passe) : tables retirées ; les comptes téléphone n'ont plus de connexion possible
        cols = {r["name"] for r in store.query("PRAGMA table_info(users)")}
        if "phone" in cols:
            ids = [r["id"] for r in store.query("SELECT id FROM users")]
            for uid in ids:
                _effacer(uid)
            store.execute("DROP TABLE users")
        for t in ("otp_codes", "otp_journal"):
            store.execute(f"DROP TABLE IF EXISTS {t}")
        for sql in _SCHEMA:
            store.execute(sql)
        _ready = True


def client_id() -> str | None:
    cid = (settings().get_path("auth.google_client_id", "") or "").strip()
    return cid or None


def _sha(x: str) -> str:
    return hashlib.sha256(x.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------- connexion Google
def verifier_jeton_google(credential: str) -> dict:
    """Vérifie le jeton d'identité Google (signature, émetteur, expiration, destinataire) → informations du compte."""
    cid = client_id()
    if not cid:
        raise CompteErreur("La connexion Google n'est pas encore configurée (identifiant client manquant).")
    from google.auth.transport import requests as g_requests
    from google.oauth2 import id_token
    try:
        info = id_token.verify_oauth2_token(credential, g_requests.Request(), cid, clock_skew_in_seconds=10)
    except ValueError as e:
        raise CompteErreur("Connexion Google refusée : jeton invalide ou expiré.") from e
    if info.get("iss") not in GOOGLE_ISSUERS:
        raise CompteErreur("Connexion Google refusée : émetteur inconnu.")
    if not info.get("email_verified", False):
        raise CompteErreur("Ce compte Google n'a pas d'adresse e-mail vérifiée.")
    return info


def connecter_google(credential: str, verifier=verifier_jeton_google) -> tuple[dict, str, bool]:
    """→ (client, jeton de session, nouveau compte ?). Le compte est créé au premier passage."""
    _init()
    info = verifier(credential)
    sub = str(info["sub"])
    nom = (info.get("given_name") or info.get("name") or "").strip()[:40] or None
    email, photo = info.get("email"), info.get("picture")
    row = store.query("SELECT id, nom FROM users WHERE google_sub=?", (sub,))
    now = time.time()
    if row:
        uid, nouveau = row[0]["id"], False
        # le prénom choisi dans la conversation (« ena esmi … ») reste prioritaire sur celui de Google
        store.execute("UPDATE users SET email=?, photo=?, nom=COALESCE(nom, ?), last_login=? WHERE id=?", (email, photo, nom, now, uid))
    else:
        cur = store.execute("INSERT INTO users (google_sub, email, nom, photo, created, last_login) VALUES (?,?,?,?,?,?)",
                            (sub, email, nom, photo, now, now))
        uid, nouveau = cur.lastrowid, True
    return utilisateur(uid), _ouvrir_session(uid), nouveau


def _ouvrir_session(uid: int) -> str:
    token = secrets.token_urlsafe(32)
    store.execute("INSERT INTO auth_sessions VALUES (?,?,?,?)", (_sha(token), uid, time.time(), time.time() + SESSION_TTL))
    return token


def depuis_jeton(token: str | None) -> dict | None:
    if not token:
        return None
    _init()
    row = store.query("SELECT user_id, expires FROM auth_sessions WHERE token_hash=?", (_sha(token),))
    if not row or row[0]["expires"] < time.time():
        return None
    return utilisateur(row[0]["user_id"])


def deconnecter(token: str | None) -> None:
    if token:
        _init()
        store.execute("DELETE FROM auth_sessions WHERE token_hash=?", (_sha(token),))


def _effacer(uid: int) -> None:
    for c in [r["id"] for r in store.query("SELECT id FROM conversations WHERE user_id=?", (uid,))]:
        store.execute("DELETE FROM conv_messages WHERE conv_id=?", (c,))
        store.execute("DELETE FROM sessions WHERE session_id=?", (c,))      # mémoire de travail de la conversation
    store.execute("DELETE FROM conversations WHERE user_id=?", (uid,))
    store.execute("DELETE FROM auth_sessions WHERE user_id=?", (uid,))


def supprimer_compte(uid: int) -> None:
    """Droit à l'effacement : compte, connexions, conversations et messages."""
    _init()
    _effacer(uid)
    store.execute("DELETE FROM users WHERE id=?", (uid,))


def masquer_email(email: str | None) -> str:
    if not email or "@" not in email:
        return ""
    a, d = email.split("@", 1)
    return (a[:2] + "•••" if len(a) > 2 else a[:1] + "•••") + "@" + d


def utilisateur(uid: int) -> dict | None:
    row = store.query("SELECT id, email, nom, photo, profil FROM users WHERE id=?", (uid,))
    if not row:
        return None
    r = row[0]
    return {"id": r["id"], "email": masquer_email(r["email"]), "nom": r["nom"], "photo": r["photo"],
            "profil": json.loads(r["profil"] or "{}")}


def maj_profil(uid: int, nom: str | None = None, profil: dict | None = None) -> dict:
    _init()
    if nom is not None:
        store.execute("UPDATE users SET nom=? WHERE id=?", (nom.strip()[:40] or None, uid))
    if profil is not None:
        store.execute("UPDATE users SET profil=? WHERE id=?", (json.dumps(profil, ensure_ascii=False), uid))
    return utilisateur(uid)


# ----------------------------------------------------------------- conversations
def conversations(uid: int, limit: int = 50) -> list[dict]:
    _init()
    return store.query("SELECT id, titre, updated FROM conversations WHERE user_id=? ORDER BY updated DESC LIMIT ?", (uid, limit))


def proprietaire(conv_id: str) -> int | None:
    _init()
    r = store.query("SELECT user_id FROM conversations WHERE id=?", (conv_id,))
    return r[0]["user_id"] if r else None


def messages(uid: int, conv_id: str) -> list[dict]:
    if proprietaire(conv_id) != uid:
        raise CompteErreur("Conversation introuvable.")
    rows = store.query("SELECT role, content, payload, created FROM conv_messages WHERE conv_id=? ORDER BY id", (conv_id,))
    return [{"role": r["role"], "content": r["content"], "payload": json.loads(r["payload"] or "null"), "created": r["created"]} for r in rows]


def supprimer_conversation(uid: int, conv_id: str) -> None:
    if proprietaire(conv_id) != uid:
        raise CompteErreur("Conversation introuvable.")
    store.execute("DELETE FROM conv_messages WHERE conv_id=?", (conv_id,))
    store.execute("DELETE FROM sessions WHERE session_id=?", (conv_id,))
    store.execute("DELETE FROM conversations WHERE id=?", (conv_id,))


def apres_tour(user: dict, conv_id: str, question: str, state: dict, reponse: dict) -> None:
    """Après chaque réponse : historique de la conversation + mise à jour de la mémoire du client."""
    _init()
    now = time.time()
    if not store.query("SELECT 1 FROM conversations WHERE id=?", (conv_id,)):
        titre = state.get("titre") or re.sub(r"\s+", " ", question).strip()[:60] or "Nouvelle conversation"
        store.execute("INSERT INTO conversations VALUES (?,?,?,?,?)", (conv_id, user["id"], titre, now, now))
    else:
        store.execute("UPDATE conversations SET updated=? WHERE id=?", (now, conv_id))
    store.execute("INSERT INTO conv_messages (conv_id, role, content, payload, created) VALUES (?,?,?,?,?)",
                  (conv_id, "user", question[:2000], None, now))
    store.execute("INSERT INTO conv_messages (conv_id, role, content, payload, created) VALUES (?,?,?,?,?)",
                  (conv_id, "bot", "", json.dumps(reponse, ensure_ascii=False), now))
    # mémoire : projet et prénom retenus pour les prochaines conversations
    prof = dict(user.get("profil") or {})
    proj = {k: v for k, v in (state.get("project") or {}).items() if k in ("type", "sector", "description", "surface", "budget", "jobs") and v}
    changed = False
    if proj and proj != prof.get("project"):
        prof["project"] = {**(prof.get("project") or {}), **proj}
        changed = True
    if state.get("lang") and prof.get("lang") != state["lang"]:
        prof["lang"], changed = state["lang"], True
    nom = state.get("nom") if state.get("nom") and state.get("nom") != user.get("nom") else None
    if changed or nom:
        maj_profil(user["id"], nom=nom, profil=prof if changed else None)
