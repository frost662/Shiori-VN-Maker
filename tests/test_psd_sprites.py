"""Layered sprites from .psd files: the layer tree, switches, opacity, blend modes, clipping."""
import pytest

pytest.importorskip("psd_tools")

from PIL import Image  # noqa: E402
from psd_tools import PSDImage  # noqa: E402
from psd_tools.api.layers import PixelLayer  # noqa: E402
from psd_tools.constants import BlendMode  # noqa: E402

from vnmaker import layers as layered  # noqa: E402
from vnmaker.compose import compose  # noqa: E402
from vnmaker.engine import StageEntry, StoryEngine  # noqa: E402
from vnmaker.model import Block, Project, ProjectError  # noqa: E402
from vnmaker.psd_import import import_psd  # noqa: E402
from vnmaker.render import Renderer  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def solid(size, rgba):
    return Image.new("RGBA", size, rgba)


def make_psd(path):
    """40x30 PSD, bottom to top:
    Body (red), a Face group with open eyes (on) and closed eyes (off), and a hidden Blush."""
    psd = PSDImage.new(mode="RGBA", size=(40, 30))
    psd.append(PixelLayer.frompil(solid((40, 30), (255, 0, 0, 255)), psd, "Body", 0, 0))
    face = psd.create_group()
    face.name = "Face"
    open_eyes = PixelLayer.frompil(solid((10, 10), (0, 0, 255, 255)), face, "Eyes open", 5, 5)
    closed_eyes = PixelLayer.frompil(solid((10, 10), (0, 255, 0, 255)), face, "Eyes closed", 5, 5)
    closed_eyes.visible = False
    face.append(open_eyes)
    face.append(closed_eyes)
    blush = PixelLayer.frompil(solid((4, 4), (255, 255, 0, 255)), psd, "Blush", 20, 20)
    blush.visible = False
    psd.append(blush)
    psd.save(str(path))
    return path


def import_to(tmp_path, psd_path, name="sprite"):
    folder = tmp_path / "assets" / "layered" / name
    return import_psd(psd_path, folder), folder


@pytest.fixture
def psd_file(tmp_path):
    return make_psd(tmp_path / "ema_face.psd")


@pytest.fixture
def story(tmp_path, psd_file):
    result, folder = import_to(tmp_path, psd_file, "ema_face")
    project = Project(title="Layers", width=640, height=360)
    project.root = tmp_path
    rel = result.manifest.relative_to(tmp_path).as_posix()
    project.add_character("ema", "Ema", "#ff8899")
    project.characters["ema"].sprites["face"] = rel
    scene = project.add_scene("start")
    scene.blocks = [Block.new("show", char="ema", sprite="face", pos="center")]
    return project, rel, folder


def test_the_layer_tree_keeps_groups_order_and_defaults(story):
    project, rel, folder = story
    sheet = layered.load_sheet(project.root / rel)
    assert (sheet.width, sheet.height) == (40, 30)
    assert [node.key for node in sheet.nodes] == ["Body", "Face", "Blush"]
    face = sheet.nodes[1]
    assert face.kind == "group"
    assert [child.key for child in face.children] == ["Face / Eyes open", "Face / Eyes closed"]
    assert [node.visible for node in layered.walk(sheet.nodes) if node.kind == "layer"] == [True, True, False, False]
    eyes = face.children[0]
    assert (eyes.x, eyes.y, eyes.kind) == (5, 5, "layer")
    assert (folder / eyes.file).is_file()
    assert (folder / layered.PREVIEW).is_file()


def test_a_group_that_is_off_turns_its_layers_off(story):
    project, rel, _ = story
    sheet = layered.load_sheet(project.root / rel)
    on = layered.effective(sheet, {"Face": False, "Face / Eyes open": True})
    assert on["Face"] is False
    assert on["Face / Eyes open"] is False  # the group decides
    on = layered.effective(sheet, {"Face / Eyes closed": True})
    assert on["Face / Eyes closed"] is True and on["Face / Eyes open"] is True


