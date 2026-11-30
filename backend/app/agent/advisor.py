"""Conseiller de Dalila : au-delà de la liste de résultats, des hypothèses et le meilleur choix.

Chaque conseil est CALCULÉ à partir des données de l'AFI (prix au m², superficies, distances,
zones de développement régional) : le moteur d'IA ne produit aucun chiffre ici. Les phrases
sont écrites en français puis traduites par la traduction verrouillée (numlock) de l'agent.

Fonctions :
  after_search     options autour d'une recherche (moins cher au total, plus proche, régional, extension)
  budget_plan      ce que permet un budget (meilleur rapport surface / prix par zone)
  compare_regions  comparaison argumentée de deux gouvernorats ou plus, avec recommandation
  sector_paths     deux scénarios pour un secteur (export / coût)
  open_answer      question ouverte : réponse argumentée, appuyée sur les fiches de l'AFI
"""
from __future__ import annotations

import re
from typing import Callable

from app.agent import tools
from app.data import db

COM_FR = {"port": "du port", "aeroport": "de l'aéroport", "autoroute": "de l'autoroute", "gare": "de la gare",
          "route_nationale": "de la route nationale"}


def fmt(n: float | int | None) -> str:
    if n is None:
        return "?"
    n = round(float(n))
    return f"{int(n):,}".replace(",", " ")


def total(h: tools.LotHit) -> float | None:
    return h.zone.prix_m2 * h.lot.surface if h.zone.prix_m2 is not None else None


def gouv(z: db.Zone) -> str:
    return tools.gouv_name(z.gouv_id, "fr")


# --------------------------------------------------------------------------- après une recherche
def after_search(hits: list[tools.LotHit], s: dict, zt: Callable, lt: Callable) -> list[str]:
    out: list[str] = []
    priced = [h for h in hits if total(h) is not None]
    best = min(priced, key=total) if priced else None
    if best and len(hits) >= 2:
        out.append(f"- Le moins cher au total : {lt(best.lot)} à {zt(best.zone)}, environ {fmt(total(best))} DT "
                   f"pour {fmt(best.lot.surface)} m².")
    near = (s.get("near") or [None])[0]
    with_d = [h for h in hits if h.distance is not None]
    if near and with_d:
        close = min(with_d, key=lambda h: h.distance)
        if close is not best:
            out.append(f"- Le plus proche {COM_FR.get(near, '')} : {lt(close.lot)} à {zt(close.zone)}, à {fmt(close.distance)} km.")
    target = s.get("surface") or s.get("surface_max") or s.get("surface_min")
    # Alternative en zone de développement régional (prix plus bas + avantages de l'État)
    if best and not any(h.zone.dev_regional for h in hits) and not s.get("zones"):
        alt = tools.search_lots(surface=s.get("surface"), surface_min=s.get("surface_min"), surface_max=s.get("surface_max"),
                                cheapest=True, limit=12, per_zone=1, budget_total=s.get("budget_total"))
        reg = next((h for h in alt.lots if h.zone.dev_regional and total(h) is not None), None)
        if reg and total(reg) < total(best):
            gain = round(100 * (1 - total(reg) / total(best)))
            out.append(f"- Option plus économique : en zone de développement régional, {lt(reg.lot)} à {zt(reg.zone)} "
                       f"({gouv(reg.zone)}), {reg.zone.prix_m2} DT/m², soit environ {fmt(total(reg))} DT ({gain} % de moins). "
                       "L'État y accorde en plus des avantages à l'investissement (à confirmer auprès de l'APII).")
    # Extension future
    if target and hits:
        zids = list(dict.fromkeys(h.zone.id for h in hits))
        bigger = [l for l in db.lots_disponibles(zids, target * 1.3, target * 2.5)]
        zmap = {h.zone.id: h.zone for h in hits}
        bigger = [tools.LotHit(l, zmap[l.zone_id]) for l in bigger if l.zone_id in zmap and zmap[l.zone_id].prix_m2 is not None]
        if bigger:
            b = min(bigger, key=total)
            out.append(f"- Si le projet doit grandir : {lt(b.lot)} ({fmt(b.lot.surface)} m², +{round(100 * (b.lot.surface / target - 1))} %) "
                       f"à {zt(b.zone)}, environ {fmt(total(b))} DT. Prévoir l'extension dès l'achat évite de chercher un second terrain.")
    roomy = max((h.zone for h in hits), key=lambda z: z.lots_dispo, default=None)
    if roomy and roomy.lots_dispo >= 6:
        out.append(f"- {zt(roomy)} garde {roomy.lots_dispo} lots disponibles : vous pourrez y trouver un lot voisin plus tard.")
    return out


