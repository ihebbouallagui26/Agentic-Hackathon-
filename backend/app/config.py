"""Chargement de la configuration (config.yaml) et des secrets (.env)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

# Organisation du projet :
#   dalila-agent/            ROOT      — config.yaml, .env, data/ (bases, graphe), docs/
#   dalila-agent/backend/    BACKEND   — code Python (app/), tests/, scripts/, eval/
#   dalila-agent/frontend/   FRONTEND  — application React (Vite) : src/, index.html, package.json
#     frontend/dist/         DIST      — application React compilée (npm run build), servie par FastAPI
#     frontend/static/       STATIC    — pages historiques, images, maquettes, envois (servis sous /static/…)
BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent
FRONTEND = ROOT / "frontend"
STATIC = FRONTEND / "static"
DIST = FRONTEND / "dist"
load_dotenv(ROOT / ".env")


class Settings(dict):
    """Dictionnaire avec accès par chemin pointé : settings.get_path('engines.llm.provider')."""

    def get_path(self, path: str, default=None):
        cur = self
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur


@lru_cache
def settings() -> Settings:
    path = Path(os.environ.get("DALILA_CONFIG", ROOT / "config.yaml"))
    with open(path, encoding="utf-8") as f:
        return Settings(yaml.safe_load(f))


def secret(name: str) -> str | None:
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None


def data_path(rel: str) -> Path:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    return p
