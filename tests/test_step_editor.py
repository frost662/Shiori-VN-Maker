"""The step editor says which step it is editing, where, and what that kind of step does."""
import pytest

from vnmaker.editor.blocks import STEP_HINTS, TYPE_LABELS
from vnmaker.editor.document import Document
from vnmaker.editor.inspector import BlockInspector
from vnmaker.model import Block, Project


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_every_step_type_has_a_hint():
    assert set(STEP_HINTS) == set(TYPE_LABELS)


def test_the_header_names_the_step_its_position_and_the_scene(qapp, tmp_path):
    from PySide6.QtWidgets import QLabel

    project = Project(title="Hdr")
    project.root = tmp_path
    scene = project.add_scene("start")
    scene.name = "Platform"
    scene.blocks = [Block.new("say", speaker="", text="Hi"), Block.new("end")]
    doc = Document(project, tmp_path / "story.vnproj")
    ins = BlockInspector(doc)
    ins.set_block("start", 1)
    texts = [label.text() for label in ins.findChildren(QLabel)]
    assert "Step 2 of 2 in Platform" in texts
    assert STEP_HINTS["end"] in texts
