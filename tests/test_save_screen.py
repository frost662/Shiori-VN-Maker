"""The save and load screen: its options, slots, pages, links, saved pictures and editor tab."""
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QSize, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.player import VNPlayer  # noqa: E402
from vnmaker.saveload import SaveLoadPanel, SlotCard, decode_shot, encode_shot, render_save_preview  # noqa: E402
from vnmaker.ui_config import DEFAULT_SAVE_OPTIONS, clean_save_options  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _slots(count, filled):
    picture = QPixmap(64, 36)
    picture.fill(QColor("#345"))
    return [{"index": i, "number": i + 1, "enabled": i < filled, "time": "2026-12-04 20:52" if i < filled else "",
             "preview": "A line of story" if i < filled else "", "shot": picture if i < filled else None}
            for i in range(count)]


def test_save_options_have_safe_defaults_and_clamp_bad_values():
    assert clean_save_options(None) == DEFAULT_SAVE_OPTIONS
    o = clean_save_options({"columns": 9, "rows": 0, "pages": 99, "card_scale": 10, "card_color": "red",
                            "show_nav": False, "empty_text": "  ", "save_heading": "Keep it"})
    assert o["columns"] == 4 and o["rows"] == 1 and o["pages"] == 10
    assert o["card_scale"] == 50
    assert o["card_color"] == DEFAULT_SAVE_OPTIONS["card_color"]
    assert o["show_nav"] is False
    assert o["empty_text"] == DEFAULT_SAVE_OPTIONS["empty_text"]  # blank text keeps the default
    assert o["save_heading"] == "Keep it"


def test_a_saved_picture_survives_the_save_file(qapp):
    picture = QPixmap(640, 360)
    picture.fill(QColor("#c2456f"))
    text = encode_shot(picture)
    back = decode_shot(text)
    assert back is not None and not back.isNull()
    assert back.width() == 320  # kept small
    assert decode_shot("not a picture") is None
    assert decode_shot(None) is None


def test_clicking_a_filled_slot_chooses_it(qapp):
    panel = SaveLoadPanel("load", _slots(8, filled=2), clean_save_options(None), "#e8799b", ["save", "config"])
    panel.resize(1000, 600)
    panel.show()
    qapp.processEvents()
    chosen = []
    panel.chosen.connect(chosen.append)
    cards = {c.info["index"]: c for c in panel.findChildren(SlotCard)}
    QTest.mouseClick(cards[1], Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))
    QTest.mouseClick(cards[5], Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))  # empty: cannot load it
    assert chosen == [1]
    panel.hide()


def test_pages_show_their_slots_and_the_page_buttons_switch_them(qapp):
    options = clean_save_options({"columns": 2, "rows": 2, "pages": 3})
    panel = SaveLoadPanel("save", _slots(12, filled=0), options, "#e8799b", [])
    assert len(panel.page_buttons) == 3
    assert panel._pages.count() == 3
    panel.page_buttons[2].click()
    assert panel._pages.currentIndex() == 2
    assert panel.page_buttons[2].isChecked() and not panel.page_buttons[0].isChecked()


def test_the_link_for_the_current_screen_is_not_a_link(qapp):
    panel = SaveLoadPanel("load", _slots(8, 1), clean_save_options(None), "#e8799b", ["save", "load", "title"])
    labels = {b.text(): b for b in panel.findChildren(QPushButton) if b.objectName() in ("navCurrent", "overlayButton")}
    assert not labels["Load"].isEnabled()
    assert labels["Save"].isEnabled() and labels["Title"].isEnabled()
    seen = []
    panel.navigate.connect(seen.append)
    labels["Title"].click()
    assert seen == ["title"]


def test_the_preview_draws_the_screen_at_story_size(qapp):
    project = Document.open(SAMPLE / "story.vnproj").project
    picture = render_save_preview(project, "save", clean_save_options(None), "#e8799b", QSize(1280, 720))
    assert picture.size() == QSize(1280, 720) and not picture.isNull()


def test_the_player_builds_the_slots_from_the_options_and_keeps_a_picture(qapp, tmp_path):
    work = tmp_path / "story"
    shutil.copytree(SAMPLE, work)
    project = Document.open(work / "story.vnproj").project
    player = VNPlayer(project, save_dir=work / "saves")
    player.show()
    qapp.processEvents()
    player._slot_dialog(saving=False)  # the title screen's Load
    panel = player._overlay
    assert isinstance(panel, SaveLoadPanel)
    options = player.title_cfg["save_options"]
    assert len(panel.findChildren(SlotCard)) == options["columns"] * options["rows"] * options["pages"]
    titles = [b.text() for b in panel.findChildren(QPushButton)]
    assert "Title" not in titles  # no link back to the title from the title screen


def test_the_save_tab_saves_what_it_shows(qapp, tmp_path):
    from vnmaker.editor.title_ui import SaveTab
    work = tmp_path / "story"
    shutil.copytree(SAMPLE, work)
    doc = Document.open(work / "story.vnproj")
    tab = SaveTab(doc, clean_save_options(None))
    tab.controls["columns"].setValue(3)
    tab.controls["card_radius"].setValue(22)
    tab.controls["card_color"].set_value("#112233")
    tab.controls["show_date"].setChecked(False)
    tab.controls["empty_text"].setText("Nothing here")
    got = tab.options_result()
    assert got["columns"] == 3 and got["card_radius"] == 22
    assert got["card_color"] == "#112233" and got["show_date"] is False
    assert got["empty_text"] == "Nothing here"
    assert got["heading_color"] == ""  # still follows the story's accent
    tab._standard_look()
    assert tab.options_result()["columns"] == DEFAULT_SAVE_OPTIONS["columns"]