def hypotheses(s: dict, sector: str | None = None) -> str:
    parts = []
    if s.get("surface"):
        parts.append(f"une superficie d'environ {fmt(s['surface'])} m²")
    elif s.get("surface_min") or s.get("surface_max"):
        parts.append("la fourchette de superficie indiquée")
    if s.get("budget_total"):
        parts.append(f"un budget terrain de {fmt(s['budget_total'])} DT au maximum")
    if s.get("near"):
        parts.append("la proximité " + " et ".join(COM_FR.get(n, n) for n in s["near"]))
    if not s.get("gouvs") and not s.get("zones"):
        parts.append("toutes les régions")
    base = "Hypothèses : j'ai retenu " + (", ".join(parts) if parts else "vos critères") + "."
    ask = []
    if not sector:
        ask.append("votre activité")
    if not s.get("budget_total"):
        ask.append("votre budget")
    if not s.get("near"):
        ask.append("vos besoins (port, autoroute, eau, gaz)")
    return base + (f" Précisez {', '.join(ask)} et je recalcule le meilleur choix." if ask else "")


# --------------------------------------------------------------------------- budget
def budget_plan(budget: float, gouvs: list[int] | None, near: list[str] | None, zt: Callable, lt: Callable
                ) -> tuple[list[tools.LotHit], list[str]]:
    zs = [z for z in tools.list_zones(gouvs=gouvs, sort="price", limit=80) if z.prix_m2]
    if near:
        zs = [z for z in zs if all(c in z.distances and z.distances[c][1] <= tools.DEFAULT_NEAR_KM for c in near)] or zs
    opts = []
    for z in zs:
        lots = [l for l in db.lots_disponibles([z.id]) if z.prix_m2 * l.surface <= budget]
        if lots:
            biggest = max(lots, key=lambda l: l.surface)
            opts.append(tools.LotHit(biggest, z))
    opts.sort(key=lambda h: -h.lot.surface)
    lines = [f"[[SEC:budget]]Avec {fmt(budget)} DT pour le terrain, voici ce que vous pouvez acheter (le plus grand lot disponible dans ce budget, par zone) :"]
    picked = opts[:4]
    for h in picked:
        lines.append(f"- {zt(h.zone)} ({gouv(h.zone)}), {h.zone.prix_m2} DT/m² : {lt(h.lot)} de {fmt(h.lot.surface)} m², "
                     f"environ {fmt(total(h))} DT" + (" (zone de développement régional)" if h.zone.dev_regional else "") + ".")
    littoral = next((h for h in opts if not h.zone.dev_regional), None)
    if picked and littoral and littoral not in picked:
        lines.append(f"- Sur le littoral : {lt(littoral.lot)} de {fmt(littoral.lot.surface)} m² à {zt(littoral.zone)}, "
                     f"environ {fmt(total(littoral))} DT.")
    if not picked:
        cheapest = min(zs, key=lambda z: z.prix_m2, default=None)
        if cheapest:
            lines = [f"[[SEC:conseil]]Avec {fmt(budget)} DT, aucun lot disponible n'entre entièrement dans le budget pour ces critères. "
                     f"Le prix le plus bas est {cheapest.prix_m2} DT/m² à {zt(cheapest)} ({gouv(cheapest)}) : "
                     f"ce budget correspond à environ {fmt(budget / cheapest.prix_m2)} m². [[SEC:/]]"]
        return [], lines
    lines.append("[[SEC:conseil]]Conseil : gardez une partie du budget pour la construction, les raccordements et les frais d'acte. "
                 "Une zone de développement régional coûte moins cher au m² et ouvre droit à des avantages de l'État. [[SEC:/]]")
    return picked, lines


