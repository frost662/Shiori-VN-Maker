"""The dialogue box settings: defaults, limits, how the renderer draws them, and the editor tab."""
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.editor.textbox_ui import TextboxTab  # noqa: E402
from vnmaker.engine import SayEvent  # noqa: E402
from vnmaker.model import Project  # noqa: E402
from vnmaker.render import Renderer  # noqa: E402
from vnmaker.textbox import DEFAULT_BOX, clean_textbox  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def project() -> Project:
    p = Project(title="Box")
    p.width, p.height = 1280, 720
    return p


def paint(renderer, settings, text="", speaker=""):
    image = QImage(1280, 720, QImage.Format_ARGB32)
    image.fill(QColor(0, 0, 0))
    p = QPainter(image)
    renderer.paint_textbox(p, SayEvent("", speaker, "#e8799b", text), float(len(text)), blink=False,
                           box_settings=settings)
    p.end()
    return image


def test_defaults_are_the_box_the_game_always_had():
    cfg = clean_textbox(None)
    assert cfg == DEFAULT_BOX
    assert cfg["height"] == 200 and cfg["bottom"] == 36 and cfg["side"] == 48 and cfg["radius"] == 22
    assert cfg["text_size"] == 30 and cfg["name_size"] == 28 and cfg["inset"] == 40


def test_values_are_kept_to_what_can_be_drawn():
    cfg = clean_textbox({
        "fill": "  #123456 ", "fill_opacity": 7, "border_width": -3, "height": 5000,
        "text_size": "huge", "radius": True, "inset": 12.6, "border": "",
    })
    assert cfg["fill"] == "#123456"
    assert cfg["fill_opacity"] == 1.0
    assert cfg["border_width"] == 0
    assert cfg["height"] == 600
    assert cfg["text_size"] == DEFAULT_BOX["text_size"]  # not a number: default kept
    assert cfg["radius"] == DEFAULT_BOX["radius"]  # bools are not numbers here
    assert cfg["inset"] == 13
    assert cfg["border"] == DEFAULT_BOX["border"]  # empty colour: default kept


def test_fill_colour_and_position_are_drawn(qapp):
    renderer = Renderer(project())
    cfg = clean_textbox({"fill": "#ff0000", "fill_opacity": 1.0, "border_width": 0,
                         "side": 100, "bottom": 50, "height": 150})
    image = paint(renderer, cfg)
    inside = QColor(image.pixel(640, 720 - 50 - 75))
    assert inside.red() > 240 and inside.green() < 10 and inside.blue() < 10
    outside_left = QColor(image.pixel(50, 720 - 50 - 75))
    assert outside_left.red() < 10  # left of the box: not painted
    below = QColor(image.pixel(640, 720 - 10))
    assert below.red() < 10  # under the box: not painted


def test_settings_stored_in_the_story_are_used_by_default(qapp):
    p = project()
    p.ui["dialogue_box"] = {"fill": "#00ff00", "fill_opacity": 1.0, "border_width": 0}
    renderer = Renderer(p)
    assert renderer.textbox_settings()["fill"] == "#00ff00"
    image = paint(renderer, None)
    px = QColor(image.pixel(640, 720 - 36 - 100))
    assert px.green() > 240 and px.red() < 10


def test_long_text_wraps_inside_the_box_with_a_smaller_font(qapp):
    renderer = Renderer(project())
    small = renderer.wrap("word " * 60, 800, _font(12))
    big = renderer.wrap("word " * 60, 800, _font(60))
    assert len(big) > len(small)


def _font(size):
    from PySide6.QtGui import QFont

    f = QFont()
    f.setPixelSize(size)
    return f


def test_editor_tab_reads_and_writes_the_settings(qapp, tmp_path):
    work = tmp_path / "copy"
    shutil.copytree(SAMPLE, work)
    doc = Document.open(work / "story.vnproj")
    tab = TextboxTab(doc, {"fill": "#112233", "fill_opacity": 0.5})
    assert tab.result()["fill"] == "#112233"
    assert round(tab.result()["fill_opacity"], 2) == 0.5
    tab.spins["height"].setValue(260)
    tab.spins["fill_opacity"].setValue(30)
    out = tab.result()
    assert out["height"] == 260
    assert round(out["fill_opacity"], 2) == 0.3
    assert tab.preview.cfg["height"] == 260  # the preview follows the change
    tab.close()
