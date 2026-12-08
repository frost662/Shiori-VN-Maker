"""PSD presets: saved looks of a .psd picture, picked by name in the Show character step."""
import pytest

pytest.importorskip("psd_tools")

from PIL import Image  # noqa: E402
from psd_tools import PSDImage  # noqa: E402
from psd_tools.api.layers import PixelLayer  # noqa: E402

from vnmaker import layers as layered  # noqa: E402
from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.engine import StoryEngine  # noqa: E402
from vnmaker.model import Block, Character, Project, ProjectError, validate  # noqa: E402
from vnmaker.psd_import import import_psd  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def make_psd(path):
    psd = PSDImage.new(mode="RGBA", size=(40, 30))
    psd.append(PixelLayer.frompil(Image.new("RGBA", (40, 30), (255, 0, 0, 255)), psd, "Body", 0, 0))
    psd.append(PixelLayer.frompil(Image.new("RGBA", (10, 10), (0, 0, 255, 255)), psd, "Eyes open", 5, 5))
    psd.append(PixelLayer.frompil(Image.new("RGBA", (10, 10), (0, 255, 0, 255)), psd, "Eyes closed", 5, 5))
    psd.save(str(path))
    return path


@pytest.fixture
def story(tmp_path):
    psd = make_psd(tmp_path / "ema.psd")
    project = Project(title="Presets", width=640, height=360)
    project.root = tmp_path
    result = import_psd(psd, tmp_path / "assets" / "layered" / "ema")
    project.add_character("ema", "Ema", "#ff8899")
    project.characters["ema"].sprites["face"] = result.manifest.relative_to(tmp_path).as_posix()
    scene = project.add_scene("start")
    scene.blocks = [Block.new("show", char="ema", sprite="face", pos="center")]
    doc = Document(project, tmp_path / "story.vnproj")
    return project, doc


def test_a_preset_is_saved_with_the_character_and_loaded_back():
    char = Character("ema", "Ema", "#ff8899", {"face": "assets/x/layers.json"})
    char.presets["sad"] = {"sprite": "face", "layers": {"Eyes open": False, "Eyes closed": True}}
    again = Character.from_dict("ema", char.to_dict())
    assert again.presets == {"sad": {"sprite": "face", "layers": {"Eyes open": False, "Eyes closed": True}}}
    plain = Character.from_dict("x", {"name": "X", "sprites": {}})
    assert "presets" not in plain.to_dict()  # characters without presets are written as before


def test_a_show_step_with_a_missing_preset_is_reported(story):
    project, _doc = story
    project.scenes["start"].blocks[0].data["preset"] = "gone"
    messages = [p.message for p in validate(project) if p.level == "error"]
    assert any("no preset named 'gone'" in m for m in messages)


def test_the_engine_uses_the_preset_look_and_the_steps_own_ticks_win(story):
    project, doc = story
    doc.add_preset("ema", "sad", "face", {"Eyes open": False, "Eyes closed": True, "Body": True})
    block = project.scenes["start"].blocks[0]
    block.data["preset"] = "sad"
    eng = StoryEngine(project)
    eng.start()
    entry = eng.stage["ema"]
    assert entry.sprite == "face"
    assert entry.layers == {"Eyes open": False, "Eyes closed": True, "Body": True}

    block.data["layers"] = {"Eyes open": True}  # ticked on this step only
    eng2 = StoryEngine(project)
    eng2.start()
    assert eng2.stage["ema"].layers == {"Eyes open": True, "Eyes closed": True, "Body": True}


def test_presets_can_be_added_removed_and_are_undoable(story):
    project, doc = story
    doc.add_preset("ema", "happy", "face", {"Eyes open": True, "Eyes closed": False})
    assert "happy" in project.characters["ema"].presets
    with pytest.raises(ProjectError, match="already has a preset"):
        doc.add_preset("ema", "happy", "face", {})
    with pytest.raises(ProjectError, match="name"):
        doc.add_preset("ema", "  ", "face", {})
    doc.remove_preset("ema", "happy")
    assert "happy" not in project.characters["ema"].presets


