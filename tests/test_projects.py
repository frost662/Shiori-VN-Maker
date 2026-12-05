"""New story, the Story folder, story versions, renaming files, and the sizing rules for dropdowns."""
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QInputDialog  # noqa: E402

from vnmaker.editor import projects  # noqa: E402
from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.editor.widgets import fit_combo  # noqa: E402
from vnmaker.model import Project, ProjectError  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def story_root(tmp_path, monkeypatch):
    """A Story folder of its own, and no changes to the real list of recent stories."""
    root = tmp_path / "Story"
    monkeypatch.setattr(projects, "STORY_ROOT", root)
    monkeypatch.setattr(projects, "remember_story", lambda path, settings=None: None)
    monkeypatch.setattr(projects, "recent_stories", lambda settings=None: [])
    return root


@pytest.fixture
def doc(tmp_path):
    work = tmp_path / "copy"
    shutil.copytree(SAMPLE, work)
    return Document.open(work / "story.vnproj")


# ----------------------------------------------------------- new story
def test_story_names_and_versions_are_checked(story_root):
    assert projects.story_error("", "1.0")
    assert "characters" in projects.story_error("Bad/Name", "1.0")
    assert projects.story_error("My Story", "")
    assert projects.story_error("My Story", "1.0") == ""
    assert projects.story_error("...", "1.0")


def test_create_story_makes_the_folder_and_the_story_file(story_root):
    doc = projects.create_story("my story", "0.2 beta")
    folder = story_root / "my story"
    assert (folder / "story.vnproj").is_file()
    assert (folder / "assets").is_dir()
    reloaded = Project.load(folder / "story.vnproj")
    assert reloaded.title == "my story"
    assert reloaded.version == "0.2 beta"
    assert doc.path == folder / "story.vnproj"


def test_a_name_already_in_use_is_refused(story_root):
    projects.create_story("Taken", "1.0")
    assert "already a story called Taken" in projects.story_error("Taken", "1.0")


def test_the_projects_list_finds_stories_in_the_story_folder(story_root):
    projects.create_story("First", "1.0")
    projects.create_story("Second", "2.0")
    found = {s.title: s.version for s in projects.list_stories()}
    assert found == {"First": "1.0", "Second": "2.0"}


def test_new_story_dialog_blocks_create_until_the_name_is_usable(app, story_root):
    dialog = projects.NewStoryDialog()
    dialog.name_edit.setText("")
    assert not dialog.create_button.isEnabled()
    dialog.name_edit.setText("Good name")
    dialog.version_edit.setText("1.0")
    assert dialog.create_button.isEnabled()
    dialog.close()


def test_the_version_is_saved_and_can_be_changed_with_undo(doc):
    doc.set_version("2.5")
    doc.save()
    assert Project.load(doc.path).version == "2.5"
    doc.undo()
    assert doc.project.version == "1.0"


def test_an_old_story_without_a_version_gets_1_0(tmp_path):
    raw = {"format": 1, "title": "Old"}
    assert Project.from_dict(raw).version == "1.0"


# ----------------------------------------------------------- renaming files
def test_renaming_a_picture_updates_every_step_and_sprite_that_uses_it(doc):
    old = "assets/station.png"
    new_rel = doc.rename_asset(old, "lobby")
    assert new_rel == "assets/lobby.png"
    assert (doc.project.root / new_rel).is_file()
    assert not (doc.project.root / old).exists()
    images = [b.data.get("image") for s in doc.project.scenes.values() for b in s.blocks if b.type == "bg"]
    assert new_rel in images                       # the steps that used the picture now use the new name
    assert old not in images
    assert "assets/cafe.png" in images             # other pictures are left alone


def test_renaming_clears_undo_because_the_file_on_disk_cannot_be_put_back(doc):
    doc.set_title("Changed")
    doc.rename_asset("assets/station.png", "lobby")
    assert not doc.can_undo


def test_renaming_to_a_name_in_use_is_refused(doc):
    with pytest.raises(ProjectError):
        doc.rename_asset("assets/station.png", "cafe")


def test_renaming_to_the_same_name_does_nothing(doc):
    assert doc.rename_asset("assets/station.png", "station") == "assets/station.png"


def test_a_name_with_bad_characters_is_cleaned_up(doc):
    new_rel = doc.rename_asset("assets/station.png", "rain: the platform?")
    assert new_rel.startswith("assets/rain_ the platform_") or "?" not in new_rel
    assert ":" not in Path(new_rel).name and "?" not in Path(new_rel).name


def test_files_panel_double_click_rename(app, doc, monkeypatch):
    from vnmaker.editor.panels import AssetsPanel
    panel = AssetsPanel(doc)
    rels = [panel.list.item(i).data(0x100) for i in range(panel.list.count())]
    target = next(r for r in rels if r.endswith("station.png"))
    panel.list.setCurrentRow(rels.index(target))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("harbour", True)))
    panel.request_rename()
    images = [b.data.get("image") for s in doc.project.scenes.values() for b in s.blocks if b.type == "bg"]
    assert "assets/harbour.png" in images


def test_sprite_rename_is_done_in_a_dialog(app, doc, monkeypatch):
    from vnmaker.editor.panels import CharactersPanel
    panel = CharactersPanel(doc)
    cid = next(iter(doc.project.characters))
    panel.select(cid)
    panel.sprites.setCurrentRow(0)
    old = panel.sprites.currentItem().data(0x101)
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("grinning", True)))
    panel.request_rename_sprite()
    assert "grinning" in doc.project.characters[cid].sprites and old not in doc.project.characters[cid].sprites


# ----------------------------------------------------------- dropdowns
def test_a_long_file_name_does_not_widen_a_dropdown(app):
    box = QComboBox()
    box.addItem("Rainy_Station_Platform_Background_Final_Version_2_with_extra_words_for_length.png")
    fit_combo(box)
    assert box.minimumSizeHint().width() < 200
    assert box.sizePolicy().horizontalPolicy() == box.sizePolicy().Policy.Ignored
