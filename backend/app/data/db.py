"""Accès en lecture aux données de l'AFI (zones, lots, commodités, connaissances, sources).

Toutes les valeurs factuelles (prix, superficies, disponibilités) viennent d'ici, jamais du
moteur d'IA (BNF1). Seules les colonnes publiques sont lues : aucune donnée de promoteur.
"""
from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass, field
from functools import lru_cache


from app.data.reference import (COMMODITES, DISTANCE_KEYS, GOUVERNORATS, LOT_DISPONIBLE_SQL,
                                SERVICES_PROCHES)

_local = threading.local()


def conn() -> sqlite3.Connection:
    """Connexion en lecture seule à la version en service (un import depuis l'Espace AFI change de version)."""
    from app.data import importer
    c = getattr(_local, "afi", None)
    if c is None or getattr(_local, "gen", -1) != importer.generation:
        if c is not None:
            try:
                c.close()
            except sqlite3.Error:
                pass
        path = importer.chemin_actif()
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        c.row_factory = sqlite3.Row
        _local.afi, _local.gen = c, importer.generation
    return c


def reset_caches() -> None:
    """Après un import : les zones, lots et plans sont relus depuis la nouvelle version."""
    for fn in (zones, _plans):
        fn.cache_clear()


def _s(v) -> str:
    return (v or "").strip() if isinstance(v, str) else ("" if v is None else str(v))


@dataclass
class Zone:
    id: int
    nom: str
    nom_ar: str
    gouv_id: int
    sup_total: int
    sup_amenagee: int
    dev_regional: bool
    prix_m2: int | None          # None = prix sur demande
    lat: float | None
    lng: float | None
    lots_dispo: int = 0
    surface_dispo: int = 0
    distances: dict[str, tuple[str, float]] = field(default_factory=dict)  # port -> (nom, km)
    reseaux: dict[str, str] = field(default_factory=dict)                  # electricite -> "100 Kva/Hec"
    services: dict[str, float] = field(default_factory=dict)               # banque -> km au plus proche
    documents: list[dict] = field(default_factory=list)

    @property
    def gouv(self) -> dict:
        return GOUVERNORATS.get(self.gouv_id, {"fr": "?", "ar": "?", "en": "?"})

    def public(self) -> dict:
        return {
            "id": self.id, "nom": self.nom, "nom_ar": self.nom_ar, "gouvernorat": self.gouv["fr"],
            "gouvernorat_ar": self.gouv["ar"], "superficie_totale_m2": self.sup_total,
            "superficie_amenagee_m2": self.sup_amenagee, "developpement_regional": self.dev_regional,
            "prix_dt_m2": self.prix_m2, "lat": self.lat, "lng": self.lng,
            "lots_disponibles": self.lots_dispo, "surface_disponible_m2": self.surface_dispo,
            "distances_km": {k: {"nom": v[0], "km": v[1]} for k, v in self.distances.items()},
            "reseaux": self.reseaux, "documents": self.documents,
        }


@dataclass
class Lot:
    id: int
    num: str
    surface: int
    zone_id: int


@lru_cache(maxsize=1)
def zones() -> dict[int, Zone]:
    """Zones visibles sur la carte publique, avec leurs commodités (chargées une fois)."""
    c = conn()
    out: dict[int, Zone] = {}
    for r in c.execute("SELECT * FROM zones WHERE zone_show = 1"):
        prix = r["prixunitaire"]
        try:
            lat, lng = float(_s(r["zone_lat"])), float(_s(r["zone_long"]))
        except ValueError:
            lat = lng = None
        out[r["code_zone"]] = Zone(
            id=r["code_zone"], nom=_s(r["zone_libelle_francais"]), nom_ar=_s(r["zone_libelle_arabe"]),
            gouv_id=r["gouv_id"], sup_total=r["zone_sup_total"] or 0, sup_amenagee=r["zone_sup_amenager"] or 0,
            dev_regional=bool(r["zone_devReg"]), prix_m2=prix if prix else None, lat=lat, lng=lng,
        )
    for r in c.execute(
        f"SELECT CAST(l.ZONE_ID AS INTEGER) z, COUNT(*) n, SUM(l.LOT_SUP_LOTIS) s FROM lots l "
        f"WHERE {LOT_DISPONIBLE_SQL} GROUP BY 1"
    ):
        if r["z"] in out:
            out[r["z"]].lots_dispo, out[r["z"]].surface_dispo = r["n"], r["s"] or 0
    for r in c.execute("SELECT code_zone, com_id, zc_libelle_francais, zc_distance, value FROM zone_commodites"):
        z = out.get(r["code_zone"])
        if not z or r["com_id"] not in COMMODITES:
            continue
        key, kind = COMMODITES[r["com_id"]]
        if key in DISTANCE_KEYS and r["zc_distance"] is not None:
            km = float(r["zc_distance"])
            if key not in z.distances or km < z.distances[key][1]:
                z.distances[key] = (_s(r["zc_libelle_francais"]), km)
        elif kind != "distance":
            z.reseaux[key] = _s(r["value"])
    for r in c.execute("SELECT code_zone, categorie, MIN(distance_km) d FROM zone_services GROUP BY 1, 2"):
        z = out.get(r["code_zone"])
        cat = SERVICES_PROCHES.get(_s(r["categorie"]))
        if z and cat and r["d"] is not None:
            z.services[cat] = float(r["d"])
    for r in c.execute("SELECT zone_id, type, fichier, nom_original FROM zone_documents"):
        z = out.get(r["zone_id"])
        if z:
            z.documents.append({"type": _s(r["type"]), "fichier": _s(r["fichier"]), "nom": _s(r["nom_original"])})
    return out


