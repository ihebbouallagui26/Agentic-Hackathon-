"""Bouton « Mettre à jour les données AFI » : un export SQL devient une nouvelle version, contrôlée avant usage."""
from pathlib import Path

import pytest

from app.data import importer

DUMP = Path(__file__).resolve().parents[3] / "Dalila use case 1" / "afi.sql"
pytestmark = pytest.mark.skipif(not DUMP.exists(), reason="export afi.sql absent")


@pytest.fixture
def bac(tmp_path, monkeypatch):
    """Dossier data isolé contenant une copie de la base d'origine."""
    ref = tmp_path / "afi.db"
    importer.convertir(DUMP.read_text(encoding="utf-8"), ref)
    monkeypatch.setattr(importer, "DATA", tmp_path)
    monkeypatch.setattr(importer, "ACTIVE", tmp_path / "afi_active.txt")
    monkeypatch.setattr(importer, "_defaut", lambda: ref)
    monkeypatch.setattr(importer, "_basculer", lambda p: importer.ACTIVE.write_text(p.name, encoding="utf-8"))
    monkeypatch.setattr(importer, "_journal", lambda *a: None)
    return tmp_path


def test_import_valide_cree_une_version_et_bascule(bac):
    text = DUMP.read_text(encoding="utf-8")
    r = importer.importer(text.encode("utf-8"), "afi.sql")
    assert r["apres"]["zones"] == r["avant"]["zones"] > 0
    assert importer.chemin_actif().name == r["fichier"] != "afi.db"


def test_colonnes_personnelles_videes(bac):
    import sqlite3
    c = sqlite3.connect(bac / "afi.db")
    assert c.execute("SELECT COUNT(*) FROM lots WHERE LOT_PROMOTEUR IS NOT NULL OR LOT_INV_ID IS NOT NULL").fetchone()[0] == 0


def test_import_incomplet_refuse_et_version_inchangee(bac):
    text = DUMP.read_text(encoding="utf-8")
    cut = text[: text.index("CREATE TABLE `lots`")]          # export tronqué : plus de table des lots
    with pytest.raises(importer.ImportRefuse, match="lots"):
        importer.importer(cut.encode("utf-8"), "afi.sql")
    assert importer.chemin_actif().name == "afi.db"
    assert not list(bac.glob("afi_tmp*"))


def test_fichier_qui_n_est_pas_un_export(bac):
    with pytest.raises(importer.ImportRefuse):
        importer.importer(b"bonjour", "notes.sql")
    with pytest.raises(importer.ImportRefuse):
        importer.importer(b"CREATE TABLE x", "image.png")


def test_restaurer_une_version_precedente(bac):
    r = importer.importer(DUMP.read_bytes(), "afi.sql")
    assert importer.chemin_actif().name == r["fichier"]
    importer.restaurer("afi.db")
    assert importer.chemin_actif().name == "afi.db"
    with pytest.raises(importer.ImportRefuse):
        importer.restaurer("../agent.db")
