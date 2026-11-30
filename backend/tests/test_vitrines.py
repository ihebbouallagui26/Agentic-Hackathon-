"""Vitrines 3D : contrôle des fichiers déposés et données renvoyées à la carte (base et dossier temporaires)."""
import sqlite3

import pytest

from app.data import store, vitrines

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


@pytest.fixture(autouse=True)
def isole(tmp_path, monkeypatch):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(store.SCHEMA)
    monkeypatch.setattr(store, "_conn", c)
    monkeypatch.setattr(vitrines, "UPLOADS", tmp_path / "lots")


def test_images_acceptees_et_rangees_par_espace():
    vitrines.enregistrer(7, 1, "Usine type", "usine", "desc")
    vitrines.ajouter_image(7, JPEG, "stockage", "Racks")
    vitrines.ajouter_image(7, PNG, "exterieur", None)
    v = vitrines.get(7)
    assert v["titre"] == "Usine type" and v["type_libelle"] == "Usine"
    assert [m["espace"] for m in v["medias"]] == ["exterieur", "stockage"]   # ordre des espaces
    assert all(m["url"].startswith("/static/uploads/lots/7/") for m in v["medias"])
    assert vitrines.lots_avec_vitrine() == {7}


@pytest.mark.parametrize("data", [b"<html>pas une image</html>", b"GIF89a" + b"0" * 10, b"RIFF0000AVI "])
def test_fichiers_non_image_refuses(data):
    with pytest.raises(vitrines.Refus):
        vitrines.ajouter_image(7, data, "exterieur", None)


def test_taille_et_format_du_modele():
    with pytest.raises(vitrines.Refus):
        vitrines.definir_modele(7, 1, b"pas un glb")
    url = vitrines.definir_modele(7, 1, b"glTF" + b"\x00" * 32)
    assert url.endswith(".glb") and vitrines.get(7)["modele_url"] == url
    vitrines.retirer_modele(7)
    assert vitrines.get(7)["modele_url"] is None


def test_espace_inconnu_et_suppression():
    r = vitrines.ajouter_image(9, JPEG, "salle-secrete", "x" * 500)
    m = vitrines.get(9)["medias"][0]
    assert m["espace"] == "exterieur" and len(m["legende"]) <= 160
    assert vitrines.supprimer_media(r["id"]) and vitrines.get(9) is None