def test_the_preview_shows_only_the_layers_that_are_on_by_default(story):
    _project, _rel, folder = story
    preview = Image.open(folder / layered.PREVIEW).convert("RGBA")
    assert preview.getpixel((7, 7)) == (0, 0, 255, 255)  # open eyes
    assert preview.getpixel((22, 22)) == (255, 0, 0, 255)  # hidden blush: the body shows instead


def test_switching_layers_changes_the_picture(story):
    project, rel, folder = story
    sheet = layered.load_sheet(project.root / rel)
    swapped = {"Face / Eyes open": False, "Face / Eyes closed": True}
    assert compose(sheet, folder, None).pixelColor(7, 7).blue() == 255
    assert compose(sheet, folder, swapped).pixelColor(7, 7).green() == 255
    assert compose(sheet, folder, {"Blush": True}).pixelColor(22, 22).red() == 255


def make_drawing_psd(path, build):
    psd = PSDImage.new(mode="RGBA", size=(40, 30))
    build(psd)
    psd.save(str(path))
    return path


def test_layer_opacity_is_applied(tmp_path):
    def build(psd):
        psd.append(PixelLayer.frompil(solid((40, 30), (0, 0, 255, 255)), psd, "Blue", 0, 0))
        top = PixelLayer.frompil(solid((40, 30), (255, 0, 0, 255)), psd, "Red", 0, 0)
        top.opacity = 128
        psd.append(top)

    result, folder = import_to(tmp_path, make_drawing_psd(tmp_path / "op.psd", build), "op")
    sheet = layered.load_sheet(result.manifest)
    pixel = compose(sheet, folder, None).pixelColor(3, 3)
    assert abs(pixel.red() - 128) <= 3 and abs(pixel.blue() - 127) <= 3


def test_blend_mode_multiply_is_applied(tmp_path):
    def build(psd):
        psd.append(PixelLayer.frompil(solid((40, 30), (255, 255, 255, 255)), psd, "White", 0, 0))
        mul = PixelLayer.frompil(solid((40, 30), (128, 128, 128, 255)), psd, "Grey", 0, 0)
        mul.blend_mode = BlendMode.MULTIPLY
        psd.append(mul)

    result, folder = import_to(tmp_path, make_drawing_psd(tmp_path / "mul.psd", build), "mul")
    sheet = layered.load_sheet(result.manifest)
    assert sheet.nodes[1].blend == "multiply"
    assert abs(compose(sheet, folder, None).pixelColor(3, 3).red() - 128) <= 3


def test_clipped_layers_only_show_inside_the_layer_below(tmp_path):
    def build(psd):
        psd.append(PixelLayer.frompil(solid((40, 30), (255, 0, 0, 255)), psd, "Body", 0, 0))
        psd.append(PixelLayer.frompil(solid((10, 10), (0, 0, 255, 255)), psd, "Patch", 0, 0))
        shade = PixelLayer.frompil(solid((40, 30), (0, 255, 0, 255)), psd, "Shade", 0, 0)
        shade.clipping = True
        psd.append(shade)

    result, folder = import_to(tmp_path, make_drawing_psd(tmp_path / "clip.psd", build), "clip")
    sheet = layered.load_sheet(result.manifest)
    assert [node.clip for node in sheet.nodes] == [False, False, True]
    picture = compose(sheet, folder, None)
    assert picture.pixelColor(5, 5).green() == 255  # inside the patch: the clipped shade shows
    assert picture.pixelColor(25, 20).red() == 255  # outside it: the shade is hidden


def test_a_group_opacity_is_applied_as_a_whole(tmp_path):
    def build(psd):
        psd.append(PixelLayer.frompil(solid((40, 30), (0, 0, 255, 255)), psd, "Blue", 0, 0))
        group = psd.create_group()
        group.name = "Half"
        group.opacity = 128
        group.append(PixelLayer.frompil(solid((40, 30), (255, 0, 0, 255)), group, "Red", 0, 0))
        psd.append(group)

    result, folder = import_to(tmp_path, make_drawing_psd(tmp_path / "grp.psd", build), "grp")
    sheet = layered.load_sheet(result.manifest)
    pixel = compose(sheet, folder, None).pixelColor(3, 3)
    assert abs(pixel.red() - 128) <= 3 and abs(pixel.blue() - 127) <= 3
    switched_off = compose(sheet, folder, {"Half": False}).pixelColor(3, 3)
    assert switched_off.blue() == 255 and switched_off.red() == 0


