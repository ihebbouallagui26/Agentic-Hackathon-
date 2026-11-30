"""Mesure de la reconnaissance vocale (livrable : erreurs de reconnaissance, BNF3).

Entrée : un dossier contenant des paires `xxx.wav` (16 kHz mono) + `xxx.txt` (transcription de
référence), et la langue. Pour chaque fichier : envoi au service /api/voix/stt, calcul du taux
d'erreur de mots (WER, distance d'édition sur les mots normalisés) et du temps de réponse.

Usage : python scripts/wer.py dossier_audio tn [http://127.0.0.1:8000]
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.lang.text import norm  # noqa: E402


def wer(ref: str, hyp: str) -> float:
    r, h = norm(ref).split(), norm(hyp).split()
    d = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1):
        d[i][0] = i
    for j in range(len(h) + 1):
        d[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(r)][len(h)] / max(1, len(r))


def main(folder: str, lang: str, base: str = "http://127.0.0.1:8000") -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for wav in sorted(Path(folder).glob("*.wav")):
        ref = wav.with_suffix(".txt").read_text(encoding="utf-8").strip()
        t0 = time.time()
        r = httpx.post(f"{base}/api/voix/stt", files={"audio": (wav.name, wav.read_bytes(), "audio/wav")},
                       data={"lang": lang}, timeout=30).json()
        dt = time.time() - t0
        hyp = r.get("text", "")
        rows.append((wav.name, wer(ref, hyp), dt, ref, hyp))
        print(f"{wav.name:25s} WER={rows[-1][1]:.2%} {dt:.2f}s | réf: {ref} | reconnu: {hyp}")
    if rows:
        print(f"\nWER moyen {statistics.mean(r[1] for r in rows):.2%} ; temps moyen {statistics.mean(r[2] for r in rows):.2f}s (cible ≤ 4 s)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
