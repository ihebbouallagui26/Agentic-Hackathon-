"""Demandes d'acquisition de lots industriels.

Deux origines :
- le chat de Dalila (BF11) : le promoteur confirme un brouillon ; rien n'est déposé, la demande est « préparée » ;
- la page « Déposer ma demande » (/demande) : le promoteur dépose lui-même son dossier complet, pièces comprises.

Les agents de l'AFI suivent les demandes dans l'Espace AFI (statut, note interne, historique daté).
"""
from __future__ import annotations

import json
import re
import secrets
import time
from pathlib import Path

from app.config import data_path
from app.data import store

_SCHEMA = """
CREATE TABLE IF NOT EXISTS demandes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, reference TEXT UNIQUE, ts REAL, session_id TEXT,
  donnees TEXT, statut TEXT
);
"""
_COLONNES = {"origine": "TEXT", "maj": "REAL", "note": "TEXT", "historique": "TEXT"}

STATUTS = {
    "preparee": "Préparée dans le chat — pas encore déposée",
    "deposee": "Déposée en ligne — à examiner",
    "en_examen": "En examen",
    "incomplete": "Dossier incomplet — pièces demandées",
    "retenue": "Retenue par la commission",
    "non_retenue": "Non retenue",
}
PIECES = ["Demande d'acquisition", "Confirmation d'acquisition", "Rapport motivé justifiant la superficie",
          "Étude économique et technique du projet", "Attestation de dépôt de déclaration (APII)"]
