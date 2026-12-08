"""The Type and Starts at columns of the Variables table are wide enough to read."""
import pytest

from vnmaker.editor import projects  # noqa: F401  (keeps the editor package importable)
from vnmaker.editor.document import Document
from vnmaker.editor.panels import VariablesPanel
from vnmaker.model import Project


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_type_and_starts_at_columns_fit_their_text(qapp, tmp_path):
    project = Project(title="Vars")
    project.root = tmp_path
    project.variables["Love"] = True
    doc = Document(project, tmp_path / "story.vnproj")
    panel = VariablesPanel(doc)
    panel.resize(400, 400)
    panel.show()
    table = panel.table
    assert panel.minimumWidth() >= 300  # Name, Type and Starts at all fit at this width
    assert table.columnWidth(1) >= 110
    assert table.columnWidth(2) >= 90
    combo = table.cellWidget(0, 1)
    assert combo.minimumWidth() >= 96
    assert combo.width() <= table.columnWidth(1)
    panel.close()
