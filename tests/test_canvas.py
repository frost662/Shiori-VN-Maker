import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPoint, QUrl, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QCheckBox,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
)

from vnmaker.editor.blocks import BlockList, describe  # noqa: E402
from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.editor.inspector import BlockInspector  # noqa: E402
from vnmaker.editor.panels import MIME_ASSET, MIME_SPRITE  # noqa: E402
from vnmaker.editor.stage import StageCanvas, snap_position  # noqa: E402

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


@pytest.fixture
def canvas(doc):
    c = StageCanvas(doc)
    c.resize(960, 540)
    c.show()
    return c


def mime_asset(rel: str) -> QMimeData:
    m = QMimeData()
    m.setData(MIME_ASSET, rel.encode())
    return m


def mime_sprite(cid: str, tag: str) -> QMimeData:
    m = QMimeData()
    m.setData(MIME_SPRITE, f"{cid}/{tag}".encode())
    return m


def test_snap_position():
    assert snap_position(0.51) == "center"
    assert snap_position(0.30) == "left"
    assert snap_position(0.40) == 0.4
    assert snap_position(-3) == 0.04 and snap_position(9) == 0.96


def test_describe_reads_like_a_sentence(doc):
    p = doc.project
    lines = [describe(p, b) for b in p.scenes["platform"].blocks]
    assert lines[0] == "Background: station.png"
    assert lines[2] == "Show Mira (neutral), left"
    assert lines[3].startswith("Mira: You're waiting")
    assert lines[4].startswith("Choice “What do you do?”: Offer her half")
    assert describe(p, p.scenes["umbrella"].blocks[0]) == "trust increase by 2"
    assert describe(p, p.scenes["honest"].blocks[3]) == "If trust is at least 4, go to “Good ending”"
    assert describe(p, p.scenes["umbrella"].blocks[-1]) == "Jump to “The cafe”"


def test_block_list_rows_and_in_place_updates(doc):
    lst = BlockList(doc)
    lst.set_scene("platform")
    assert lst.count() == len(doc.project.scenes["platform"].blocks)
    lst.select(3)
    doc.update_block("platform", 3, text="New words")
    lst.refresh()
    assert lst.currentRow() == 3  # selection survives an in-place refresh
    assert "New words" in lst.item(3).text()


def test_block_list_flags_broken_steps(doc):
    doc.add_block("platform", "jump", goto="nowhere")
    lst = BlockList(doc)
    lst.set_scene("platform")
    last = lst.item(lst.count() - 1)
    assert "unknown scene" in last.toolTip().lower()


def test_block_list_move_signal_and_keys(doc):
    lst = BlockList(doc)
    lst.set_scene("platform")
    moves, deletes = [], []
    lst.moved.connect(lambda a, b: moves.append((a, b)))
    lst.delete_requested.connect(deletes.append)
    lst.move_row(1, 3)
    assert moves == [(1, 3)]
    lst.select(2)
    QTest.keyClick(lst, Qt.Key_Delete)
    assert deletes == [2]


def test_stage_drop_background_asset(doc, canvas):
    canvas.set_position("quiet", 0)
    got = []
    canvas.block_inserted.connect(got.append)
    idx = canvas.handle_drop(mime_asset("assets/cafe.png"), 0.5)
    block = doc.project.scenes["quiet"].blocks[idx]
    assert idx == 1 and got == [1]  # lands after the selected step
    assert block.type == "bg" and block.get("image") == "assets/cafe.png"


def test_stage_drop_sprite_image_becomes_show_block(doc, canvas):
    canvas.set_position("quiet", 0)
    idx = canvas.handle_drop(mime_asset("assets/mira_smile.png"), 0.28)
    block = doc.project.scenes["quiet"].blocks[idx]
    assert (block.type, block.get("char"), block.get("sprite"), block.get("pos")) == ("show", "mira", "smile", "left")


def test_stage_drop_character_from_panel(doc, canvas):
    canvas.set_position("quiet", -1)
    n = len(doc.project.scenes["quiet"].blocks)
    idx = canvas.handle_drop(mime_sprite("ken", "neutral"), 0.8)
    assert idx == n  # nothing selected: appended
    block = doc.project.scenes["quiet"].blocks[idx]
    assert block.get("char") == "ken" and block.get("pos") == 0.8
    assert canvas.handle_drop(mime_sprite("ghost", "x"), 0.5) is None


def test_stage_drop_audio_and_os_files(doc, canvas, tmp_path):
    canvas.set_position("quiet", 0)
    sound = tmp_path / "theme.ogg"
    sound.write_bytes(b"OggS")
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(sound))])
    idx = canvas.handle_drop(m, 0.5)
    block = doc.project.scenes["quiet"].blocks[idx]
    assert block.type == "music" and block.get("file") == "assets/theme.ogg"
    assert (doc.project.root / "assets" / "theme.ogg").is_file()
    assert canvas.handle_drop(QMimeData(), 0.5) is None


def test_every_drop_is_one_undo_step(doc, canvas):
    canvas.set_position("quiet", 0)
    before = len(doc.project.scenes["quiet"].blocks)
    canvas.handle_drop(mime_asset("assets/cafe.png"), 0.5)
    doc.undo()
    assert len(doc.project.scenes["quiet"].blocks) == before