MAX_PIECE = 5 * 1024 * 1024
MAX_PIECES = 10
_TYPES_FICHIER = {b"%PDF": ".pdf", b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg"}

# champs : (clé, libellé, obligatoire dans le chat, obligatoire sur la page, nature)
CHAMPS = [
    ("superficie_demandee_m2", "Superficie demandée (m²)", False, True, "nombre"),
    ("secteur", "Secteur d'activité", False, True, "texte"),
    ("emplois_prevus", "Emplois prévus", False, True, "nombre"),
    ("investissement_dt", "Investissement (DT)", False, True, "nombre"),
    ("raison_sociale", "Raison sociale", True, True, "societe"),
    ("representant_legal", "Représentant légal", True, True, "personne"),
    ("matricule_fiscal", "Matricule fiscal", False, False, "texte"),
    ("telephone", "Téléphone", False, True, "telephone"),
    ("email", "E-mail", False, True, "email"),
    ("adresse", "Adresse", False, False, "texte"),
    ("description", "Description du projet", False, False, "long"),
]
# un type de projet n'est pas un nom de société ni une personne
_TYPES_PROJET = {"usine", "entrepot", "entrepôt", "atelier", "bureau", "bureaux", "projet", "societe", "société",
                 "industrie", "logistique", "production", "test"}


class Refus(ValueError):
    """Saisie refusée : args[0] = {champ: message}."""


# ---------------------------------------------------------------- base
def _table() -> None:
    store.execute(_SCHEMA.strip())
    existantes = {r["name"] for r in store.query("PRAGMA table_info(demandes)")}
    for col, typ in _COLONNES.items():
        if col not in existantes:
            store.execute(f"ALTER TABLE demandes ADD COLUMN {col} {typ}")


def _dossier(reference: str) -> Path:
    d = data_path("data/demandes") / re.sub(r"[^A-Z0-9-]", "", reference)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _reference(ts: float) -> str:
    return f"AFI-DA-{time.strftime('%Y%m%d', time.localtime(ts))}-{secrets.token_hex(3).upper()}"


def _code_statut(s: str | None) -> str:
    if s in STATUTS:
        return s
    return "preparee"            # anciennes lignes : « confirmée — à déposer par le promoteur »


# ---------------------------------------------------------------- contrôles
def _nombre(v) -> float | None:
    s = re.sub(r"[\s  ]", "", str(v)).replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def valider(champs: dict, page: bool = False) -> tuple[dict, dict]:
    """Renvoie (valeurs propres, erreurs par champ). `page` : dépôt complet (coordonnées et projet exigés)."""
    propres, erreurs = {}, {}
    for cle, libelle, oblig_chat, oblig_page, nature in CHAMPS:
        v = str(champs.get(cle) or "").strip()[:2000 if nature == "long" else 200]
        if not v:
            if oblig_page if page else oblig_chat:
                erreurs[cle] = f"{libelle} : champ obligatoire."
            continue
        if nature == "nombre":
            n = _nombre(v)
            if n is None or n <= 0:
                erreurs[cle] = f"{libelle} : indiquez un nombre positif."
                continue
            propres[cle] = int(n) if n == int(n) else n
            continue
        if nature == "societe" and (len(v) < 2 or v.lower() in _TYPES_PROJET):
            erreurs[cle] = "Raison sociale : indiquez le nom de la société (pas le type de projet)."
            continue
        if nature == "personne":
            mots = re.findall(r"[^\W\d_]{2,}", v)
            if (len(mots) < 2 or re.search(r"\d", v) or any(m.lower() in _TYPES_PROJET for m in mots)
                    or v.lower() == str(champs.get("raison_sociale") or "").strip().lower()):
                erreurs[cle] = "Représentant légal : indiquez le prénom et le nom de la personne (ex. Sami Ben Ali)."
                continue
        if nature == "telephone":
            chiffres = re.sub(r"\D", "", v)
            if not re.fullmatch(r"[+\d][\d\s.()/-]{6,}", v) or not 8 <= len(chiffres) <= 15:
                erreurs[cle] = "Téléphone : indiquez un numéro valide (ex. +216 71 000 000)."
                continue
        if nature == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", v):
            erreurs[cle] = "E-mail : adresse invalide."
            continue
        propres[cle] = v
    return propres, erreurs


def _lieu(zone_id, lot_id) -> tuple[dict | None, dict | None, dict]:
    """Zone et lot vérifiés dans la base AFI (jamais repris tels quels du navigateur)."""
    from app.data import db
    erreurs = {}
    lot = db.lot(int(lot_id)) if str(lot_id or "").isdigit() else None
    if lot_id and not lot:
        erreurs["lot_id"] = "Lot : ce lot n'est plus disponible."
    zid = lot.zone_id if lot else (int(zone_id) if str(zone_id or "").isdigit() else None)
    z = db.zone(zid) if zid else None
    if zone_id and not z:
        erreurs["zone_id"] = "Zone : zone introuvable."
    zone = {"id": z.id, "nom": z.nom, "gouvernorat": z.gouv.get("fr") if isinstance(z.gouv, dict) else str(z.gouv),
            "developpement_regional": z.dev_regional} if z else None
    lotd = {"id": lot.id, "numero": lot.num, "superficie_m2": lot.surface} if lot else None
    return zone, lotd, erreurs


def _type_fichier(data: bytes) -> str | None:
    return next((ext for magie, ext in _TYPES_FICHIER.items() if data.startswith(magie)), None)


# ---------------------------------------------------------------- enregistrement
def enregistrer(session_id: str, brouillon: dict, champs: dict) -> dict:
    """Chat (BF11) : brouillon confirmé par le promoteur ; rien n'est déposé. Lève Refus si un champ est invalide."""
    propres, erreurs = valider(champs)
    if erreurs:
        raise Refus(erreurs)
    _table()
    ts = time.time()
    reference = _reference(ts)
    zone, lot = brouillon.get("zone") or {}, brouillon.get("lot") or {}
    donnees = {
        **propres,
        "zone": {"id": zone.get("id"), "nom": zone.get("nom"), "gouvernorat": zone.get("gouvernorat")} if zone else None,
        "lot": {"id": lot.get("id"), "numero": lot.get("numero"), "superficie_m2": lot.get("superficie_m2")} if lot else None,
        "pieces_a_joindre": [str(p) for p in (brouillon.get("pieces_a_joindre") or [])][:20],
        "pieces": [],
    }
    store.execute("INSERT INTO demandes (reference, ts, session_id, donnees, statut, origine, maj, historique) VALUES (?,?,?,?,?,?,?,?)",
                  (reference, ts, session_id, json.dumps(donnees, ensure_ascii=False), "preparee", "chat", ts,
                   json.dumps([{"ts": ts, "statut": "preparee", "par": "promoteur"}], ensure_ascii=False)))
    return {"reference": reference, "donnees": donnees}


def deposer(session_id: str, champs: dict, fichiers: list[tuple[str, str, bytes]], reference_chat: str | None = None) -> dict:
    """Page « Déposer ma demande » : dossier complet déposé par le promoteur.

    `fichiers` : (pièce, nom d'origine, contenu). Si `reference_chat` désigne une demande préparée dans le chat
    de la même session, elle est complétée (même référence) au lieu d'en créer une seconde.
    """
    propres, erreurs = valider(champs, page=True)
    zone, lot, err_lieu = _lieu(champs.get("zone_id"), champs.get("lot_id"))
    erreurs.update(err_lieu)
    if not zone:
        erreurs.setdefault("zone_id", "Zone : choisissez la zone industrielle.")
    retenus = []
    for piece, nom, data in fichiers[:MAX_PIECES + 1]:
        if len(retenus) >= MAX_PIECES:
            erreurs["pieces"] = f"Pièces : {MAX_PIECES} fichiers au plus."
            break
        if not data:
            continue
        if len(data) > MAX_PIECE:
            erreurs["pieces"] = f"« {nom} » dépasse 5 Mo."
            continue
        ext = _type_fichier(data)
        if not ext:
            erreurs["pieces"] = f"« {nom} » : seuls les fichiers PDF, JPG ou PNG sont acceptés."
            continue
        retenus.append((piece if piece in PIECES else "Autre pièce", nom, data, ext))
    if not retenus and not erreurs.get("pieces"):
        erreurs["pieces"] = "Pièces : joignez au moins la demande d'acquisition."
    if erreurs:
        raise Refus(erreurs)

    _table()
    ts = time.time()
    existante = None
    if reference_chat:
        r = store.query("SELECT * FROM demandes WHERE reference=? AND session_id=?", (reference_chat, session_id))
        if r and _code_statut(r[0]["statut"]) == "preparee":
            existante = r[0]
    reference = existante["reference"] if existante else _reference(ts)
    dossier = _dossier(reference)
    pieces = []
    for i, (piece, nom, data, ext) in enumerate(retenus, 1):
        fichier = f"{i:02d}{ext}"
        (dossier / fichier).write_bytes(data)
        pieces.append({"piece": piece, "nom": re.sub(r"[\r\n\"<>]", "", nom)[:120] or fichier, "fichier": fichier, "taille": len(data)})
    donnees = {**propres, "zone": zone, "lot": lot, "pieces_a_joindre": PIECES, "pieces": pieces}
    entree = {"ts": ts, "statut": "deposee", "par": "promoteur"}
    if existante:
        hist = json.loads(existante["historique"] or "[]") + [entree]
        store.execute("UPDATE demandes SET donnees=?, statut=?, origine=?, maj=?, historique=? WHERE id=?",
                      (json.dumps(donnees, ensure_ascii=False), "deposee", "chat + page", ts, json.dumps(hist, ensure_ascii=False), existante["id"]))
    else:
        store.execute("INSERT INTO demandes (reference, ts, session_id, donnees, statut, origine, maj, historique) VALUES (?,?,?,?,?,?,?,?)",
                      (reference, ts, session_id, json.dumps(donnees, ensure_ascii=False), "deposee", "page", ts,
                       json.dumps([entree], ensure_ascii=False)))
    return {"reference": reference, "donnees": donnees, "complete_le_chat": bool(existante)}


# ---------------------------------------------------------------- lecture et suivi (Espace AFI)
def _ligne(r: dict) -> dict:
    r = dict(r)
    r["donnees"] = json.loads(r["donnees"] or "{}")
    r["historique"] = json.loads(r.get("historique") or "[]")
    r["statut"] = _code_statut(r.get("statut"))
    r["statut_libelle"] = STATUTS[r["statut"]]
    r["origine"] = r.get("origine") or "chat"
    r.pop("session_id", None)
    return r


def lire(reference: str) -> dict | None:
    _table()
    r = store.query("SELECT * FROM demandes WHERE reference=?", (reference,))
    return _ligne(r[0]) if r else None


def lister() -> dict:
    _table()
    lignes = [_ligne(r) for r in store.query("SELECT * FROM demandes ORDER BY COALESCE(maj, ts) DESC")]
    par_statut = {k: 0 for k in STATUTS}
    for l in lignes:
        par_statut[l["statut"]] += 1
    return {"demandes": lignes, "statuts": STATUTS, "par_statut": par_statut,
            "a_traiter": par_statut["deposee"]}


def suivre(reference: str, statut: str, note: str | None) -> dict:
    """Un agent de l'AFI change le statut et/ou la note interne ; chaque changement est daté dans l'historique."""
    d = lire(reference)
    if not d:
        raise KeyError(reference)
    if statut not in STATUTS:
        raise Refus({"statut": "Statut inconnu."})
    ts = time.time()
    hist = d["historique"]
    note = (note or "").strip()[:2000] or None
    if statut != d["statut"] or note != d.get("note"):
        hist.append({"ts": ts, "statut": statut, "par": "AFI", **({"note": note} if note != d.get("note") and note else {})})
    store.execute("UPDATE demandes SET statut=?, note=?, maj=?, historique=? WHERE reference=?",
                  (statut, note, ts, json.dumps(hist, ensure_ascii=False), reference))
    return lire(reference)


def fichier_piece(reference: str, fichier: str) -> Path | None:
    d = lire(reference)
    if not d or fichier not in {p["fichier"] for p in d["donnees"].get("pieces", [])}:
        return None
    p = _dossier(reference) / fichier
    return p if p.is_file() else None
