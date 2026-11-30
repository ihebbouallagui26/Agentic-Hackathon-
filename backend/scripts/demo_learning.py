"""Démonstration de la boucle d'apprentissage (BF18, BF19, BF21, BNF18) contre le serveur lancé.

Scénario :
 1. « n7eb blasa f Sfax » (blasa = un emplacement, un terrain, en tunisien) n'est pas compris.
 2. Un seul visiteur répète 3 fois le mot puis reformule : AUCUN ajout (une seule conversation).
 3. Trois visiteurs distincts butent sur « blasa » puis reformulent avec « terrain ».
 4. Cycle d'apprentissage : contrôles automatiques -> publication -> nouvelle version du graphe.
 5. La question d'origine est maintenant comprise. 6. Annulation par l'agent de l'AFI -> plus utilisée.

Usage : python scripts/demo_learning.py [http://127.0.0.1:8000]
"""
from __future__ import annotations

import os
import sys
import uuid

import httpx
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
ADMIN = {"X-Admin-Token": os.environ.get("DALILA_ADMIN_TOKEN", "")}
Q = "n7eb blasa kbira"


def ask(msg: str, sid: str) -> dict:
    return httpx.post(f"{BASE}/carte/chatbot", json={"message": msg, "session_id": sid}, timeout=60).json()


def show(label: str, r: dict) -> None:
    print(f"  [{label}] intention={r['intent']} source={r['source']} | {r['message'].splitlines()[0][:110]}")


print("1) Avant apprentissage")
show("avant", ask(Q, "demo-" + uuid.uuid4().hex[:6]))

print("\n2) Tentative d'influence par UN seul visiteur (même conversation)")
sid = "demo-solo-" + uuid.uuid4().hex[:6]
for _ in range(3):
    ask("n7eb blasa", sid)
    ask("n7eb terrain", sid)
r = httpx.post(f"{BASE}/api/admin/apprendre", headers=ADMIN, timeout=120).json()
print("  cycle :", r, "-> aucun ajout attendu (une seule conversation)")

print("\n3) Trois visiteurs distincts")
for i in range(3):
    s = f"demo-v{i}-" + uuid.uuid4().hex[:6]
    show(f"visiteur {i + 1} échec", ask("n7eb blasa kbira", s))
    show(f"visiteur {i + 1} reformule", ask("n7eb terrain kbir", s))

print("\n4) Cycle d'apprentissage automatique")
r = httpx.post(f"{BASE}/api/admin/apprendre", headers=ADMIN, timeout=120).json()
print("  ", r)
journal = httpx.get(f"{BASE}/api/admin/journal", headers=ADMIN).json()
last = next((j for j in journal if j["label"] == "blasa"), None)
if last:
    import json
    print(f"  journal #{last['id']} : {last['label']} -> {last['concept']} ({last['lang']}) statut={last['status']} version={last['graph_version']}")
    for c in json.loads(last["checks"]):
        print(f"     {'✅' if c['ok'] else '❌'} {c['controle']} {c.get('detail') or ''}")

print("\n5) Après apprentissage")
show("après", ask(Q, "demo-" + uuid.uuid4().hex[:6]))

if last and last["status"] == "published" and "--keep" not in sys.argv:
    print("\n6) Annulation a posteriori par l'agent de l'AFI")
    httpx.post(f"{BASE}/api/admin/journal/{last['id']}/annuler", headers=ADMIN)
    show("après annulation", ask(Q, "demo-" + uuid.uuid4().hex[:6]))
