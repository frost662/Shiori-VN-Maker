import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from vnmaker.editor.document import Document, unique_id  # noqa: E402
from vnmaker.model import Project, ProjectError, validate  # noqa: E402

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "samples" / "rainy_station"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def doc(qapp, tmp_path):
    if not SAMPLE_DIR.exists():
        pytest.skip("run tools/make_sample.py first")
    dest = tmp_path / "story"
    shutil.copytree(SAMPLE_DIR, dest)
    return Document.open(dest / "story.vnproj")


def test_unique_ids():
    assert unique_id("Hello World!", {}) == "hello_world"
    assert unique_id("Hello", {"hello", "hello_2"}) == "hello_3"
    assert unique_id("???", {}) == "item"


def test_new_project_has_a_start_scene(qapp, tmp_path):
    doc = Document.create_new(tmp_path / "mystory", "My Story")
    assert (tmp_path / "mystory" / "assets").is_dir()
    assert doc.project.start == "start"
    assert doc.dirty
    doc.save()
    assert not doc.dirty
    assert Project.load(tmp_path / "mystory" / "story.vnproj").title == "My Story"


def test_add_move_delete_blocks_with_undo(doc):
    before = len(doc.project.scenes["umbrella"].blocks)
    i = doc.add_block("umbrella", "say", index=1, speaker="mira", text="hi")
    blocks = doc.project.scenes["umbrella"].blocks
    assert i == 1 and blocks[1].get("text") == "hi" and len(blocks) == before + 1
    doc.move_block("umbrella", 1, 0)
    assert doc.project.scenes["umbrella"].blocks[0].get("text") == "hi"
    doc.delete_blocks("umbrella", [0])
    assert len(doc.project.scenes["umbrella"].blocks) == before
    assert doc.undo() and doc.project.scenes["umbrella"].blocks[0].get("text") == "hi"
    assert doc.undo() and doc.project.scenes["umbrella"].blocks[1].get("text") == "hi"
    assert doc.undo() and len(doc.project.scenes["umbrella"].blocks) == before
    assert doc.redo() and len(doc.project.scenes["umbrella"].blocks) == before + 1


def test_typing_is_one_undo_step(doc):
    doc.add_block("quiet", "say", text="")
    index = len(doc.project.scenes["quiet"].blocks) - 1
    for text in ("H", "He", "Hel", "Hell", "Hello"):
        doc.update_block("quiet", index, text=text)
    assert doc.project.scenes["quiet"].blocks[index].get("text") == "Hello"
    doc.undo()  # undoes the whole typing burst
    assert doc.project.scenes["quiet"].blocks[index].get("text") == ""


def test_content_edit_does_not_signal_structure(doc):
    structure, content = [], []
    doc.structure_changed.connect(lambda: structure.append(1))
    doc.content_changed.connect(lambda s, i: content.append((s, i)))
    doc.update_block("quiet", 0, text="changed")
    assert content == [("quiet", 0)] and structure == []
    doc.add_block("quiet", "end")
    assert structure == [1]


def test_unknown_field_is_rejected_and_not_undoable(doc):
    undo_before = len(doc._undo)
    with pytest.raises(ProjectError):
        doc.update_block("quiet", 0, nonsense=1)
    assert len(doc._undo) == undo_before


def test_rename_variable_updates_every_reference(doc):
    doc.rename_variable("trust", "bond")
    p = doc.project
    assert "bond" in p.variables and "trust" not in p.variables
    set_block = next(b for b in p.scenes["umbrella"].blocks if b.type == "set")
    assert set_block.get("var") == "bond"
    if_block = next(b for b in p.scenes["honest"].blocks if b.type == "if")
    assert if_block.get("var") == "bond"
    cond = p.scenes["cafe"].blocks[-1].get("options")[2]["cond"]
    assert cond["var"] == "bond"
    assert "{bond}" in p.scenes["good_end"].blocks[0].get("text")
    assert [x for x in validate(p) if x.level == "error"] == []


def test_delete_character_cleans_up_blocks(doc):
    doc.delete_character("ken")
    blocks = [b for s in doc.project.scenes.values() for b in s.blocks]
    assert not [b for b in blocks if b.type in ("show", "hide") and b.get("char") == "ken"]
    assert not [b for b in blocks if b.type == "say" and b.get("speaker") == "ken"]
    assert [x for x in validate(doc.project) if x.level == "error"] == []


def test_scene_references_and_delete_start(doc):
    assert doc.scene_references("cafe") == 2
    doc.delete_scene("platform")
    assert doc.project.start == next(iter(doc.project.scenes))


def test_move_scene_and_set_start(doc):
    first = next(iter(doc.project.scenes))
    doc.move_scene(first, 2)
    assert list(doc.project.scenes)[2] == first
    doc.set_start("cafe")
    assert doc.project.start == "cafe"
    doc.undo()
    assert doc.project.start == first


def test_import_asset_never_overwrites(doc, tmp_path):
    src = tmp_path / "new_bg.png"
    shutil.copy(SAMPLE_DIR / "assets" / "cafe.png", src)
    first = doc.import_asset(src)
    second = doc.import_asset(src)
    assert first == "assets/new_bg.png" and second == "assets/new_bg_2.png"
    assert doc.import_asset(doc.project.root / first) == first  # already inside the project
    assert first in doc.list_assets("image")
    with pytest.raises(ProjectError):
        doc.import_asset(tmp_path / "notes.txt")


def test_preview_state_at_a_block(doc):
    state = doc.preview("platform", 3)  # bg, say, show mira, say
    assert state.bg == "assets/station.png"
    assert state.stage["mira"].pos == "left"
    early = doc.preview("platform", 0)
    assert "mira" not in early.stage
    # the real story state must be untouched by previews
    assert doc.preview("cafe", 99).bg == "assets/cafe.png"


def test_defaults_pick_sensible_values(doc):
    i = doc.add_block("cafe", "show")
    block = doc.project.scenes["cafe"].blocks[i]
    assert block.get("char") in doc.project.characters
    assert block.get("sprite") in doc.project.characters[block.get("char")].sprites
    j = doc.add_block("cafe", "bg")
    assert doc.project.scenes["cafe"].blocks[j].get("image").startswith("assets/")


def test_save_and_reopen_roundtrip(doc):
    doc.add_block("quiet", "say", text="saved line")
    assert doc.dirty
    doc.save()
    assert not doc.dirty
    again = Document.open(doc.path)
    assert again.project.scenes["quiet"].blocks[-1].get("text") == "saved line"
