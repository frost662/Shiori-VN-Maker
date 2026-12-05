import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.editor.panels import (  # noqa: E402
    MIME_ASSET,
    AssetsPanel,
    CharactersPanel,
    DragList,
    ScenesPanel,
    VariablesPanel,
    sprite_tag_for,
)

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


def drop(widget: DragList, mime: QMimeData) -> None:
    event = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
    widget.dropEvent(event)


def test_sprite_tag_strips_character_prefix():
    assert sprite_tag_for("assets/mira_smile.png", "mira", "Mira") == "smile"
    assert sprite_tag_for("assets/Mira-angry.png", "mira", "Mira") == "angry"
    assert sprite_tag_for("assets/mira.png", "mira", "Mira") == "mira"
    assert sprite_tag_for("assets/happy.png", "mira", "Mira") == "happy"


def _answer_rename(monkeypatch, text):
    """The rename dialog answers with `text` and OK."""
    from vnmaker.editor import panels

    monkeypatch.setattr(panels.QInputDialog, "getText", staticmethod(lambda *a, **k: (text, True)))


def test_scenes_panel_lists_selects_and_renames(doc, monkeypatch):
    panel = ScenesPanel(doc)
    seen = []
    panel.scene_selected.connect(seen.append)
    assert panel.list.count() == len(doc.project.scenes)
    assert panel.current_scene() == doc.project.start
    panel.select("cafe")
    assert seen[-1] == "cafe"
    item = panel.list.item(list(doc.project.scenes).index("cafe"))
    _answer_rename(monkeypatch, "The Cafe")  # the rename dialog's OK
    panel.request_rename(item)
    assert doc.project.scenes["cafe"].name == "The Cafe"
    assert panel.current_scene() == "cafe"  # still selected after the rename
    _answer_rename(monkeypatch, "   ")
    panel.request_rename(item)
    assert doc.project.scenes["cafe"].name == "The Cafe"  # empty names are refused


def test_scenes_panel_follows_add_delete_and_undo(doc):
    panel = ScenesPanel(doc)
    sid = doc.add_scene("Epilogue")
    assert panel.list.count() == len(doc.project.scenes)
    panel.select(sid)
    doc.delete_scene(sid)
    assert panel.current_scene() != sid
    doc.undo()
    assert "epilogue" in doc.project.scenes
    assert panel.list.count() == len(doc.project.scenes)


def test_start_scene_is_marked_and_changeable(doc):
    panel = ScenesPanel(doc)
    panel.select("cafe")
    panel._set_start()
    assert doc.project.start == "cafe"
    assert panel.list.item(list(doc.project.scenes).index("cafe")).toolTip()


def test_characters_panel_shows_sprites_and_drag_payload(doc):
    panel = CharactersPanel(doc)
    assert panel.chars.count() == 2
    panel.select("mira")
    assert panel.sprites.count() == 2
    item = panel.sprites.item(0)
    mime = panel.sprites.mimeData([item])
    assert bytes(mime.data("application/x-vn-sprite")).decode() == "mira/neutral"


def test_dropping_files_on_sprites_imports_and_tags(doc, tmp_path):
    panel = CharactersPanel(doc)
    panel.select("ken")
    src = tmp_path / "ken_angry.png"
    shutil.copy(SAMPLE_DIR / "assets" / "ken_worried.png", src)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(src))])
    drop(panel.sprites, mime)
    assert doc.project.characters["ken"].sprites["angry"] == "assets/ken_angry.png"
    assert panel.sprites.count() == 3
    assert (doc.project.root / "assets" / "ken_angry.png").is_file()


def test_dropping_an_asset_on_sprites_adds_it(doc):
    panel = CharactersPanel(doc)
    panel.select("mira")
    mime = QMimeData()
    mime.setData(MIME_ASSET, b"assets/ken_worried.png")
    drop(panel.sprites, mime)
    assert "ken_worried" in doc.project.characters["mira"].sprites


def test_renaming_a_sprite_updates_show_blocks(doc):
    panel = CharactersPanel(doc)
    panel.select("mira")
    assert doc.rename_sprite("mira", "smile", "grin") == "grin"
    used = [b for s in doc.project.scenes.values() for b in s.blocks
            if b.type == "show" and b.get("char") == "mira"]
    assert "smile" not in [b.get("sprite") for b in used]
    assert "grin" in [b.get("sprite") for b in used]
    with pytest.raises(Exception):
        doc.rename_sprite("mira", "grin", "neutral")  # name already taken


def test_character_rename_updates_dialogue_label(doc, monkeypatch):
    panel = CharactersPanel(doc)
    _answer_rename(monkeypatch, "Miranda")
    panel.request_rename(panel.chars.item(0))
    assert doc.project.characters["mira"].name == "Miranda"


def test_assets_panel_lists_filters_and_imports(doc, tmp_path):
    panel = AssetsPanel(doc)
    assert panel.list.count() == 6
    panel.filter.setCurrentText("Audio")
    assert panel.list.count() == 0
    panel.filter.setCurrentText("All")
    sound = tmp_path / "ding.wav"
    sound.write_bytes(b"RIFF....WAVE")
    notes = tmp_path / "notes.txt"
    notes.write_text("x")
    added, errors = panel.import_files([sound, notes])
    assert added == ["assets/ding.wav"] and len(errors) == 1
    assert panel.list.count() == 7  # list refreshed through assets_changed
    panel.filter.setCurrentText("Audio")
    assert panel.list.count() == 1
    mime = panel.list.mimeData([panel.list.item(0)])
    assert bytes(mime.data(MIME_ASSET)).decode() == "assets/ding.wav"


def test_assets_drop_from_explorer(doc, tmp_path):
    panel = AssetsPanel(doc)
    src = tmp_path / "extra.png"
    shutil.copy(SAMPLE_DIR / "assets" / "cafe.png", src)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(src))])
    drop(panel.list, mime)
    assert "assets/extra.png" in doc.list_assets("image")
    assert panel.list.count() == 7


def test_cannot_delete_used_asset_but_can_delete_unused(doc, tmp_path):
    with pytest.raises(Exception, match="still used"):
        doc.delete_asset("assets/cafe.png")
    src = tmp_path / "spare.png"
    shutil.copy(SAMPLE_DIR / "assets" / "cafe.png", src)
    rel = doc.import_asset(src)
    doc.delete_asset(rel)
    assert not (doc.project.root / rel).exists()


def test_variables_panel_edit_and_rename(doc, monkeypatch):
    # the add button opens a dialog; accept it without waiting for a person
    from PySide6.QtWidgets import QDialog
    from vnmaker.editor import panels
    monkeypatch.setattr(panels.NewVariableDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(panels.NewVariableDialog, "result_pair", lambda self: ("var_1", 0))
    panel = VariablesPanel(doc)
    assert panel.table.rowCount() == 1
    panel.table.item(0, 2).setText("7")
    assert doc.project.variables["trust"] == 7
    _answer_rename(monkeypatch, "bond")
    panel.request_rename(0)
    assert "bond" in doc.project.variables
    set_block = next(b for b in doc.project.scenes["umbrella"].blocks if b.type == "set")
    assert set_block.get("var") == "bond"
    panel.request_add()
    assert panel.table.rowCount() == 2 and "var_1" in doc.project.variables
    panel.table.selectRow(1)
    panel.request_delete()
    assert panel.table.rowCount() == 1
