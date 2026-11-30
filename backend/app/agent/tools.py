"""Outils de l'agent (module traitement) : chaque outil calcule des faits depuis les données de
l'AFI. Aucun outil n'appelle le moteur d'IA : leurs résultats sont exacts et reproductibles.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.data import db
from app.data.reference import GOUVERNORATS
from app.semantic.ontology import kg
from app.semantic.search import index

SERVICES_URL = "https://www.afi.nat.tn/fr/nos-services/"
DEFAULT_NEAR_KM = 40.0


@dataclass
class LotHit:
    lot: db.Lot
    zone: db.Zone
    distance: float | None = None   # vers la commodité demandée


@dataclass
class SearchResult:
    lots: list[LotHit] = field(default_factory=list)
    zones_considered: int = 0
    relaxed: list[str] = field(default_factory=list)
    params: dict = field(default_factory=dict)


def _price_key(z: db.Zone) -> float:
    return z.prix_m2 if z.prix_m2 is not None else 1e9


def search_lots(gouvs: list[int] | None = None, zone_ids: list[int] | None = None, surface: float | None = None,
                surface_min: float | None = None, surface_max: float | None = None, near: list[str] | None = None,
                max_km: float | None = None, cheapest: bool = False, price_max_m2: float | None = None,
                budget_total: float | None = None, limit: int = 5, per_zone: int = 2) -> SearchResult:
    """Cherche des lots disponibles (LOT_ETAT=1, LOT_ETAPE=1) : lieu, superficie, proximité, prix.

    Superficie « environ S » : lots entre 0,75·S et 1,5·S, classés par écart à S.
    « Moins cher » : tri par prix au m² puis par prix du lot (prix × superficie).
    """
    res = SearchResult(params=dict(gouvs=gouvs, zones=zone_ids, surface=surface, surface_min=surface_min,
                                   surface_max=surface_max, near=near, max_km=max_km, cheapest=cheapest,
                                   price_max_m2=price_max_m2, budget_total=budget_total))
    zs = list(db.zones().values())
    if zone_ids:
        zs = [z for z in zs if z.id in zone_ids]
    elif gouvs:
        zs = [z for z in zs if z.gouv_id in gouvs]
    near = [c for c in (near or []) if c in ("port", "aeroport", "gare", "autoroute", "route_nationale")]
    dist: dict[int, float] = {}
    if near:
        lim = max_km or DEFAULT_NEAR_KM
        keep = []
        for z in zs:
            ds = [z.distances[c][1] for c in near if c in z.distances]
            if len(ds) == len(near) and max(ds) <= lim:
                dist[z.id] = max(ds)
                keep.append(z)
        if not keep and zs:   # rien sous la limite : on garde les plus proches et on le dit
            ranked = sorted((z for z in zs if all(c in z.distances for c in near)),
                            key=lambda z: max(z.distances[c][1] for c in near))[:8]
            for z in ranked:
                dist[z.id] = max(z.distances[c][1] for c in near)
            keep = ranked
            res.relaxed.append("distance")
        zs = keep
    if price_max_m2 is not None:
        zs = [z for z in zs if z.prix_m2 is not None and z.prix_m2 <= price_max_m2]
    res.zones_considered = len(zs)
    if not zs:
        return res
    lo, hi = surface_min, surface_max
    if surface is not None:
        lo, hi = surface * 0.75, surface * 1.5
    lots = db.lots_disponibles([z.id for z in zs], lo, hi)
    if not lots and surface is not None:   # aucun lot dans la fourchette : on élargit
        lots = db.lots_disponibles([z.id for z in zs], surface * 0.5, surface * 3)
        if lots:
            res.relaxed.append("surface")
    zmap = {z.id: z for z in zs}
    hits = [LotHit(l, zmap[l.zone_id], dist.get(l.zone_id)) for l in lots if l.zone_id in zmap]
    if budget_total is not None:
        hits = [h for h in hits if h.zone.prix_m2 is not None and h.zone.prix_m2 * h.lot.surface <= budget_total]

    def key(h: LotHit):
        gap = abs(h.lot.surface - surface) / surface if surface else 0
        if cheapest:
            return (_price_key(h.zone), (h.zone.prix_m2 or 0) * h.lot.surface, gap)
        if near:
            return (round(h.distance or 0), gap, _price_key(h.zone))
        return (round(gap, 2), _price_key(h.zone), -h.lot.surface)

    hits.sort(key=key)
    out, per = [], {}
    for h in hits:
        if per.get(h.zone.id, 0) >= per_zone:
            continue
        per[h.zone.id] = per.get(h.zone.id, 0) + 1
        out.append(h)
        if len(out) >= limit:
            break
    res.lots = out
    return res


def list_zones(gouvs: list[int] | None = None, near: str | None = None, only_available: bool = True,
               dev_regional: bool | None = None, sort: str = "price", limit: int = 8) -> list[db.Zone]:
    zs = list(db.zones().values())
    if gouvs:
        zs = [z for z in zs if z.gouv_id in gouvs]
    if only_available:
        zs = [z for z in zs if z.lots_dispo > 0]
    if dev_regional is not None:
        zs = [z for z in zs if z.dev_regional == dev_regional]
    if near:
        zs = [z for z in zs if near in z.distances]
        zs.sort(key=lambda z: (z.distances[near][1], _price_key(z)))
    elif sort == "price":
        zs.sort(key=lambda z: (_price_key(z), -z.lots_dispo))
    else:
        zs.sort(key=lambda z: -z.lots_dispo)
    return zs[:limit]


def compare_zones(zone_ids: list[int]) -> list[db.Zone]:
    zs = [db.zone(i) for i in dict.fromkeys(zone_ids)]
    return sorted([z for z in zs if z], key=_price_key)


def sector_advice(sector: str) -> dict:
    """BF20 : raisonnement sur le graphe (SPARQL) — secteur -> organismes, commodités, explications."""
    adv = kg().sector_advice(sector)
    adv["organismes"] = [kg().organisme(o) for o in adv["organismes"]]
    return adv


def nearest_zones_with_lots(commodity: str, gouvs: list[int] | None = None, limit: int = 4) -> list[tuple[db.Zone, float]]:
    out = []
    for zid, km in kg().zones_near(commodity, 1000):
        z = db.zone(zid)
        if z and z.lots_dispo > 0 and (not gouvs or z.gouv_id in gouvs):
            out.append((z, km))
        if len(out) >= limit:
            break
    return out


_FEES = re.compile(r"frais\s*:\s*([0-9][^.;\n]*?DT(?: par copie)?)", re.I)


def service_card(svc: str, devreg: bool | None = None, want: str = "conditions") -> dict:
    """BF23 : fiche d'un service depuis la base de connaissances validée par l'AFI.

    Les frais sont ceux écrits dans la fiche ; s'ils n'y sont pas, aucun montant n'est donné.
    """
    kb_ids = kg().kb_of_service(svc)
    if svc == "svc_acquisition":
        if want == "pieces":
            kb_ids = [14] if devreg else [17] if devreg is False else [14, 17]
        else:
            kb_ids = [13] if devreg else [15, 16] if devreg is False else [16]
    elif svc == "svc_enchere":
        kb_ids = [25] if want == "pieces" else [24]
    fiches = [f for f in (db.connaissance(i) for i in kb_ids) if f]
    text = "\n\n".join(_strip_source(f["reponse"]) for f in fiches)
    fees = None
    for f in fiches:
        m = _FEES.search(f["reponse"])
        if m:
            fees = m.group(1).strip()
            break
    return {"service": svc, "kb_ids": [f["id"] for f in fiches], "details": text, "fees": fees,
            "source": SERVICES_URL}


def _strip_source(t: str) -> str:
    return re.sub(r"\n*\(Source\s*:[^)]*\)\s*$", "", t.strip()).strip()


def kb_search(query: str, k: int = 3, kinds: tuple[str, ...] | None = None):
    return index().search(query, k=k, kinds=kinds)


def gouv_name(gid: int, lang: str) -> str:
    g = GOUVERNORATS.get(gid, {})
    return g.get(lang) or g.get("fr", "?")


def prefill_form(state: dict) -> dict:
    """BF11 : formulaire de demande d'acquisition prérempli (jamais déposé sans confirmation)."""
    proj = state.get("project", {})
    lot_id = state.get("selected_lot") or (state.get("last_lots") or [None])[0]
    lot = db.lot(lot_id) if lot_id else None
    zone = db.zone(lot.zone_id) if lot else (db.zone(state["last_zones"][0]) if state.get("last_zones") else None)
    return {
        "type": "demande_acquisition",
        "zone": {"id": zone.id, "nom": zone.nom, "gouvernorat": zone.gouv["fr"]} if zone else None,
        "lot": {"id": lot.id, "numero": lot.num, "superficie_m2": lot.surface} if lot else None,
        "superficie_demandee_m2": proj.get("surface") or (lot.surface if lot else None),
        "secteur": proj.get("sector"),
        "emplois_prevus": proj.get("jobs"),
        "investissement_dt": proj.get("budget"),
        "pieces_a_joindre": ["Demande d'acquisition", "Confirmation d'acquisition", "Rapport motivé justifiant la superficie",
                             "Étude économique et technique du projet", "Attestation de dépôt de déclaration (APII)"],
        "a_completer_par_le_promoteur": ["Raison sociale", "Représentant légal", "Coordonnées"],
        "statut": "brouillon — non déposé",
    }
