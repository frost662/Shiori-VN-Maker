"""New stories can be made for 1280x720, 1920x1080 or 2560x1440."""
import pytest

from vnmaker.editor import projects
from vnmaker.model import Project


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def root(tmp_path, monkeypatch):
    story_root = tmp_path / "Story"
    monkeypatch.setattr(projects, "STORY_ROOT", story_root)
    monkeypatch.setattr(projects, "remember_story", lambda path, settings=None: None)
    return story_root


def test_the_three_sizes_are_offered_with_hd_first(qapp):
    dialog = projects.NewStoryDialog()
    sizes = [dialog.resolution.itemData(i) for i in range(dialog.resolution.count())]
    assert sizes == [(1280, 720), (1920, 1080), (2560, 1440)]
    assert dialog.screen_size() == (1280, 720)
    dialog.resolution.setCurrentIndex(2)
    assert dialog.screen_size() == (2560, 1440)


@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080), (2560, 1440)])
def test_the_chosen_size_is_saved_in_the_story_file(qapp, root, size):
    doc = projects.create_story("Sized", "1.0", *size)
    assert (doc.project.width, doc.project.height) == size
    saved = Project.load(doc.path)
    assert (saved.width, saved.height) == size


def test_a_story_made_without_a_size_keeps_hd(qapp, root):
    doc = projects.create_story("Plain", "1.0")
    assert (doc.project.width, doc.project.height) == (1280, 720)
