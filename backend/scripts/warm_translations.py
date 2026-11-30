"""Préchauffe le cache de traductions verrouillées (fiches de service, explications des secteurs).

Après ce script, ces textes s'affichent dans les 8 langues sans appel au moteur d'IA : réponse
plus rapide, identique d'une fois à l'autre (BNF13), et démonstration insensible à une
saturation de l'API. Les traductions restent contrôlées (aucun chiffre ajouté ou perdu).

Usage : python scripts/warm_translations.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app.agent import tools  # noqa: E402
from app.data import store  # noqa: E402
from app.engines.llm import llm  # noqa: E402
from app.semantic.lexicon_data import CONCEPTS, ORGANISMES  # noqa: E402

VARIANTS = [("tn", "latn"), ("tn", "arab"), ("ar", "arab"), ("en", "latn"), ("de", "latn"), ("tr", "latn"),
            ("dz", "latn"), ("dz", "arab"), ("ly", "latn"), ("ly", "arab")]

texts: list[str] = []
for svc in [k for k in CONCEPTS if k.startswith("svc_")]:
    combos = [(None, "conditions")]
    if svc == "svc_acquisition":
        combos = [(d, w) for d in (True, False, None) for w in ("conditions", "pieces")]
    elif svc == "svc_enchere":
        combos = [(None, "conditions"), (None, "pieces")]
    for devreg, want in combos:
        texts.append(tools.service_card(svc, devreg=devreg, want=want)["details"])
for c in CONCEPTS.values():
    for why in c.get("why", {}).values():
        texts.append("  " + why)
for o in ORGANISMES.values():
    texts.append("  " + o["role"])
texts = list(dict.fromkeys(t for t in texts if t.strip()))

if not llm().available:
    sys.exit("Aucun moteur d'IA configuré (GEMINI_API_KEY) : rien à préchauffer.")
ok = fail = cached = 0
t0 = time.time()
for i, text in enumerate(texts, 1):
    for lang, script in VARIANTS:
        if store.translation_get(text, f"{lang}-{script}"):
            cached += 1
            continue
        out, why = llm().translate_locked(text, lang, script)
        if out:
            ok += 1
        else:
            fail += 1
            print(f"  ✗ [{lang}-{script}] {why} : {text[:60]!r}")
    print(f"{i}/{len(texts)} textes — {ok} traduits, {cached} déjà en cache, {fail} rejetés ({time.time() - t0:.0f}s)")
print("Terminé. Les rejets (contrôle des chiffres) gardent le texte français avec mention ; relancer pour réessayer.")
