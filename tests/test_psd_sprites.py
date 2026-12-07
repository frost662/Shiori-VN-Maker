"""Layered sprites: a .psd becomes one sprite whose layers are switched on and off per Show step."""
import pytest

pytest.importorskip("psd_tools")

from PIL import Image  # noqa: E402
from psd_tools import PSDImage  # noqa: E402
from psd_tools.api.layers import PixelLayer  # noqa: E402

from vnmaker import layers as layered  # noqa: E402
from vnmaker.engine import StageEntry, StoryEngine  # noqa: E402
from vnmaker.model import Block, Project, ProjectError  # noqa: E402
from vnmaker.psd_import import import_psd  # noqa: E402
from vnmaker.render import Renderer  # noqa: E402


def make_psd(path):
    """40x30 PSD: red body, a 'Face' group with open eyes (on) and closed eyes (off), a hidden blush on top."""
    psd = PSDImage.new(mode="RGBA", size=(40, 30))
    psd.append(PixelLayer.frompil(Image.new("RGBA", (40, 30), (255, 0, 0, 255)), psd, "Body", 0, 0))
    face = psd.create_group()
    face.name = "Face"
    open_eyes = PixelLayer.frompil(Image.new("RGBA", (10, 10), (0, 0, 255, 255)), face, "Eyes open", 5, 5)
    closed_eyes = PixelLayer.frompil(Image.new("RGBA", (10, 10), (0, 255, 0, 255)), face, "Eyes closed", 5, 5)
    closed_eyes.visible = False
    face.append(open_eyes)
    face.append(closed_eyes)
    blush = PixelLayer.frompil(Image.new("RGBA", (4, 4), (255, 255, 0, 255)), psd, "Blush", 20, 20)
    blush.visible = False
    psd.append(blush)
    psd.save(str(path))
    return path


@pytest.fixture
def psd_file(tmp_path):
    return make_psd(tmp_path / "ema_face.psd")


@pytest.fixture
def story(tmp_path, psd_file):
    project = Project(title="Layers", width=640, height=360)
    project.root = tmp_path / "story"
    project.root.mkdir()
    folder = project.root / "assets" / "layered" / "ema_face"
    manifest = import_psd(psd_file, folder)
    rel = manifest.relative_to(project.root).as_posix()
    project.add_character("ema", "Ema", "#ff8899")
    project.characters["ema"].sprites["face"] = rel
    scene = project.add_scene("start")
    scene.blocks = [Block.new("show", char="ema", sprite="face", pos="center")]
    return project, rel, folder


def test_each_picture_layer_becomes_a_png_in_stacking_order(story):
    project, rel, folder = story
    sheet = layered.load_sheet(project.root / rel)
    assert (sheet.width, sheet.height) == (40, 30)
    assert [layer.name for layer in sheet.layers] == ["Body", "Face / Eyes open", "Face / Eyes closed", "Blush"]
    assert [layer.visible for layer in sheet.layers] == [True, True, False, False]
    assert (sheet.layers[1].x, sheet.layers[1].y) == (5, 5)
    for layer in sheet.layers:
        assert (folder / layer.file).is_file()
    assert (folder / layered.PREVIEW).is_file()


def test_the_preview_shows_only_the_layers_that_are_on_by_default(story):
    project, _rel, folder = story
    preview = Image.open(folder / layered.PREVIEW).convert("RGBA")
    assert preview.getpixel((7, 7)) == (0, 0, 255, 255)  # open eyes
    assert preview.getpixel((22, 22)) == (255, 0, 0, 255)  # hidden blush: the body shows instead


def test_switching_layers_changes_the_composite(qapp_story):
    project, rel, _folder = qapp_story
    r = Renderer(project)
    sheet = r.sheet(rel)
    on_default = r._compose(rel, sheet, layered.shown(sheet, None)).toImage()
    swapped = {"Face / Eyes open": False, "Face / Eyes closed": True}
    on_swapped = r._compose(rel, sheet, layered.shown(sheet, swapped)).toImage()
    assert on_default.pixelColor(7, 7).blue() == 255
    assert on_swapped.pixelColor(7, 7).green() == 255
    blush = {"Blush": True}
    assert r._compose(rel, sheet, layered.shown(sheet, blush)).toImage().pixelColor(22, 22).red() == 255


@pytest.fixture
def qapp_story(story, qapp):
    return story


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_a_show_step_keeps_its_layer_switches_through_save_and_load(story):
    project, _rel, _folder = story
    block = project.scenes["start"].blocks[0]
    block.data["layers"] = {"Face / Eyes open": False, "Face / Eyes closed": True}
    eng = StoryEngine(project)
    eng.start()
    assert eng.stage["ema"].layers == {"Face / Eyes open": False, "Face / Eyes closed": True}
    snap = eng.snapshot()
    other = StoryEngine(project)
    other.restore(snap)
    assert other.stage["ema"].layers == {"Face / Eyes open": False, "Face / Eyes closed": True}


def test_a_plain_picture_show_has_no_layer_switches(story):
    project, _rel, _folder = story
    project.scenes["start"].blocks[0] = Block.new("show", char="ema", sprite="plain", pos="center")
    project.characters["ema"].sprites["plain"] = "assets/plain.png"
    eng = StoryEngine(project)
    eng.start()
    assert eng.stage["ema"] == StageEntry("plain", "center", 0.0, 1.0, False, None)


def test_a_broken_manifest_is_reported_not_crashed_on(tmp_path):
    bad = tmp_path / "layers.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        layered.load_sheet(bad)


def test_a_file_that_is_not_a_psd_is_refused(tmp_path):
    fake = tmp_path / "fake.psd"
    fake.write_bytes(b"this is not photoshop")
    with pytest.raises(ProjectError):
        import_psd(fake, tmp_path / "out")


def test_the_inspector_lists_layers_and_a_tick_stores_the_switches(story, qapp, tmp_path):
    from PySide6.QtWidgets import QCheckBox

    from vnmaker.editor.document import Document
    from vnmaker.editor.inspector import BlockInspector

    project, _rel, _folder = story
    doc = Document(project, project.root / "story.vnproj")
    ins = BlockInspector(doc)
    ins.set_block("start", 0)
    boxes = {box.text(): box for box in ins.findChildren(QCheckBox)}
    assert set(boxes) >= {"Body", "Face / Eyes open", "Face / Eyes closed", "Blush"}
    assert boxes["Face / Eyes open"].isChecked() and not boxes["Blush"].isChecked()

    boxes["Face / Eyes open"].setChecked(False)
    boxes["Face / Eyes closed"].setChecked(True)
    layers = project.scenes["start"].blocks[0].get("layers")
    assert layers["Face / Eyes open"] is False and layers["Face / Eyes closed"] is True
    assert layers["Body"] is True and layers["Blush"] is False


def test_the_thumbnail_of_a_layered_sprite_is_its_preview(story, qapp):
    from vnmaker.editor.document import Document
    from vnmaker.editor.panels import thumbnail

    project, rel, _folder = story
    doc = Document(project, project.root / "story.vnproj")
    icon = thumbnail(doc, rel)
    assert not icon.isNull()
