"""The game window: the size chosen on the config screen, no drag snapping, and buttons that keep their place."""
import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPointF, QSize, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.player import VNPlayer, stage_fit  # noqa: E402
from vnmaker.ui_config import settings_defs, window_size_of, window_size_option  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def make_player(tmp_path, monkeypatch, room=(1920, 1080), prefs=None):
    """A player for the sample story, on a screen of the given size, with the given saved config."""
    monkeypatch.setattr(VNPlayer, "_available_size", lambda self: QSize(*room))
    work = tmp_path / "story"
    shutil.copytree(SAMPLE, work)
    project = Document.open(work / "story.vnproj").project
    save_dir = work / "saves"
    if prefs is not None:
        save_dir.mkdir(parents=True)
        (save_dir / "config.json").write_text(json.dumps(prefs), encoding="utf-8")
    player = VNPlayer(project, save_dir=save_dir)
    player.show()
    return player


def test_the_config_screen_offers_three_sizes_and_defaults_to_1280_by_720():
    option = window_size_option()
    assert option["id"] == "window_size" and option["kind"] == "choice"
    assert [o["value"] for o in option["options"]] == ["1280x720", "1600x900", "1920x1080"]
    assert option["default"] == "1280x720"
    assert any(d["id"] == "window_size" for d in settings_defs(None))


def test_a_story_with_its_own_options_still_gets_the_window_size_option():
    defs = settings_defs([{"id": "fx", "kind": "toggle", "default": True}])
    assert "window_size" in [d["id"] for d in defs]
    assert settings_defs([]) == []  # an empty list still means no config screen


def test_bad_sizes_fall_back_to_1280_by_720():
    assert window_size_of("1920x1080") == (1920, 1080)
    assert window_size_of("1600x900") == (1600, 900)
    assert window_size_of("1000x500") == (1280, 720)  # not 16:9
    assert window_size_of(None) == (1280, 720)


def test_the_window_starts_at_the_default_size(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch)
    qapp.processEvents()
    assert (player.width(), player.height()) == (1280, 720)


def test_the_chosen_size_is_applied(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch, prefs={"window_size": "1920x1080"})
    qapp.processEvents()
    assert (player.width(), player.height()) == (1920, 1080)


def test_a_size_bigger_than_the_screen_is_made_to_fit_keeping_16_by_9(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch, room=(1366, 768), prefs={"window_size": "1920x1080"})
    qapp.processEvents()
    assert player.width() <= 1366 and player.height() <= 768  # the room the screen has, as patched
    assert abs(player.width() * 9 - player.height() * 16) <= 16


def test_a_free_drag_is_not_snapped(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch)
    player.setGeometry(100, 100, 1000, 500)  # not 16:9, and nothing pulls it back
    qapp.processEvents()
    assert (player.width(), player.height()) == (1000, 500)
    player.setGeometry(100, 100, 700, 1200)
    qapp.processEvents()
    assert (player.width(), player.height()) == (700, 1200)


def test_changing_the_option_on_the_config_screen_resizes_the_window_at_once(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch)
    qapp.processEvents()
    player._open_config()
    qapp.processEvents()
    panel = player._overlay
    button = next(b for b in panel.findChildren(QPushButton) if b.text() == "1920 X 1080")
    button.click()
    qapp.processEvents()
    assert (player.width(), player.height()) == (1920, 1080)
    assert player.prefs["window_size"] == "1920x1080"


def test_full_screen_takes_the_screens_size_not_the_option(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch, prefs={"window_size": "1920x1080"})
    qapp.processEvents()
    before = (player.width(), player.height())
    monkeypatch.setattr(player, "isFullScreen", lambda: True)
    player.prefs["window_size"] = "1280x720"
    player.apply_window_size()
    assert (player.width(), player.height()) == before


def test_stage_keeps_its_shape_and_is_centred():
    scale, offset = stage_fit(1280, 720, 1000, 800)
    assert scale == pytest.approx(1000 / 1280)
    assert offset.x() == pytest.approx(0)
    assert offset.y() == pytest.approx((800 - 720 * scale) / 2)


def test_buttons_keep_their_place_on_the_picture_at_every_size(tmp_path, monkeypatch, qapp):
    player = make_player(tmp_path, monkeypatch)
    qapp.processEvents()
    logical_before = [(r.x(), r.y(), r.width(), r.height()) for r, _a in player._buttons]
    fractions = []
    sizes = ((1280, 720), (1600, 900), (1920, 1080), (1000, 800))  # the last is not 16:9: checked for clicks only
    for size in sizes:
        player.resize(*size)
        qapp.processEvents()
        player.grab()  # draws, so the stage's scale and offset are current
        assert [(r.x(), r.y(), r.width(), r.height()) for r, _a in player._buttons] == logical_before
        centres = []
        for rect, _action in player._buttons:
            on_screen = QPointF(
                player._offset.x() + (rect.x() + rect.width() / 2) * player._scale,
                player._offset.y() + (rect.y() + rect.height() / 2) * player._scale,
            )
            assert player._button_at(on_screen) >= 0, f"button not clickable at {size}"
            # where the button sits in the window, as a share of the window's width and height
            centres.append((on_screen.x() / player.width(), on_screen.y() / player.height()))
        if size[0] * 9 == size[1] * 16:  # only a 16:9 window shows the picture over the whole window
            fractions.append(centres)
    assert len(fractions) == 3
    for other in fractions[1:]:
        for (ax, ay), (bx, by) in zip(fractions[0], other):
            assert ax == pytest.approx(bx, abs=0.01) and ay == pytest.approx(by, abs=0.01)
