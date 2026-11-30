"""Vitrines 3D des lots : photos et modèle 3D ajoutés par un agent de l'AFI depuis le tableau de bord.

Les fichiers sont rangés dans frontend/uploads/lots/<lot_id>/ (servis sous /static/uploads/…) ; les métadonnées dans la base de l'agent
(jamais dans la base AFI, en lecture seule). La carte les affiche automatiquement au clic sur le lot.
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from app.config import STATIC
from app.data import store

UPLOADS = STATIC / "uploads" / "lots"
ESPACES = {   # espaces d'un bâtiment industriel type, dans l'ordre d'affichage
    "exterieur": "Extérieur", "production": "Atelier de production", "stockage": "Stockage",
    "bureaux": "Bureaux", "quai": "Quai de chargement", "terrain": "Terrain nu",
}
TYPES = {"usine": "Usine", "entrepot": "Entrepôt logistique", "atelier": "Atelier", "bureaux": "Bureaux & services"}
IMAGES = {b"\xff\xd8\xff": ".jpg", b"\x89PNG": ".png", b"RIFF": ".webp"}
MAX_IMAGE, MAX_MODELE = 8 * 1024 * 1024, 40 * 1024 * 1024


class Refus(ValueError):
    """Fichier refusé (format ou taille) : message lisible par l'agent AFI."""


def _ext_image(data: bytes) -> str:
    for magic, ext in IMAGES.items():
        if data.startswith(magic) and (ext != ".webp" or data[8:12] == b"WEBP"):
            return ext
    raise Refus("Format d'image non accepté (JPEG, PNG ou WebP).")


def _dir(lot_id: int) -> Path:
    d = UPLOADS / str(int(lot_id))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _url(lot_id: int, fichier: str) -> str:
    return f"/static/uploads/lots/{int(lot_id)}/{fichier}"


def get(lot_id: int) -> dict | None:
    v = store.query("SELECT * FROM lot_vitrines WHERE lot_id=?", (int(lot_id),))
    m = store.query("SELECT * FROM lot_medias WHERE lot_id=? ORDER BY ordre, id", (int(lot_id),))
    if not v and not m:
        return None
    v = v[0] if v else {"lot_id": int(lot_id), "titre": None, "type": "usine", "description": None, "modele": None}
    ordre = list(ESPACES)
    m.sort(key=lambda r: (ordre.index(r["espace"]) if r["espace"] in ordre else 99, r["ordre"] or 0, r["id"]))
    return {
        "lot_id": int(lot_id), "titre": v.get("titre"), "type": v.get("type") or "usine",
        "type_libelle": TYPES.get(v.get("type") or "usine", "Usine"), "description": v.get("description"),
        "modele_url": _url(lot_id, v["modele"]) if v.get("modele") else None,
        "medias": [{"id": r["id"], "url": _url(lot_id, r["fichier"]), "espace": r["espace"],
                    "espace_libelle": ESPACES.get(r["espace"], r["espace"]), "legende": r["legende"]} for r in m],
    }


def lots_avec_vitrine() -> set[int]:
    rows = store.query("SELECT lot_id FROM lot_vitrines UNION SELECT DISTINCT lot_id FROM lot_medias")
    return {r["lot_id"] for r in rows}


def lister() -> list[dict]:
    return store.query(
        "SELECT l.lot_id, v.zone_id, v.titre, v.type, v.modele, v.updated, "
        "(SELECT COUNT(*) FROM lot_medias m WHERE m.lot_id=l.lot_id) AS photos "
        "FROM (SELECT lot_id FROM lot_vitrines UNION SELECT DISTINCT lot_id FROM lot_medias) l "
        "LEFT JOIN lot_vitrines v ON v.lot_id = l.lot_id ORDER BY v.updated DESC")


def enregistrer(lot_id: int, zone_id: int, titre: str | None, type_: str | None, description: str | None) -> None:
    type_ = type_ if type_ in TYPES else "usine"
    old = store.query("SELECT modele FROM lot_vitrines WHERE lot_id=?", (int(lot_id),))
    store.execute("INSERT OR REPLACE INTO lot_vitrines VALUES (?,?,?,?,?,?,?)",
                  (int(lot_id), int(zone_id), (titre or "").strip()[:120] or None, type_,
                   (description or "").strip()[:2000] or None, old[0]["modele"] if old else None, time.time()))


def ajouter_image(lot_id: int, data: bytes, espace: str, legende: str | None) -> dict:
    if len(data) > MAX_IMAGE:
        raise Refus("Image trop lourde (8 Mo au maximum).")
    ext = _ext_image(data)
    nom = uuid.uuid4().hex[:16] + ext
    (_dir(lot_id) / nom).write_bytes(data)
    espace = espace if espace in ESPACES else "exterieur"
    n = store.query("SELECT COALESCE(MAX(ordre), 0) + 1 AS n FROM lot_medias WHERE lot_id=?", (int(lot_id),))[0]["n"]
    cur = store.execute("INSERT INTO lot_medias (lot_id, espace, legende, fichier, ordre, created) VALUES (?,?,?,?,?,?)",
                        (int(lot_id), espace, (legende or "").strip()[:160] or None, nom, n, time.time()))
    return {"id": cur.lastrowid, "url": _url(lot_id, nom)}


def definir_modele(lot_id: int, zone_id: int, data: bytes) -> str:
    if len(data) > MAX_MODELE:
        raise Refus("Modèle 3D trop lourd (40 Mo au maximum).")
    if not data.startswith(b"glTF"):
        raise Refus("Modèle 3D attendu au format GLB (binaire glTF).")
    nom = uuid.uuid4().hex[:16] + ".glb"
    (_dir(lot_id) / nom).write_bytes(data)
    if not store.query("SELECT 1 FROM lot_vitrines WHERE lot_id=?", (int(lot_id),)):
        enregistrer(lot_id, zone_id, None, "usine", None)
    old = store.query("SELECT modele FROM lot_vitrines WHERE lot_id=?", (int(lot_id),))[0]["modele"]
    store.execute("UPDATE lot_vitrines SET modele=?, updated=? WHERE lot_id=?", (nom, time.time(), int(lot_id)))
    if old:
        (_dir(lot_id) / old).unlink(missing_ok=True)
    return _url(lot_id, nom)


def retirer_modele(lot_id: int) -> None:
    old = store.query("SELECT modele FROM lot_vitrines WHERE lot_id=?", (int(lot_id),))
    if old and old[0]["modele"]:
        (_dir(lot_id) / old[0]["modele"]).unlink(missing_ok=True)
        store.execute("UPDATE lot_vitrines SET modele=NULL, updated=? WHERE lot_id=?", (time.time(), int(lot_id)))


def supprimer_media(media_id: int) -> bool:
    r = store.query("SELECT lot_id, fichier FROM lot_medias WHERE id=?", (int(media_id),))
    if not r:
        return False
    (_dir(r[0]["lot_id"]) / r[0]["fichier"]).unlink(missing_ok=True)
    store.execute("DELETE FROM lot_medias WHERE id=?", (int(media_id),))
    return True


def modifier_media(media_id: int, espace: str | None, legende: str | None) -> bool:
    r = store.query("SELECT id FROM lot_medias WHERE id=?", (int(media_id),))
    if not r:
        return False
    if espace in ESPACES:
        store.execute("UPDATE lot_medias SET espace=? WHERE id=?", (espace, int(media_id)))
    if legende is not None:
        store.execute("UPDATE lot_medias SET legende=? WHERE id=?", ((legende or "").strip()[:160] or None, int(media_id)))
    return True
