"""The Choice editor: where an option leads, variable effects, and the Enter key in renames."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.editor.inspector import BlockInspector  # noqa: E402
from vnmaker.editor.panels import CharactersPanel, ScenesPanel, VariablesPanel  # noqa: E402

from test_choices import make_project  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def make_doc(tmp_path):
    return Document(make_project(), tmp_path / "story.vnmaker")


def combos_with(ins, data):
    return [c for c in ins.findChildren(QComboBox) if c.findData(data) >= 0]


def test_leads_to_lists_steps_of_this_scene_and_scene_starts(qapp, tmp_path):
    doc = make_doc(tmp_path)
    ins = BlockInspector(doc)
    ins.set_block("hall", 1)
    box = combos_with(ins, "next")[0]
    labels = [box.itemText(i) for i in range(box.count())]
    assert labels[0] == "Next step in this scene"
    assert any(label.startswith("Step 4:") for label in labels)
    assert box.findData("scene:end_scene") >= 0
    assert all(label.strip() for label in labels)


def test_picking_a_step_saves_the_target(qapp, tmp_path):
    doc = make_doc(tmp_path)
    ins = BlockInspector(doc)
    ins.set_block("hall", 1)
    box = combos_with(ins, "next")[0]
    box.setCurrentIndex(box.findData("step:4"))
    option = doc.project.scenes["hall"].blocks[1].data["options"][0]
    assert option["goto"] == "hall" and option["step"] == 4


def test_picking_another_scene_start_clears_the_step(qapp, tmp_path):
    doc = make_doc(tmp_path)
    ins = BlockInspector(doc)
    ins.set_block("hall", 1)
    box = combos_with(ins, "next")[0]
    box.setCurrentIndex(box.findData("scene:end_scene"))
    option = doc.project.scenes["hall"].blocks[1].data["options"][0]
    assert option["goto"] == "end_scene"
    assert "step" not in option


def test_change_variable_checkbox_adds_and_removes_effect(qapp, tmp_path):
    doc = make_doc(tmp_path)
    ins = BlockInspector(doc)
    ins.set_block("hall", 1)
    checks = [c for c in ins.findChildren(QCheckBox) if c.text().startswith("Change a variable")]
    assert len(checks) == 3
    assert checks[0].isChecked() and not checks[2].isChecked()  # option 1 already has an effect
    checks[2].setChecked(True)
    options = doc.project.scenes["hall"].blocks[1].data["options"]
    assert options[2]["effect"]["var"] in doc.project.variables
    assert options[2]["effect"]["op"] == "+"
    checks[2].setChecked(False)
    assert "effect" not in doc.project.scenes["hall"].blocks[1].data["options"][2]


def test_change_operation_is_saved(qapp, tmp_path):
    doc = make_doc(tmp_path)
    ins = BlockInspector(doc)
    ins.set_block("hall", 1)
    box = combos_with(ins, "+")[0]  # the first option's "Change" dropdown
    box.setCurrentIndex(box.findData("-"))
    assert doc.project.scenes["hall"].blocks[1].data["options"][0]["effect"]["op"] == "-"


def test_enter_commits_scene_rename(qapp, tmp_path):
    doc = make_doc(tmp_path)
    panel = ScenesPanel(doc)
    panel.resize(300, 400)
    panel.show()
    qapp.processEvents()
    panel.list.setFocus()
    panel.list.edit(panel.list.model().index(0, 0))
    qapp.processEvents()
    editor = qapp.focusWidget()
    editor.selectAll()
    QTest.keyClicks(editor, "Lobby")
    QTest.keyClick(editor, Qt.Key_Return)
    qapp.processEvents()
    assert doc.project.scenes["hall"].name == "Lobby"
    panel.close()


def test_keypad_enter_commits_character_rename(qapp, tmp_path):
    doc = make_doc(tmp_path)
    doc.add_character("Mira", "#00ff00")
    panel = CharactersPanel(doc)
    panel.resize(300, 400)
    panel.show()
    qapp.processEvents()
    panel.chars.setFocus()
    panel.chars.edit(panel.chars.model().index(0, 0))
    qapp.processEvents()
    editor = qapp.focusWidget()
    editor.selectAll()
    QTest.keyClicks(editor, "Mira Vale")
    QTest.keyClick(editor, Qt.Key_Enter)
    qapp.processEvents()
    assert any(c.name == "Mira Vale" for c in doc.project.characters.values())
    panel.close()


def test_enter_commits_variable_rename(qapp, tmp_path):
    doc = make_doc(tmp_path)
    panel = VariablesPanel(doc)
    panel.resize(400, 400)
    panel.show()
    qapp.processEvents()
    panel.table.setFocus()
    panel.table.edit(panel.table.model().index(0, 0))
    qapp.processEvents()
    editor = qapp.focusWidget()
    editor.selectAll()
    QTest.keyClicks(editor, "trust_mira")
    QTest.keyClick(editor, Qt.Key_Return)
    qapp.processEvents()
    assert "trust_mira" in doc.project.variables
    panel.close()


def test_escape_cancels_rename(qapp, tmp_path):
    doc = make_doc(tmp_path)
    panel = ScenesPanel(doc)
    panel.resize(300, 400)
    panel.show()
    qapp.processEvents()
    panel.list.setFocus()
    panel.list.edit(panel.list.model().index(0, 0))
    qapp.processEvents()
    editor = qapp.focusWidget()
    editor.selectAll()
    QTest.keyClicks(editor, "Nope")
    QTest.keyClick(editor, Qt.Key_Escape)
    qapp.processEvents()
    assert doc.project.scenes["hall"].name == "hall"
    panel.close()
