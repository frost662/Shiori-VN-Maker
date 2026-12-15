import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.editor.window import MainWindow, ProblemsDialog  # noqa: E402
from vnmaker.engine import ChoiceEvent, SayEvent  # noqa: E402
from vnmaker.player import VNPlayer  # noqa: E402

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "samples" / "rainy_station"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp, tmp_path):
    if not SAMPLE_DIR.exists():
        pytest.skip("run tools/make_sample.py first")
    dest = tmp_path / "story"
    shutil.copytree(SAMPLE_DIR, dest)
    window = MainWindow(Document.open(dest / "story.vnproj"))
    window.show()
    yield window
    for player in list(window._players):
        player.close()
    window.doc.set_dirty(False)  # never block teardown with a save prompt
    window.close()


def answer(monkeypatch, button):
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: button))


def test_opens_on_the_start_scene(win):
    assert win.current_scene() == "platform"
    assert win.blocks.count() == len(win.doc.project.scenes["platform"].blocks)
    assert win.blocks.current_index() == 0
    assert "Rainy Station" in win.windowTitle()
    assert not win.isWindowModified()


def test_selecting_a_step_updates_stage_and_inspector(win):
    win.blocks.select(4)  # the choice
    assert win.stage.index == 4 and win.stage.scene_id == "platform"
    assert win.inspector.index == 4
    win.scenes.select("cafe")
    assert win.stage.scene_id == "cafe" and win.inspector.scene_id == "cafe"
    assert win.blocks.count() == len(win.doc.project.scenes["cafe"].blocks)


def test_add_step_goes_after_selection_and_gets_selected(win):
    win.blocks.select(1)
    before = len(win.doc.project.scenes["platform"].blocks)
    win.add_block("say")
    blocks = win.doc.project.scenes["platform"].blocks
    assert len(blocks) == before + 1 and blocks[2].type == "say"
    assert win.blocks.current_index() == 2 and win.inspector.index == 2
    assert win.isWindowModified()
    assert win.blocks.count() == before + 1


def test_delete_duplicate_and_move(win):
    win.blocks.select(3)
    text = win.doc.project.scenes["platform"].blocks[3].get("text")
    win.duplicate_block(3)
    assert win.doc.project.scenes["platform"].blocks[4].get("text") == text
    assert win.blocks.current_index() == 4
    win.move_block(4, 1)
    assert win.doc.project.scenes["platform"].blocks[1].get("text") == text
    assert win.blocks.current_index() == 1
    win.delete_block(1)
    assert win.doc.project.scenes["platform"].blocks[1].type == "say"
    assert win.blocks.count() == len(win.doc.project.scenes["platform"].blocks)


def test_undo_redo_refresh_everything(win):
    n = win.blocks.count()
    win.add_block("end")
    assert win.undo_action.isEnabled()
    win.doc.undo()
    assert win.blocks.count() == n
    assert win.redo_action.isEnabled()
    win.doc.redo()
    assert win.blocks.count() == n + 1


def test_editing_text_updates_list_row_live(win):
    win.blocks.select(3)
    win.doc.update_block("platform", 3, text="Brand new line")
    assert "Brand new line" in win.blocks.item(3).text()
    assert win.blocks.current_index() == 3


def test_scene_rename_and_add_flow_through(win):
    win.scenes.select("umbrella")  # ends with a jump to the cafe
    win.doc.rename_scene("cafe", "Midnight Cafe")
    last = win.blocks.item(win.blocks.count() - 1).text()
    assert "Midnight Cafe" in last
    sid = win.doc.add_scene("Epilogue")
    win.scenes.select(sid)
    assert win.current_scene() == sid and win.blocks.count() == 0
    assert win.inspector.index == -1
    win.add_block("say")
    assert win.blocks.count() == 1 and win.blocks.current_index() == 0


def test_check_story_finds_and_jumps_to_problem(win):
    assert [p for p in win.problems() if p.level == "error"] == []
    win.doc.add_block("quiet", "jump", goto="nowhere")
    errors = [p for p in win.problems() if p.level == "error"]
    assert len(errors) == 1
    dialog = ProblemsDialog(win, win.problems(), {s: v.name for s, v in win.doc.project.scenes.items()})
    assert dialog.list.count() == len(win.problems())
    win.go_to(errors[0])
    assert win.current_scene() == "quiet"
    assert win.blocks.current_index() == errors[0].index