def zone(zone_id: int) -> Zone | None:
    return zones().get(int(zone_id))


def lots_disponibles(zone_ids: list[int] | None = None, surface_min: float | None = None,
                     surface_max: float | None = None) -> list[Lot]:
    sql = (f"SELECT l.LOT_ID, l.LOT_NUM, l.LOT_SUP_LOTIS, CAST(l.ZONE_ID AS INTEGER) z FROM lots l "
           f"WHERE {LOT_DISPONIBLE_SQL}")
    args: list = []
    if surface_min is not None:
        sql += " AND l.LOT_SUP_LOTIS >= ?"
        args.append(surface_min)
    if surface_max is not None:
        sql += " AND l.LOT_SUP_LOTIS <= ?"
        args.append(surface_max)
    visibles = zones()
    out = []
    for r in conn().execute(sql, args):
        if r["z"] in visibles and (zone_ids is None or r["z"] in zone_ids):
            out.append(Lot(r["LOT_ID"], _s(r["LOT_NUM"]), r["LOT_SUP_LOTIS"] or 0, r["z"]))
    return out


def lot(lot_id: int) -> Lot | None:
    r = conn().execute(
        f"SELECT l.LOT_ID, l.LOT_NUM, l.LOT_SUP_LOTIS, CAST(l.ZONE_ID AS INTEGER) z, "
        f"({LOT_DISPONIBLE_SQL}) dispo FROM lots l WHERE l.LOT_ID = ?", (lot_id,)
    ).fetchone()
    return Lot(r["LOT_ID"], _s(r["LOT_NUM"]), r["LOT_SUP_LOTIS"] or 0, r["z"]) if r else None


@lru_cache(maxsize=1)
def _plans() -> dict[str, dict[str, list]]:
    """Plan parcellaire réel (table lots_kml) : {zone_id: {numéro de lot: [[lng, lat], ...]}}.
    Un numéro vide désigne le contour de la zone."""
    out: dict[str, dict[str, list]] = {}
    for r in conn().execute("SELECT ZONE_ID, LOT_NUM, LOT_COORDINATES FROM lots_kml"):
        pts = []
        for tok in _s(r["LOT_COORDINATES"]).split():
            p = tok.split(",")
            try:
                pts.append([round(float(p[0]), 7), round(float(p[1]), 7)])
            except (ValueError, IndexError):
                continue
        if len(pts) < 3:
            continue
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        out.setdefault(_s(r["ZONE_ID"]).strip(), {}).setdefault(_s(r["LOT_NUM"]).strip(), pts)
    return out


def zone_plan(zone_id: int) -> dict[str, list]:
    return _plans().get(str(zone_id), {})


def lot_geom(zone_id: int, num: str) -> list | None:
    return zone_plan(zone_id).get(str(num).strip())


def connaissances(actives_only: bool = True) -> list[dict]:
    sql = "SELECT id, question, reponse, mots_cles, lang, actif FROM chatbot_connaissances"
    if actives_only:
        sql += " WHERE actif = 1"
    return [dict(r) for r in conn().execute(sql)]


def connaissance(kid: int) -> dict | None:
    r = conn().execute("SELECT id, question, reponse, mots_cles, lang FROM chatbot_connaissances WHERE id=?",
                       (kid,)).fetchone()
    return dict(r) if r else None


def sources_extraits() -> list[dict]:
    """Extraits historiques (table chatbot_sources de Dalila)."""
    return [dict(r) for r in conn().execute("SELECT id, source, url, titre, contenu FROM chatbot_sources")]