# --------------------------------------------------------------------------- comparaison de régions
def compare_regions(gouv_ids: list[int], needs: list[str], zt: Callable) -> tuple[list[int], list[str]]:
    needs = [n for n in needs if n in COM_FR] or ["port", "autoroute"]
    rows = []
    for g in gouv_ids[:4]:
        zs = tools.list_zones(gouvs=[g], sort="price", limit=50)
        if not zs:
            rows.append({"g": g, "zs": []})
            continue
        priced = [z for z in zs if z.prix_m2]
        cheap = priced[0] if priced else zs[0]
        dist = {n: min((z.distances[n][1] for z in zs if n in z.distances), default=None) for n in needs}
        rows.append({"g": g, "zs": zs, "cheap": cheap, "lots": sum(z.lots_dispo for z in zs), "dist": dist,
                     "devreg": any(z.dev_regional for z in zs)})
    lines = ["[[SEC:comparaison]]Comparaison"]
    for r in rows:
        name = tools.gouv_name(r["g"], "fr")
        if not r["zs"]:
            lines.append(f"- {name} : aucune zone avec des lots disponibles actuellement.")
            continue
        d = "; ".join(f"{COM_FR[n].split(' ', 1)[1]} à {fmt(km)} km" for n, km in r["dist"].items() if km is not None)
        # Un fait par segment « ; » : l'interface en fait une pastille chacun
        price = f"dès {r['cheap'].prix_m2} DT/m²" if r["cheap"].prix_m2 else "prix sur demande"
        lines.append(f"- {name} : {price} ; {zt(r['cheap'])} ; {r['lots']} lots disponibles ; {len(r['zs'])} zone(s)" + (f" ; {d}" if d else "")
                     + (" ; zone de développement régional" if r["devreg"] else ""))
    ok = [r for r in rows if r["zs"]]
    if len(ok) >= 2:
        cheapest = min(ok, key=lambda r: r["cheap"].prix_m2 or 1e9)
        most = max(ok, key=lambda r: r["lots"])
        closest = {n: min((r for r in ok if r["dist"].get(n) is not None), key=lambda r: r["dist"][n], default=None) for n in needs}
        lines.append("[[SEC:conseils]]Mon conseil")
        lines.append(f"- Si le prix compte le plus : {tools.gouv_name(cheapest['g'], 'fr')} ({zt(cheapest['cheap'])}).")
        for n, r in closest.items():
            if r:
                lines.append(f"- Si la proximité {COM_FR[n]} compte le plus : {tools.gouv_name(r['g'], 'fr')}.")
        if most is not cheapest:
            lines.append(f"- Pour avoir le plus de choix de lots : {tools.gouv_name(most['g'], 'fr')} ({most['lots']} lots).")
        # Choix global : prix, puis accès, puis choix de lots (rangs additionnés)
        def rank(key, rev=False):
            vals = sorted(ok, key=key, reverse=rev)
            return {id(r): i for i, r in enumerate(vals)}
        rp = rank(lambda r: r["cheap"].prix_m2 or 1e9)
        rl = rank(lambda r: r["lots"], rev=True)
        ra = [rank(lambda r, n=n: r["dist"].get(n) if r["dist"].get(n) is not None else 1e9) for n in needs]
        score = {id(r): 2 * rp[id(r)] + rl[id(r)] + sum(a[id(r)] for a in ra) for r in ok}
        win = min(ok, key=lambda r: score[id(r)])
        lines.append(f"[[SEC:verdict]]Au total, mon choix serait {tools.gouv_name(win['g'], 'fr')}, avec {zt(win['cheap'])} comme point de départ. [[SEC:/]]")
    zids = [r["cheap"].id for r in ok]
    return zids, lines