def test_engine_keeps_the_layer_switches_through_save_and_load(story):
    project, _rel, _folder = story
    project.scenes["start"].blocks[0].data["layers"] = {"Face / Eyes open": False, "Face / Eyes closed": True}
    eng = StoryEngine(project)
    eng.start()
    assert eng.stage["ema"].layers == {"Face / Eyes open": False, "Face / Eyes closed": True}
    other = StoryEngine(project)
    other.restore(eng.snapshot())
    assert other.stage["ema"].layers == {"Face / Eyes open": False, "Face / Eyes closed": True}


def test_a_plain_picture_show_has_no_layer_switches(story):
    project, _rel, _folder = story
    project.scenes["start"].blocks[0] = Block.new("show", char="ema", sprite="plain", pos="center")
    project.characters["ema"].sprites["plain"] = "assets/plain.png"
    eng = StoryEngine(project)
    eng.start()
    assert eng.stage["ema"] == StageEntry("plain", "center", 0.0, 1.0, False, None)


def test_the_renderer_draws_a_layered_sprite_with_its_switches(story, qapp):
    project, rel, _folder = story
    r = Renderer(project)
    default = r.sprite_pix(rel, None).toImage()
    swapped = r.sprite_pix(rel, {"Face / Eyes open": False, "Face / Eyes closed": True}).toImage()
    assert default.width() == swapped.width()
    assert default.pixelColor(default.width() * 7 // 40, default.height() * 7 // 30).blue() == 255
    assert swapped.pixelColor(swapped.width() * 7 // 40, swapped.height() * 7 // 30).green() == 255


def test_a_broken_manifest_is_reported_not_crashed_on(tmp_path):
    bad = tmp_path / "layers.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        layered.load_sheet(bad)
    old = tmp_path / "old.json"
    old.write_text('{"format": 1, "width": 1, "height": 1, "layers": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="add the .psd again"):
        layered.load_sheet(old)


def test_a_file_that_is_not_a_psd_is_refused(tmp_path):
    fake = tmp_path / "fake.psd"
    fake.write_bytes(b"this is not photoshop")
    with pytest.raises(ProjectError):
        import_psd(fake, tmp_path / "out")


def test_the_inspector_shows_a_layer_tree_and_ticks_switch_layers(story, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTreeWidget

    from vnmaker.editor.document import Document
    from vnmaker.editor.inspector import BlockInspector

    project, _rel, _folder = story
    doc = Document(project, project.root / "story.vnproj")
    ins = BlockInspector(doc)
    ins.set_block("start", 0)
    tree = ins.findChild(QTreeWidget)
    assert tree is not None
    face = tree.topLevelItem(1)
    assert face.text(0).startswith("Face") and face.childCount() == 2
    assert face.child(0).checkState(0) == Qt.Checked and face.child(1).checkState(0) == Qt.Unchecked

    face.child(0).setCheckState(0, Qt.Unchecked)
    layers = project.scenes["start"].blocks[0].get("layers")
    assert layers["Face / Eyes open"] is False and layers["Face / Eyes closed"] is False

    face.setCheckState(0, Qt.Unchecked)  # switching the group off switches all its layers off
    layers = project.scenes["start"].blocks[0].get("layers")
    assert layers["Face"] is False and layers["Face / Eyes closed"] is False

    face.setCheckState(0, Qt.Checked)  # and on again switches them all on
    layers = project.scenes["start"].blocks[0].get("layers")
    assert layers["Face"] is True and layers["Face / Eyes open"] is True and layers["Face / Eyes closed"] is True


def test_the_thumbnail_of_a_layered_sprite_is_its_preview(story, qapp):
    from vnmaker.editor.document import Document
    from vnmaker.editor.panels import thumbnail

    project, rel, _folder = story
    doc = Document(project, project.root / "story.vnproj")
    assert not thumbnail(doc, rel).isNull()


def test_shrinking_keeps_fine_detail_instead_of_aliasing(qapp):
    from PySide6.QtGui import QColor, QImage

    from vnmaker.compose import smooth_scale

    fine = QImage(800, 600, QImage.Format.Format_ARGB32)
    for y in range(600):
        for x in range(800):
            fine.setPixelColor(x, y, QColor(0, 0, 0) if (x + y) % 2 else QColor(255, 255, 255))
    small = smooth_scale(fine, 100, 75)
    assert (small.width(), small.height()) == (100, 75)
    assert all(abs(small.pixelColor(x, y).red() - 128) <= 40 for x in range(10, 90) for y in range(10, 65))


def test_a_scaled_composite_puts_layers_at_scaled_positions(story, qapp):
    project, rel, folder = story
    sheet = layered.load_sheet(project.root / rel)
    small = compose(sheet, folder, None, scale=0.5)
    assert (small.width(), small.height()) == (20, 15)
    eyes = sheet.nodes[1].children[0]  # open eyes sit at (5, 5), 10x10
    assert small.pixelColor(round(eyes.x * 0.5) + 1, round(eyes.y * 0.5) + 1).blue() == 255


def test_a_big_sprite_is_shown_at_the_window_size_not_full_size(story, qapp, tmp_path):
    from PySide6.QtGui import QColor, QImage

    project, rel, folder = story
    project.width, project.height = 1280, 720
    # swap in a big 8K-style picture that is shown through a plain-sprite path
    big = QImage(7680, 4320, QImage.Format.Format_ARGB32)
    big.fill(QColor(200, 80, 80, 255))
    big.save(str(tmp_path / "big.png"))
    project.characters["ema"].sprites["big"] = "big.png"
    project.root = tmp_path
    r = Renderer(project)
    pix = r.sprite_pix("big.png", None)
    assert pix.height() <= round(720 * 0.92) + 1
    assert pix.width() <= round(1280 * 0.42) + 1


def test_an_unscaled_sprite_is_drawn_sharp_at_a_fractional_position(story, qapp):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    from vnmaker.engine import StageEntry

    project, rel, _folder = story
    r = Renderer(project)
    pix = r.sprite_pix(rel, None)
    canvas = QImage(1280, 720, QImage.Format.Format_ARGB32)
    canvas.fill(QColor(0, 0, 0))
    painter = QPainter(canvas)
    entry = StageEntry("face", 0.3333, 0.0, 1.0, False, None)
    r.paint_sprite(painter, "ema", entry, 1.0)
    painter.end()
    rect = r.sprite_rect("ema", entry)
    x, y = round(rect.x()) + pix.width() // 2, round(rect.y()) + pix.height() // 2
    expected = pix.toImage().pixelColor(pix.width() // 2, pix.height() // 2)
    got = canvas.pixelColor(x, y)
    assert got == expected


def test_size_is_applied_to_the_source_once(story, qapp):
    project, rel, _folder = story
    r = Renderer(project)
    base = r.sprite_pix(rel, None, 1.0)
    bigger = r.sprite_pix(rel, None, 2.0)
    assert abs(bigger.width() - 2 * base.width()) <= 2
    assert abs(bigger.height() - 2 * base.height()) <= 2


def test_size_goes_up_to_350_percent(story, qapp):
    from vnmaker.editor.document import Document
    from vnmaker.editor.inspector import BlockInspector
    from PySide6.QtWidgets import QSpinBox

    project, _rel, _folder = story
    doc = Document(project, project.root / "story.vnproj")
    ins = BlockInspector(doc)
    ins.set_block("start", 0)
    size = [box for box in ins.findChildren(QSpinBox) if box.suffix() == "%" and box.maximum() > 100 and box.maximum() != 100][-1]
    assert size.maximum() == 350
    size.setValue(350)
    assert project.scenes["start"].blocks[0].get("scale") == 350


def test_layer_pictures_do_not_show_up_in_the_files_list(story, tmp_path):
    from vnmaker.editor.document import Document

    project, _rel, _folder = story
    project.root.mkdir(parents=True, exist_ok=True)
    picture = project.root / "assets" / "backgrounds" / "room.png"
    picture.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (4, 4), (0, 0, 0, 255)).save(picture)
    doc = Document(project, project.root / "story.vnproj")
    files = doc.list_assets("image")
    assert "assets/backgrounds/room.png" in files
    assert not [f for f in files if "/layered/" in f]
