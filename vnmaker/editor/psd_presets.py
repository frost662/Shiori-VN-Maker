"""The 'Add PSD preset' dialog: pick a .psd sprite, name a look, tick the layers it shows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from ..layers import walk
from .document import Document


def fill_layer_tree(tree: QTreeWidget, sheet, states: dict[str, bool]) -> dict[str, QTreeWidgetItem]:
    """Show a sprite's layers as a tree of tick boxes. ``states`` (key -> on) overrides the defaults.

    Ticking a group switches all of its layers. Returns the item for each layer key.
    """
    items: dict[str, QTreeWidgetItem] = {}

    def add(parent, nodes) -> None:
        for node in nodes:
            item = QTreeWidgetItem()
            label = node.name
            if node.kind == "group":
                label += f"   ({sum(1 for _ in walk(node.children))} layers)"
            item.setText(0, label)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if states.get(node.key, node.visible) else Qt.Unchecked)
            if parent is None:
                tree.addTopLevelItem(item)
            else:
                parent.addChild(item)
            items[node.key] = item
            add(item, node.children)

    tree.clear()
    add(None, sheet.nodes)
    tree.expandToDepth(0)
    return items


class PresetDialog(QDialog):
    def __init__(self, doc: Document, cid: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add PSD preset")
        self.resize(460, 620)
        self.doc = doc
        self.cid = cid
        char = doc.project.characters[cid]
        self._layered = [
            (tag, rel) for tag, rel in char.sprites.items() if doc.sprite_sheet(rel) is not None
        ]

        self.sprite = QComboBox()
        for tag, _rel in self._layered:
            self.sprite.addItem(tag, tag)
        self.name = QLineEdit()
        self.name.setPlaceholderText("For example: sad")

        form = QFormLayout()
        form.addRow("Picture", self.sprite)
        form.addRow("Preset name", self.name)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumHeight(280)
        self._items: dict[str, QTreeWidgetItem] = {}
        self._sheet = None
        self.tree.itemChanged.connect(self._cascade)

        note = QLabel("Tick the layers this look shows. Ticking a group switches all of its layers. "
                      "You can still change them in each Show character step.")
        note.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(self.tree, 1)
        layout.addWidget(buttons)
        self.sprite.currentIndexChanged.connect(lambda _i: self._load())
        self._load()

    def _load(self) -> None:
        if not self._layered:
            return
        rel = self.doc.project.characters[self.cid].sprites[self.sprite.currentData()]
        self._sheet = self.doc.sprite_sheet(rel)
        self.tree.blockSignals(True)
        self._items = fill_layer_tree(self.tree, self._sheet, {})
        self.tree.blockSignals(False)

    def _cascade(self, item: QTreeWidgetItem, _column: int) -> None:
        state = item.checkState(0)
        self.tree.blockSignals(True)
        stack = [item]
        while stack:
            current = stack.pop()
            for i in range(current.childCount()):
                child = current.child(i)
                child.setCheckState(0, state)
                stack.append(child)
        self.tree.blockSignals(False)

    def values(self) -> tuple[str, str, dict[str, bool]]:
        """(preset name, picture tag, which layers are on)."""
        states = {key: item.checkState(0) == Qt.Checked for key, item in self._items.items()}
        return self.name.text().strip(), self.sprite.currentData() or "", states

    def _accept(self) -> None:
        if not self._layered:
            QMessageBox.warning(self, "No .psd picture", "Add a .psd file as a picture first.")
            return
        if not self.name.text().strip():
            QMessageBox.warning(self, "Name the preset", "Give the preset a name, for example: sad.")
            return
        self.accept()
