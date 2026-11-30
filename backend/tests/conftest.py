import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


@pytest.fixture(autouse=True)
def _pas_de_gemini_stt_reel(monkeypatch):
    """Les tests n'appellent jamais Gemini pour la reconnaissance vocale (réseau, quota) ; test_stt_gemini le réactive."""
    from app.engines import speech
    monkeypatch.setitem(speech._cfg(), "gemini_stt", False)