def widget_point(canvas: StageCanvas, fx: float, fy: float) -> QPoint:
    canvas.grab()  # lays out scale and offset
    r = canvas.renderer
    return QPoint(
        int(canvas._offset.x() + fx * r.W * canvas._scale),
        int(canvas._offset.y() + fy * r.H * canvas._scale),
    )


def test_dragging_a_character_moves_them_and_snaps(doc, canvas):
    # platform: step 2 shows Mira at "left" (x=0.28)
    canvas.set_position("platform", 2)
    clicked = []
    canvas.block_clicked.connect(clicked.append)
    start = widget_point(canvas, 0.28, 0.5)
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, start)
    assert clicked == [2]
    QTest.mouseMove(canvas, widget_point(canvas, 0.61, 0.5))
    assert doc.project.scenes["platform"].blocks[2].get("pos") == pytest.approx(0.61, abs=0.01)
    QTest.mouseMove(canvas, widget_point(canvas, 0.71, 0.5))
    assert doc.project.scenes["platform"].blocks[2].get("pos") == "right"  # snapped
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, widget_point(canvas, 0.71, 0.5))
    doc.undo()  # the whole drag is a single undo step
    assert doc.project.scenes["platform"].blocks[2].get("pos") == "left"


def test_clicking_empty_stage_does_nothing(doc, canvas):
    canvas.set_position("platform", 2)
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, widget_point(canvas, 0.9, 0.2))
    assert canvas._drag is None


def test_canvas_paints_every_block_type_without_error(doc, canvas):
    for sid, scene in doc.project.scenes.items():
        for i in range(len(scene.blocks)):
            canvas.set_position(sid, i)
            assert not canvas.grab().isNull()
    canvas.set_position("missing-scene", 0)
    assert not canvas.grab().isNull()


# ---------------------------------------------------------------- inspector
def inspector_for(doc, scene, index):
    ins = BlockInspector(doc)
    ins.set_block(scene, index)
    return ins


def test_inspector_builds_for_every_block_type(doc):
    seen = set()
    for sid, scene in doc.project.scenes.items():
        for i, block in enumerate(scene.blocks):
            ins = inspector_for(doc, sid, i)
            assert ins.widget() is not None
            seen.add(block.type)
    for type_ in ("music", "sfx"):
        i = doc.add_block("quiet", type_)
        inspector_for(doc, "quiet", i)
        seen.add(type_)
    assert seen == {"say", "choice", "bg", "show", "hide", "set", "if", "jump", "music", "sfx", "end"}


def test_inspector_with_nothing_selected(doc):
    ins = inspector_for(doc, "platform", -1)
    assert ins.widget() is not None


def test_inspector_typing_edits_dialogue_and_undoes_in_one_step(doc):
    ins = inspector_for(doc, "platform", 3)
    edit = ins.widget().findChild(QPlainTextEdit)
    original = doc.project.scenes["platform"].blocks[3].get("text")
    edit.setPlainText("Completely new words")
    assert doc.project.scenes["platform"].blocks[3].get("text") == "Completely new words"
    doc.undo()
    assert doc.project.scenes["platform"].blocks[3].get("text") == original


def test_inspector_changing_speaker(doc):
    ins = inspector_for(doc, "platform", 3)
    speaker = ins.widget().findChildren(QComboBox)[0]
    speaker.setCurrentIndex(speaker.findData(""))
    assert doc.project.scenes["platform"].blocks[3].get("speaker") == ""


def test_inspector_show_block_character_change_resets_expression(doc):
    ins = inspector_for(doc, "platform", 2)
    char_box = ins.widget().findChildren(QComboBox)[0]
    char_box.setCurrentIndex(char_box.findData("ken"))
    block = doc.project.scenes["platform"].blocks[2]
    assert block.get("char") == "ken" and block.get("sprite") in doc.project.characters["ken"].sprites


def test_inspector_choice_add_remove_and_condition(doc):
    ins = inspector_for(doc, "platform", 4)
    n = len(doc.project.scenes["platform"].blocks[4].get("options"))
    ins.widget().findChildren(QPushButton)[-1].click()  # "Add option"
    options = doc.project.scenes["platform"].blocks[4].get("options")
    assert len(options) == n + 1
    ins.set_block("platform", 4)
    checks = ins.widget().findChildren(QCheckBox)
    checks[0].setChecked(True)
    assert doc.project.scenes["platform"].blocks[4].get("options")[0]["cond"]["var"] == "trust"
    ins.set_block("platform", 4)
    first_text = ins.widget().findChildren(QLineEdit)[1]  # [0] is the question
    first_text.textEdited.emit("Walk over")
    first_text.setText("Walk over")
    assert doc.project.scenes["platform"].blocks[4].get("options")[0]["text"] == "Walk over"
    removes = [b for b in ins.widget().findChildren(QPushButton) if b.text() == "Remove this option"]
    removes[-1].click()
    assert len(doc.project.scenes["platform"].blocks[4].get("options")) == n


def test_inspector_set_value_is_stored_as_number(doc):
    ins = inspector_for(doc, "umbrella", 0)
    value = [e for e in ins.widget().findChildren(QLineEdit)][-1]
    value.textEdited.emit("5")
    assert doc.project.scenes["umbrella"].blocks[0].get("value") == 5