def test_play_from_start_and_from_scene(win):
    player = win.play(from_scene=False)
    assert isinstance(player, VNPlayer) and player.mode == "game"
    assert isinstance(player.story_event, SayEvent)
    assert player.story_event.text.startswith("The last train")
    win.scenes.select("cafe")
    cafe = win.play(from_scene=True)
    assert cafe.story_event.text.startswith("Hot chocolate")
    assert len(win._players) == 2


def test_preview_includes_unsaved_edits_and_does_not_touch_real_saves(win):
    win.doc.update_block("platform", 1, text="Unsaved opening line")
    assert win.doc.dirty
    player = win.play(from_scene=False)
    assert player.story_event.text == "Unsaved opening line"
    assert player.save_slot("1")
    assert str(player.save_dir).startswith(str(Path(player._preview_saves.name)))


def test_play_warns_when_story_is_broken(win, monkeypatch):
    win.doc.add_block("quiet", "jump", goto="nowhere")
    answer(monkeypatch, QMessageBox.No)
    assert win.play(from_scene=False) is None
    answer(monkeypatch, QMessageBox.Yes)
    assert win.play(from_scene=False) is not None


def test_save_clears_modified_flag_and_writes_file(win):
    win.add_block("end")
    assert win.isWindowModified()
    assert win.save()
    assert not win.isWindowModified()
    assert Document.open(win.doc.path).project.scenes["platform"].blocks[1].type == "end"


def test_maybe_save_choices(win, monkeypatch):
    assert win.maybe_save()  # clean: nothing to ask
    win.add_block("end")
    answer(monkeypatch, QMessageBox.Cancel)
    assert win.maybe_save() is False and win.doc.dirty
    answer(monkeypatch, QMessageBox.Discard)
    assert win.maybe_save() is True and win.doc.dirty
    answer(monkeypatch, QMessageBox.Save)
    assert win.maybe_save() is True and not win.doc.dirty


def test_open_another_story_replaces_the_editor_contents(win, tmp_path):
    other = Document.create_new(tmp_path / "other", "Other Story")
    other.save()
    assert win.open_path(other.path)
    assert win.doc.project.title == "Other Story"
    assert win.current_scene() == "start" and win.blocks.count() == 0
    assert "Other Story" in win.windowTitle()


def test_opening_a_missing_story_warns_and_keeps_the_current_one(win, tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: shown.append(a[2])))
    assert win.open_path(tmp_path / "missing.vnproj") is False
    assert len(shown) == 1 and "not found" in shown[0]
    assert win.doc.project.title == "Rainy Station"


def test_story_title_edit_updates_window(win):
    win.doc.set_title("Renamed Story")
    assert "Renamed Story" in win.windowTitle()


def test_choice_preview_and_play_through_choice(win):
    player = win.play(from_scene=True)  # starts in the 'platform' scene
    for _ in range(2):
        player._advance()
        player._advance()
    player._advance()
    player._advance()
    assert isinstance(player.story_event, ChoiceEvent)


def test_health_pill_nudge_and_cached_problems(win, monkeypatch):
    assert win.health.property("health") == "ok" and "Ready" in win.health.text()
    assert win.doc.problems() is win.doc.problems()  # cached until something changes
    win.blocks.select(1)
    win.nudge_block(1)
    assert win.blocks.current_index() == 2
    win.doc.add_block("platform", "jump", goto="nowhere")  # points at a missing scene
    assert win.health.property("health") == "bad"
    assert "problem" in win.health.text()
    assert win.saved_label.text().startswith("●")


def test_nav_rail_switches_panels(win):
    win.show_panel(2)
    assert win.nav_stack.currentWidget() is win.assets
    assert win.nav_buttons[2].isChecked()


def test_clicking_the_open_panel_again_folds_it_away(win):
    win.show()
    win._nav_clicked(1)  # Characters
    assert win.side_panel.isVisible() and win.nav_buttons[1].isChecked()
    win._nav_clicked(1)  # the same panel again: folded away
    assert not win.side_panel.isVisible()
    assert not any(b.isChecked() for b in win.nav_buttons)
    assert win.left_column.maximumWidth() == win.rail_width
    win._nav_clicked(3)  # any other panel opens it again
    assert win.side_panel.isVisible() and win.nav_stack.currentWidget() is win.variables
    assert win.left_column.maximumWidth() > win.rail_width


def test_recent_stories_are_remembered(tmp_path):
    from PySide6.QtCore import QSettings

    from vnmaker.editor.window import recent_stories, remember_story

    s = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    f = tmp_path / "a.vnproj"
    f.write_text("{}")
    remember_story(f, s)
    assert recent_stories(s) == [str(f)]
