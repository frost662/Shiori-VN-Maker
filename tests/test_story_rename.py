"""Renaming a story and changing its version from the start window."""
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QLabel  # noqa: E402

from vnmaker.editor import projects  # noqa: E402
from vnmaker.model import Project, ProjectError  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def root(tmp_path, monkeypatch):
    story_root = tmp_path / "Story"
    monkeypatch.setattr(projects, "STORY_ROOT", story_root)
    monkeypatch.setattr(projects, "remember_story", lambda path, settings=None: None)
    monkeypatch.setattr(projects, "recent_stories", lambda settings=None: [])
    ini = tmp_path / "recent.ini"
    monkeypatch.setattr(projects, "_settings", lambda: QSettings(str(ini), QSettings.IniFormat))
    return story_root


def info_for(path: Path) -> projects.StoryInfo:
    return projects._info(path)


def test_rename_moves_folder_and_updates_title_and_version(root):
    doc = projects.create_story("Old Name", "1.0")
    story = info_for(doc.path)
    new_path = projects.rename_story(story, "New Name", "2.0")
    assert new_path == root / "New Name" / "story.vnproj"
    assert new_path.is_file()
    assert not (root / "Old Name").exists()
    reloaded = Project.load(new_path)
    assert reloaded.title == "New Name"
    assert reloaded.version == "2.0"


def test_rename_keeps_the_assets(root):
    doc = projects.create_story("Old Name", "1.0")
    (doc.path.parent / "assets" / "bg.png").write_bytes(b"x")
    new_path = projects.rename_story(info_for(doc.path), "New Name", "1.0")
    assert (new_path.parent / "assets" / "bg.png").read_bytes() == b"x"


def test_version_only_change_keeps_the_folder(root):
    doc = projects.create_story("Keep Me", "1.0")
    new_path = projects.rename_story(info_for(doc.path), "Keep Me", "1.1")
    assert new_path == doc.path
    assert Project.load(new_path).version == "1.1"


def test_rename_refuses_a_name_already_in_use(root):
    projects.create_story("First", "1.0")
    second = projects.create_story("Second", "1.0")
    with pytest.raises(ProjectError, match="already a story called First"):
        projects.rename_story(info_for(second.path), "First", "1.0")
    assert second.path.is_file()


def test_rename_refuses_bad_names_and_empty_version(root):
    doc = projects.create_story("Good", "1.0")
    with pytest.raises(ProjectError):
        projects.rename_story(info_for(doc.path), "Bad/Name", "1.0")
    with pytest.raises(ProjectError):
        projects.rename_story(info_for(doc.path), "Good", "")


def test_rename_updates_the_recent_list(root, tmp_path):
    doc = projects.create_story("Old Name", "1.0")
    settings = projects._settings()
    settings.setValue("recent", [str(doc.path), str(tmp_path / "elsewhere.vnproj")])
    new_path = projects.rename_story(info_for(doc.path), "New Name", "1.0")
    recent = settings.value("recent")
    assert str(new_path) in recent
    assert str(doc.path) not in recent


def test_story_outside_the_story_folder_keeps_its_folder(root, tmp_path):
    outside = tmp_path / "elsewhere" / "tale"
    outside.mkdir(parents=True)
    doc = projects.Document.create_new(outside, "Tale", "1.0")
    doc.save()
    story = info_for(doc.path)
    new_path = projects.rename_story(story, "Renamed Tale", "3.0")
    assert new_path == doc.path
    assert outside.is_dir()
    reloaded = Project.load(new_path)
    assert reloaded.title == "Renamed Tale" and reloaded.version == "3.0"


def test_start_window_edits_the_selected_story(qapp, root, monkeypatch):
    projects.create_story("Pick Me", "1.0")
    stories = projects.list_stories()
    window = projects.ProjectsWindow(stories)
    window.list.setCurrentRow(0)
    assert window.rename_button.isEnabled() and window.version_button.isEnabled()

    class FakeDialog:
        def __init__(self, story, parent=None):
            self.story = story

        def exec(self):
            return QDialog.Accepted

        def values(self):
            return "Picked Again", "4.2"

    monkeypatch.setattr(projects, "EditStoryDialog", FakeDialog)
    window._edit_selected()
    assert (root / "Picked Again" / "story.vnproj").is_file()
    assert window.list.count() == 1
    labels = window.list.itemWidget(window.list.item(0)).findChildren(QLabel)
    assert labels[0].text().startswith("Picked Again")
    window.close()


def test_buttons_are_disabled_without_a_selected_story(qapp, root):
    window = projects.ProjectsWindow([])
    assert not window.rename_button.isEnabled()
    assert not window.version_button.isEnabled()
    window.close()


def test_edit_dialog_blocks_a_taken_name(qapp, root):
    projects.create_story("Taken", "1.0")
    mine = projects.create_story("Mine", "1.0")
    dialog = projects.EditStoryDialog(info_for(mine.path))
    dialog.name_edit.setText("Taken")
    assert dialog.error.text()
    assert not dialog.save_button.isEnabled()
    dialog.name_edit.setText("Mine")
    assert dialog.save_button.isEnabled()
    dialog.close()
