"""Jeu de test et tableau de mesures (livrable : exactitude, langues, cohérence, temps de réponse).

Mesures :
- langue détectée (BF1), concepts compris (BF17), intention choisie (BF4/BF22) ;
- exactitude des chiffres (BNF1) : chaque nombre de la réponse doit exister dans la base
  de l'AFI ou dans les fiches ; on vérifie aussi les faits attendus (frais, contact) ;
- cohérence entre langues (BNF13) : même groupe de questions -> mêmes zones/lots et mêmes faits ;
- temps de réponse (BNF2).
"""
from __future__ import annotations

import json
import re
import statistics
import time
import uuid
from pathlib import Path

from app.config import BACKEND, ROOT
from app.core.numlock import facts_of

TESTSET = BACKEND / "eval" / "testset.json"


def load_testset() -> list[dict]:
    return json.loads(TESTSET.read_text(encoding="utf-8"))


def _ids(text: str) -> list[str]:
    return sorted(set(re.findall(r"\[\[(?:ZONE|LOT):(\d+):", text)))


def run(cases: list[dict] | None = None, label: str = "evaluation") -> dict:
    from app.agent.agent import agent
    from app.data import store
    cases = cases or load_testset()
    rows, groups = [], {}
    for c in cases:
        sid = "eval-" + uuid.uuid4().hex[:8]
        # Le jeu mesure la recherche elle-même : on simule un client dont le projet est déjà connu (mémoire),
        # sinon chaque question de lots commencerait par « parlez-moi de votre projet » (testé à part).
        store.session_set(sid, {"project": {"type": "usine"}})
        t0 = time.time()
        r = agent().handle(c["q"], sid)
        dt = time.time() - t0
        text = r["message"]
        row = {"id": c["id"], "q": c["q"], "lang_expected": c.get("lang"), "lang": r["lang"], "intent": r["intent"],
               "latency_s": round(dt, 2), "source": r["source"]}
        row["lang_ok"] = c.get("lang") is None or r["lang"] == c["lang"]
        if c.get("script"):
            row["lang_ok"] = row["lang_ok"] and r["script"] == c["script"]
        from app.semantic.linker import link
        found = set(link(c["q"]).keys())
        row["concepts_ok"] = set(c.get("expect_concepts", [])) <= found or bool(set(c.get("expect_concepts", [])) <= set(re.findall(r"'(\w+)'", " ".join(r["steps"][:1]))))
        row["intent_ok"] = not c.get("expect_intent") or r["intent"] in c["expect_intent"]
        row["facts_ok"] = all(f in text for f in c.get("expect_facts", []) + c.get("expect_text", [])) and \
            not any(f in text for f in c.get("forbid_text", []))
        row["numbers_ok"] = numbers_grounded(text)
        row["ids"] = _ids(text)
        row["facts"] = facts_of(re.sub(r"\[\[CHOIX:[^\]]*\]\]", "", text))
        rows.append(row)
        if c.get("group"):
            groups.setdefault(c["group"], []).append(row)
    consistency = {}
    for g, rs in groups.items():
        ref = rs[0]["ids"]
        consistency[g] = all(r["ids"] == ref for r in rs)
    n = len(rows)
    summary = {
        "label": label, "n": n,
        "langue_%": round(100 * sum(r["lang_ok"] for r in rows) / n, 1),
        "concepts_%": round(100 * sum(r["concepts_ok"] for r in rows) / n, 1),
        "intention_%": round(100 * sum(r["intent_ok"] for r in rows) / n, 1),
        "faits_attendus_%": round(100 * sum(r["facts_ok"] for r in rows) / n, 1),
        "chiffres_exacts_%": round(100 * sum(r["numbers_ok"] for r in rows) / n, 1),
        "coherence_langues_%": round(100 * sum(consistency.values()) / max(1, len(consistency)), 1),
        "temps_moyen_s": round(statistics.mean(r["latency_s"] for r in rows), 2),
        "temps_max_s": round(max(r["latency_s"] for r in rows), 2),
        "par_langue": {},
    }
    for lang in sorted({r["lang_expected"] for r in rows if r["lang_expected"]}):
        rs = [r for r in rows if r["lang_expected"] == lang]
        summary["par_langue"][lang] = round(100 * sum(r["lang_ok"] and r["intent_ok"] for r in rs) / len(rs), 1)
    store.execute("INSERT INTO metrics (ts, label, data) VALUES (?,?,?)",
                  (time.time(), label, json.dumps({"summary": summary, "consistency": consistency}, ensure_ascii=False)))
    return {"summary": summary, "consistency": consistency, "rows": rows}


_ALLOWED_CACHE: set[str] | None = None


def _allowed_numbers() -> set[str]:
    """Tous les nombres présents dans les données de l'AFI (zones, lots, commodités, fiches)."""
    global _ALLOWED_CACHE
    if _ALLOWED_CACHE is None:
        from app.data import db
        nums = set()
        for z in db.zones().values():
            for v in (z.id, z.prix_m2, z.sup_total, z.sup_amenagee, z.lots_dispo, z.surface_dispo):
                if v is not None:
                    nums.add(str(int(v)))
            for _, km in z.distances.values():
                nums.add(_n(km))
            for val in z.reseaux.values():
                nums |= set(re.findall(r"\d+", val))
            for d in z.documents:
                nums |= set(re.findall(r"\d+", d["fichier"]))
        for (lid, num, s) in db.conn().execute("SELECT LOT_ID, LOT_NUM, LOT_SUP_LOTIS FROM lots"):
            nums |= {str(lid), str(s)} | set(re.findall(r"\d+", str(num)))
        for k in db.connaissances():
            nums |= set(re.findall(r"\d+", k["reponse"]))
        for s in db.sources_extraits():
            nums |= set(re.findall(r"\d+", s["contenu"] or ""))
        from app.config import settings
        nums |= set(re.findall(r"\d+", settings().get_path("app.contact", "")))
        nums |= {"2", "3", "4", "5", "8", "40", "2000", "5000", "1", "0"}  # libellés des boutons / gabarits
        _ALLOWED_CACHE = nums
    return _ALLOWED_CACHE