# --------------------------------------------------------------------------- secteur
def sector_paths(needs: list[str], gouvs: list[int] | None, zt: Callable) -> list[str]:
    lines = []
    main = next((n for n in needs if n in ("port", "aeroport", "autoroute")), None)
    if main:
        z = tools.list_zones(gouvs=gouvs, near=main, limit=1)
        if z and main in z[0].distances:
            lines.append(f"- Scénario « logistique d'abord » : {zt(z[0])} ({gouv(z[0])}), à {fmt(z[0].distances[main][1])} km {COM_FR[main]}"
                         + (f", {z[0].prix_m2} DT/m²" if z[0].prix_m2 else "") + ".")
    cheap = tools.list_zones(gouvs=gouvs, sort="price", dev_regional=True, limit=1) or tools.list_zones(gouvs=gouvs, sort="price", limit=1)
    if cheap and cheap[0].prix_m2:
        c = cheap[0]
        extra = f", à {fmt(c.distances[main][1])} km {COM_FR[main]}" if main and main in c.distances else ""
        lines.append(f"- Scénario « coût d'abord » : {zt(c)} ({gouv(c)}), {c.prix_m2} DT/m²{extra}"
                     + (" — zone de développement régional, avec avantages de l'État" if c.dev_regional else "") + ".")
    if len(lines) == 2 and main and z and cheap and z[0].id == cheap[0].id:
        c = cheap[0]
        return [f"[[SEC:verdict]]Bon point : {zt(c)} ({gouv(c)}) réunit les deux critères, le prix le plus bas de la sélection "
                f"et l'accès le plus court {COM_FR[main]}" + (" ; c'est aussi une zone de développement régional, avec avantages de l'État." if c.dev_regional else ".") + " [[SEC:/]]"]
    if len(lines) == 2:
        lines.insert(0, "[[SEC:scenarios]]Deux scénarios possibles pour votre projet")
        lines.append("Si vous exportez beaucoup, le premier scénario réduit les coûts de transport ; si votre marché est local "
                     "ou votre budget serré, le second réduit l'investissement de départ. [[SEC:/]]")
    return lines


# --------------------------------------------------------------------------- question ouverte
def open_answer(question: str, pivot_fr: str | None, docs: list[str]) -> str | None:
    """Réponse argumentée (hypothèses + conseils) à une question hors des cas prévus, appuyée sur
    les extraits de l'AFI. Tout nombre de la réponse doit figurer dans les extraits, sinon refus."""
    from app.core.security import as_data_block
    from app.engines.llm import llm
    if not llm().available:
        return None
    ctx = "\n\n".join(d[:1200] for d in docs[:3])
    prompt = (
        "Tu es Dalila, conseillère de l'Agence Foncière Industrielle (AFI, Tunisie), qui vend des terrains industriels "
        "viabilisés dans des zones industrielles. Un investisseur pose une question que nos fiches ne couvrent pas exactement.\n"
        "Réponds en FRANÇAIS, en 3 à 6 lignes courtes :\n"
        "- commence par la réponse directe la plus probable, formulée comme une hypothèse si tu n'es pas sûre ;\n"
        "- donne ensuite 2 ou 3 conseils concrets (le meilleur choix, ce qu'il faut vérifier, à qui s'adresser : AFI, APII, "
        "APIA, ANPE, municipalité) ;\n"
        "- termine en proposant de vérifier le point précis avec l'AFI.\n"
        "Si la question n'a aucun rapport avec l'investissement industriel, les terrains, les zones industrielles, l'AFI ou "
        "les démarches d'un investisseur, réponds exactement : HORS_SUJET\n"
        "Interdits : inventer un chiffre, un prix, un délai, une loi ou un article ; affirmer une règle qui n'est pas dans les extraits. "
        "N'écris AUCUN nombre qui n'apparaît pas dans les extraits.\n"
        + as_data_block("QUESTION", question)
        + (as_data_block("QUESTION_EN_FRANCAIS", pivot_fr) if pivot_fr else "")
        + as_data_block("EXTRAITS_AFI", ctx or "(aucun extrait pertinent)")
    )
    out = llm().generate(prompt, max_tokens=700)
    if not out or "HORS_SUJET" in out:
        return None
    allowed = set(re.findall(r"\d+", ctx + " " + question + " " + (pivot_fr or "")))
    if any(n not in allowed for n in re.findall(r"\d+", out)):
        return None      # chiffre non justifié : on préfère orienter vers l'AFI
    return out.strip()
