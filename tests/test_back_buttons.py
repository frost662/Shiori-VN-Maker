"""Every panel can be left with its Return / Back button, Escape, or a right-click."""
from pathlib import Path

import pytest

from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from vnmaker.config_screen import ConfigScreen
from vnmaker.editor.document import Document
from vnmaker.extras import GalleryPanel, HelpPanel
from vnmaker.overlay import SlotPanel

LOOK = {"title": "Config", "background": "#fce4ec", "card_color": "#ffffff", "card_opacity": 1.0,
        "border_color": "#e8799b", "border_width": 2, "radius": 12, "accent": "#e8799b",
        "pill_color": "#ffffff", "selected_color": "#e8799b", "text_color": "#333333",
        "heading_color": "#e8799b", "title_color": "#e8799b", "title_size": 40, "text_size": 16,
        "font_family": ""}
DEFS = [{"id": "text_speed", "label": "Text speed", "kind": "slider", "min": 0, "max": 100, "step": 5,
         "default": 50, "left": "Slow", "right": "Fast"}]


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _host(qapp):
    host = QWidget()
    host.resize(900, 600)
    host.show()
    return host


def _shown(qapp, host, panel):
    panel.setParent(host)
    panel.setGeometry(host.rect())
    panel.show()
    qapp.processEvents()
    closed = []
    panel.closed.connect(lambda: closed.append(True))
    return closed


def test_right_click_on_any_child_closes_the_panel(qapp):
    host = _host(qapp)
    for panel in (SlotPanel("Load game", ["Slot 1"], [True]), HelpPanel("Some help"),
                  ConfigScreen(host, DEFS, {}, LOOK)):
        closed = _shown(qapp, host, panel)
        target = next(w for w in panel.findChildren(QWidget) if w.isVisible() and w.width() > 5
                      and w.objectName() != "overlayButton")
        QTest.mouseClick(target, Qt.RightButton, Qt.NoModifier, QPoint(3, 3))
        assert closed, f"{type(panel).__name__} did not close on right-click"
        panel.hide()
        panel.deleteLater()
        qapp.processEvents()


def test_escape_closes_the_panel(qapp):
    host = _host(qapp)
    panel = SlotPanel("Save", ["Slot 1"], [True])
    closed = _shown(qapp, host, panel)
    QTest.keyClick(panel, Qt.Key_Escape)
    assert closed


def test_right_click_on_gallery_picture_goes_back_to_thumbnails_first(qapp):
    root = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"

    class Project:
        def asset_path(self, rel):
            return root / rel

    host = _host(qapp)
    entries = [{"image": "assets/station.png", "title": "Station", "caption": "", "unlocked": True}]
    panel = GalleryPanel(Project(), entries, set(), {"title": "Gallery", "columns": 2,
                                                     "show_locked": True, "locked_label": "Locked"})
    closed = _shown(qapp, host, panel)
    panel._show_picture(0)
    qapp.processEvents()
    QTest.mouseClick(panel.picture_label, Qt.RightButton, Qt.NoModifier, QPoint(3, 3))
    assert panel.stack.currentIndex() == 0 and not closed
    QTest.mouseClick(panel.grid, Qt.RightButton, Qt.NoModifier, QPoint(3, 3))
    assert closed


def test_the_config_screen_has_a_return_button(qapp):
    host = _host(qapp)
    panel = ConfigScreen(host, DEFS, {}, LOOK)
    closed = _shown(qapp, host, panel)
    assert panel.return_button.isVisible() and panel.return_button.isEnabled()
    panel.return_button.click()
    assert closed
