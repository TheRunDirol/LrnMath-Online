"""Pet artwork stays available in source and frozen Desktop builds."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from ui.pet_assets import _IMAGES, pet_image_path, pet_pixmap
from ui.pet_chat import PetChatDialog
from ui.startup_splash import StartupSplash


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("pet_name", tuple(_IMAGES))
def test_each_pet_svg_loads_as_a_visible_pixmap(app, pet_name):
    path = pet_image_path(pet_name)
    pixmap = pet_pixmap(pet_name, 88)

    assert path.is_file()
    assert pixmap.size().width() == 88
    assert pixmap.size().height() == 88
    assert not pixmap.isNull()
    assert not pixmap.toImage().isNull()


def test_pet_images_resolve_from_pyinstaller_meipass(monkeypatch, tmp_path, app):
    image_dir = tmp_path / "website" / "static" / "images"
    image_dir.mkdir(parents=True)
    source = Path(__file__).resolve().parents[1] / "website" / "static" / "images" / "lumi.svg"
    (image_dir / "lumi.svg").write_bytes(source.read_bytes())
    monkeypatch.setattr("ui.pet_assets.sys._MEIPASS", str(tmp_path), raising=False)

    assert pet_image_path("Луми") == image_dir / "lumi.svg"
    assert not pet_pixmap("Луми", 48).isNull()


@pytest.mark.parametrize("pet_name", tuple(_IMAGES))
def test_startup_splash_and_chat_show_the_selected_pet(app, pet_name):
    splash = StartupSplash()
    splash.stage("Загружаем…", pet_name)
    assert not splash.pet.pixmap().isNull()
    assert splash._pet_name == pet_name

    chat = PetChatDialog(pet_name)
    assert not chat.pet_image.pixmap().isNull()
    chat.set_pet_name("Пиксель")
    assert not chat.pet_image.pixmap().isNull()
    assert chat.title_label.text() == "Пиксель"
    chat.close()
    splash.close()


def test_all_pet_artwork_is_declared_as_pyinstaller_data():
    root = Path(__file__).resolve().parents[1]
    spec = (root / "LrnMath.spec").read_text(encoding="utf-8")
    assert '("website/static/images", "website/static/images")' in spec
    for filename in _IMAGES.values():
        assert (root / "website" / "static" / "images" / filename).is_file()