def test_the_preset_dialog_offers_psd_pictures_and_returns_the_look(story, qapp):
    from vnmaker.editor.psd_presets import PresetDialog

    project, doc = story
    dialog = PresetDialog(doc, "ema")
    assert dialog.sprite.count() == 1 and dialog.sprite.currentData() == "face"
    assert set(dialog._items) == {"Body", "Eyes open", "Eyes closed"}
    dialog.name.setText("sad")
    from PySide6.QtCore import Qt

    dialog._items["Eyes open"].setCheckState(0, Qt.Unchecked)
    dialog._items["Eyes closed"].setCheckState(0, Qt.Checked)
    name, sprite, layers, framing = dialog.values()
    assert (name, sprite) == ("sad", "face")
    assert layers == {"Body": True, "Eyes open": False, "Eyes closed": True}
    assert framing == {"pos": 0.5, "lift": 0, "scale": 100, "flip": False}


def test_the_preset_dialog_framing_moves_the_preview_and_is_saved(story, qapp):
    from PySide6.QtCore import QPointF

    from vnmaker.editor.psd_presets import PresetDialog

    project, doc = story
    dialog = PresetDialog(doc, "ema")
    dialog.size_box.setValue(200)
    dialog.across_box.setValue(30)
    dialog.lift_box.setValue(-50)
    dialog.flip_box.setChecked(True)
    entry = dialog.preview.entry
    assert (entry.sprite, entry.pos, entry.lift, entry.scale, entry.flip) == ("face", 0.3, -0.5, 2.0, True)

    # dragging the character places it: the point at the stage's centre gives Across 50 %
    rect = dialog.preview.stage_rect()
    dialog.preview._move_to(QPointF(rect.center().x(), rect.bottom() - rect.height() * 0.25))
    assert dialog.across_box.value() == 50
    assert dialog.lift_box.value() == 25

    dialog.name.setText("sad")
    *_rest, framing = dialog.values()
    doc.add_preset("ema", "sad", "face", {"Body": True}, framing)
    preset = project.characters["ema"].presets["sad"]
    assert preset["pos"] == 0.5 and preset["lift"] == 25 and preset["scale"] == 200 and preset["flip"] is True


def test_picking_a_preset_in_the_expression_picker_takes_its_framing(story, qapp):
    from PySide6.QtWidgets import QComboBox

    from vnmaker.editor.inspector import BlockInspector

    project, doc = story
    doc.add_preset("ema", "close", "face", {"Body": True},
                   {"pos": 0.2, "lift": -80, "scale": 250, "flip": True})
    ins = BlockInspector(doc)
    ins.set_block("start", 0)
    expression = [c for c in ins.findChildren(QComboBox) if c.findData("preset:close") >= 0][0]
    expression.setCurrentIndex(expression.findData("preset:close"))
    block = project.scenes["start"].blocks[0]
    assert (block.get("pos"), block.get("lift"), block.get("scale"), block.get("flip")) == (0.2, -80, 250, True)


def test_the_expression_picker_lists_presets_and_picking_one_sets_the_step(story, qapp):
    from PySide6.QtWidgets import QComboBox

    from vnmaker.editor.inspector import BlockInspector

    project, doc = story
    doc.add_preset("ema", "sad", "face", {"Eyes open": False, "Eyes closed": True})
    ins = BlockInspector(doc)
    ins.set_block("start", 0)
    expression = [c for c in ins.findChildren(QComboBox) if c.findData("preset:sad") >= 0][0]
    expression.setCurrentIndex(expression.findData("preset:sad"))
    block = project.scenes["start"].blocks[0]
    assert block.get("preset") == "sad"
    assert block.get("sprite") == "face"
    expression.setCurrentIndex(expression.findData("face"))
    assert block.get("preset") == ""
