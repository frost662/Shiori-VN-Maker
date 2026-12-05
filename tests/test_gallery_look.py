"""The gallery's look: card size and corners, the background and the colours."""
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from vnmaker.extras import THUMB, GalleryPanel, thumbnail  # noqa: E402
from vnmaker.ui_config import DEFAULT_GALLERY_OPTIONS, clean_gallery_options  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


class _Project:
    def asset_path(self, rel):
        return SAMPLE / rel


def test_gallery_options_have_safe_defaults_and_clamp_bad_values():
    assert clean_gallery_options(None) == DEFAULT_GALLERY_OPTIONS
    opts = clean_gallery_options({"card_scale": 10, "card_radius": 99, "background_color": "#ABCDEF",
                                  "card_color": "red", "heading_color": "", "background_image": " assets/station.png "})
    assert opts["card_scale"] == 50
    assert opts["card_radius"] == 40
    assert opts["background_color"] == "#abcdef"
    assert opts["card_color"] == DEFAULT_GALLERY_OPTIONS["card_color"]  # not a colour: default kept
    assert opts["heading_color"] == ""  # empty means the story's accent
    assert opts["background_image"] == "assets/station.png"
    assert clean_gallery_options({"card_scale": 300})["card_scale"] == 100


def test_card_corners_are_rounded_and_the_frame_is_drawn(qapp):
    square = thumbnail(SAMPLE / "assets/station.png", locked=True, radius=0, frame="#00ff00")
    round_ = thumbnail(SAMPLE / "assets/station.png", locked=True, radius=30, frame="#00ff00")
    assert square.size() == THUMB
    assert round_.toImage().pixelColor(0, 0).alpha() == 0       # corner cut away
    assert square.toImage().pixelColor(0, 0).alpha() == 255     # square corner filled
    assert round_.toImage().pixelColor(THUMB.width() // 2, 10).green() > 200  # the frame colour


def test_gallery_uses_its_background_colour(qapp):
    host = QWidget()
    host.resize(800, 500)
    options = clean_gallery_options({"background_color": "#ff0000", "title": "Gallery"})
    panel = GalleryPanel(_Project(), [], set(), options)
    panel.setParent(host)
    panel.setGeometry(host.rect())
    panel.show()
    qapp.processEvents()
    pixel = panel.grab().toImage().pixelColor(2, panel.height() // 2)
    assert QColor(pixel) == QColor("#ff0000")


def test_gallery_background_picture_covers_the_panel(qapp):
    options = clean_gallery_options({"background_image": "assets/station.png"})
    panel = GalleryPanel(_Project(), [], set(), options)
    panel.resize(800, 500)
    qapp.processEvents()
    image = panel.grab().toImage()
    assert not image.isNull()
    assert panel._backdrop.isNull() is False


def test_the_gallery_editor_saves_the_look_it_shows(qapp, tmp_path):
    from vnmaker.editor.document import Document
    from vnmaker.editor.title_ui import GalleryTab

    work = tmp_path / "story"
    shutil.copytree(SAMPLE, work)
    doc = Document.open(work / "story.vnproj")
    tab = GalleryTab(doc, [], clean_gallery_options(None))
    tab.card_scale.setValue(70)
    tab.card_radius.setValue(20)
    tab.card_colour.set_value("#112233")
    tab.background_colour.set_value("#334455")
    tab.button_colour.set_value("#ff00aa")
    got = tab.options_result()
    assert got["card_scale"] == 70
    assert got["card_radius"] == 20
    assert got["card_color"] == "#112233"
    assert got["background_color"] == "#334455"
    assert got["accent_color"] == "#ff00aa"
    assert got["heading_color"] == ""  # still the story's accent, so it follows the accent
    assert got["background_image"] == ""
    tab.heading_colour.set_value("#123456")
    assert tab.options_result()["heading_color"] == "#123456"
    tab._standard_look()
    assert tab.options_result()["card_scale"] == DEFAULT_GALLERY_OPTIONS["card_scale"]


def test_the_live_preview_draws_the_gallery_at_story_size(qapp, tmp_path):
    from PySide6.QtCore import QSize

    from vnmaker.extras import render_gallery_preview

    picture = render_gallery_preview(_Project(), [], clean_gallery_options(None), "#e8799b",
                                     QSize(1280, 720))
    assert picture.size() == QSize(1280, 720)
    assert not picture.isNull()