def _n(x: float) -> str:
    return str(int(x)) if float(x) == int(x) else str(x)


def ungrounded_numbers(text: str) -> list[str]:
    """BNF1 : nombres affichés qui ne proviennent ni des données de l'AFI ni d'un gabarit."""
    allowed = _allowed_numbers()
    body = re.sub(r"\[\[CHOIX:[^\]]*\]\]", "", text)
    bad = []
    for raw in re.findall(r"\d[\d  .,]*\d|\d", body):
        n = re.sub(r"[  ]", "", raw).rstrip(".,")
        candidates = {n, n.replace(",", "."), n.split(".")[0], n.split(",")[0]}
        if any(c in allowed for c in candidates):
            continue
        # numéro de téléphone ou liste « 71 124 260 » : chaque groupe doit être connu
        groups = [g for g in re.split(r"[\s .,]+", raw.strip()) if g]
        if groups and all(g in allowed for g in groups):
            continue
        bad.append(raw)
    return bad


def numbers_grounded(text: str) -> bool:
    return not ungrounded_numbers(text)


def print_table(result: dict) -> None:
    s = result["summary"]
    print(f"\n=== Tableau de mesures : {s['label']} ({s['n']} questions) ===")
    for k in ("langue_%", "concepts_%", "intention_%", "faits_attendus_%", "chiffres_exacts_%", "coherence_langues_%", "temps_moyen_s", "temps_max_s"):
        print(f"  {k:22s} {s[k]}")
    print("  par langue (langue+intention ok) :", s["par_langue"])
    print("  cohérence par groupe :", result["consistency"])
    bad = [r for r in result["rows"] if not (r["lang_ok"] and r["concepts_ok"] and r["intent_ok"] and r["facts_ok"] and r["numbers_ok"])]
    for r in bad:
        print(f"  ✗ {r['id']:16s} lang={r['lang']}({r['lang_ok']}) intent={r['intent']}({r['intent_ok']}) "
              f"concepts={r['concepts_ok']} faits={r['facts_ok']} chiffres={r['numbers_ok']}")


def write_markdown(result: dict, path: Path | None = None) -> Path:
    """Livrable « tableau de mesures » (docs/MESURES.md)."""
    s = result["summary"]
    path = path or ROOT / "docs" / "MESURES.md"
    path.parent.mkdir(exist_ok=True)
    lines = [f"# Tableau de mesures — {s['label']}", "",
             f"Jeu de test : `eval/testset.json`, {s['n']} questions dans les 8 langues (dont arabizi tunisien et algérien). "
             f"Généré le {time.strftime('%d/%m/%Y %H:%M')} par `python -m app.learning.evaluate`.", "",
             "| Mesure | Résultat | Cible du cahier des charges |", "|---|---|---|",
             f"| Langue détectée (BF1) | {s['langue_%']} % | — |",
             f"| Concepts reconnus (BF17) | {s['concepts_%']} % | — |",
             f"| Bonne action choisie (BF4, BF22) | {s['intention_%']} % | — |",
             f"| Faits attendus présents (frais, contact, organisme) | {s['faits_attendus_%']} % | — |",
             f"| Chiffres issus des données AFI (BNF1) | {s['chiffres_exacts_%']} % | 100 % |",
             f"| Mêmes zones et lots dans toutes les langues (BNF13) | {s['coherence_langues_%']} % | 100 % |",
             f"| Temps de réponse moyen à l'écrit (BNF2) | {s['temps_moyen_s']} s | ≤ 35 s |",
             f"| Temps de réponse maximal | {s['temps_max_s']} s | ≤ 35 s |", "",
             "## Par langue (langue + action correctes)", "", "| Langue | % |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in s["par_langue"].items()]
    lines += ["", "## Cohérence entre langues (BNF13)", "", "| Groupe de questions | Mêmes zones/lots |", "|---|---|"]
    lines += [f"| {g} | {'oui' if ok else 'non'} |" for g, ok in result["consistency"].items()]
    lines += ["", "## Détail", "", "| id | langue attendue | détectée | intention | chiffres OK | temps (s) |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['lang_expected']} | {r['lang']} | {r['intent']} | {'oui' if r['numbers_ok'] else 'NON'} | {r['latency_s']} |" for r in result["rows"]]
    lines += ["", "## Reconnaissance vocale (BNF3)", "",
              "Mesurée dans le navigateur (délai fin de phrase → texte) et affichée dans le back-office, onglet Mesures. "
              "Le taux d'erreur de mots (WER) se mesure avec `scripts/wer.py` sur les enregistrements du jury (fichiers WAV + transcription de référence).", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    res = run(label=sys.argv[1] if len(sys.argv) > 1 else "evaluation")
    print_table(res)
    print("\nÉcrit :", write_markdown(res))
