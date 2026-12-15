"""The 'Add PSD preset' dialog: pick a .psd picture, tick its layers, frame it, and see it on a stage.

The preview is drawn with the same code the game uses, on a stage the size of the story's
screen, so what you see here is where the character will stand. Drag the character to move
it; Size, Across, Height and Mirror fine-tune it.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..engine import StageEntry
from .theme import T
from ..layers import walk
from ..render import Renderer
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


class StagePreview(QWidget):
    """The story's stage with one character on it. Drag the character to place it."""

    framingChanged = Signal(float, float)  # across (fraction of width), height (percent of screen)

    def __init__(self, renderer: Renderer, cid: str, parent=None):
        super().__init__(parent)
        self.renderer = renderer
        self.cid = cid
        self.entry = StageEntry("", 0.5, 0.0, 1.0, False, None)
        self.sprite_rel = ""
        self._drag = False
        self.setMinimumSize(QSize(360, 220))
        self.setMouseTracking(False)
        self.setCursor(Qt.OpenHandCursor)

    def set_entry(self, entry: StageEntry) -> None:
        self.entry = entry
        self.update()

    def stage_rect(self) -> QRectF:
        """The stage, fitted into the widget and keeping the screen's shape."""
        width, height = self.renderer.W, self.renderer.H
        margin = 10
        avail = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)
        scale = min(avail.width() / width, avail.height() / height)
        w, h = width * scale, height * scale
        return QRectF(avail.center().x() - w / 2, avail.center().y() - h / 2, w, h)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = self.stage_rect()
        painter.fillRect(self.rect(), QColor(T.letterbox))
        painter.fillRect(rect, QColor(T.surface))
        painter.setPen(QPen(QColor(T.border), 1))
        painter.drawRect(rect)
        painter.save()
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / self.renderer.W, rect.height() / self.renderer.H)
        if self.sprite_rel and self.cid:
            self.renderer.paint_sprite(painter, self.cid, self.entry, 1.0)
        painter.restore()
        painter.end()

    def _move_to(self, point: QPointF) -> None:
        rect = self.stage_rect()
        across = (point.x() - rect.left()) / rect.width()
        lift = (rect.bottom() - point.y()) / rect.height() * 100  # feet above the bottom edge, percent
        across = max(0.0, min(1.0, across))
        lift = max(-300.0, min(100.0, lift))
        self.framingChanged.emit(across, lift)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag = True
            self.setCursor(Qt.ClosedHandCursor)
            self._move_to(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._drag:
            self._move_to(event.position())

    def mouseReleaseEvent(self, _event) -> None:
        self._drag = False
        self.setCursor(Qt.OpenHandCursor)


class PresetDialog(QDialog):
    def __init__(self, doc: Document, cid: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add PSD preset")
        self.resize(900, 640)
        self.doc = doc
        self.cid = cid
        char = doc.project.characters[cid]
        self._layered = [
            (tag, rel) for tag, rel in char.sprites.items() if doc.sprite_sheet(rel) is not None
        ]
        self.renderer = Renderer(doc.project)

        # -- left: name, picture, layers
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
        self.tree.setMinimumHeight(260)
        self._items: dict[str, QTreeWidgetItem] = {}
        self._sheet = None
        self.tree.itemChanged.connect(self._cascade)
        self.tree.itemChanged.connect(lambda *_a: self._refresh_preview())
        left = QVBoxLayout()
        left.addLayout(form)
        left.addWidget(QLabel("Layers this look shows. Ticking a group switches all of its layers."))
        left.addWidget(self.tree, 1)

        # -- right: preview and framing
        self.preview = StagePreview(self.renderer, cid)
        self.preview.framingChanged.connect(self._dragged)
        self.size_box = self._spin(100, 20, 350, "%")
        self.across_box = self._spin(50, 0, 100, "%")
        self.lift_box = self._spin(0, -300, 100, "%")
        self.flip_box = QCheckBox("Mirror sideways")
        for box in (self.size_box, self.across_box, self.lift_box):
            box.valueChanged.connect(lambda _v: self._refresh_preview())
        self.flip_box.toggled.connect(lambda _v: self._refresh_preview())
        framing = QGroupBox("Position and size")
        grid = QFormLayout(framing)
        grid.addRow("Size", self.size_box)
        grid.addRow("Across", self.across_box)
        grid.addRow("Height", self.lift_box)
        grid.addRow("", self.flip_box)
        hint = QLabel("Drag the character in the preview to place it.")
        hint.setWordWrap(True)
        right = QVBoxLayout()
        right.addWidget(QLabel("Preview"))
        right.addWidget(self.preview, 1)
        right.addWidget(hint)
        right.addWidget(framing)

        body = QHBoxLayout()
        body.addLayout(left, 1)
        body.addLayout(right, 2)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        outer = QVBoxLayout(self)
        outer.addLayout(body, 1)
        outer.addWidget(buttons)

        self.sprite.currentIndexChanged.connect(lambda _i: self._load())
        self._load()

    @staticmethod
    def _spin(value: int, low: int, high: int, suffix: str) -> QSpinBox:
        box = QSpinBox()
        box.setRange(low, high)
        box.setSuffix(suffix)
        box.setValue(value)
        return box

    def _load(self) -> None:
        if not self._layered:
            return
        tag = self.sprite.currentData()
        self.preview.sprite_rel = self.doc.project.characters[self.cid].sprites[tag]
        self._sheet = self.doc.sprite_sheet(self.preview.sprite_rel)
        self.tree.blockSignals(True)
        self._items = fill_layer_tree(self.tree, self._sheet, {})
        self.tree.blockSignals(False)
        self._refresh_preview()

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

    def _dragged(self, across: float, lift: float) -> None:
        for box in (self.across_box, self.lift_box):
            box.blockSignals(True)
        self.across_box.setValue(round(across * 100))
        self.lift_box.setValue(round(lift))
        for box in (self.across_box, self.lift_box):
            box.blockSignals(False)
        self._refresh_preview()

    def states(self) -> dict[str, bool]:
        return {key: item.checkState(0) == Qt.Checked for key, item in self._items.items()}

    def framing(self) -> dict:
        return {
            "pos": self.across_box.value() / 100,
            "lift": self.lift_box.value(),
            "scale": self.size_box.value(),
            "flip": self.flip_box.isChecked(),
        }

    def _refresh_preview(self) -> None:
        if not self._sheet:
            return
        framing = self.framing()
        self.preview.set_entry(StageEntry(
            self.sprite.currentData() or "",
            framing["pos"],
            framing["lift"] / 100,
            framing["scale"] / 100,
            framing["flip"],
            self.states(),
        ))

    def values(self) -> tuple[str, str, dict[str, bool], dict]:
        """(preset name, picture tag, which layers are on, framing)."""
        return self.name.text().strip(), self.sprite.currentData() or "", self.states(), self.framing()

    def _accept(self) -> None:
        if not self._layered:
            QMessageBox.warning(self, "No .psd picture", "Add a .psd file as a picture first.")
            return
        if not self.name.text().strip():
            QMessageBox.warning(self, "Name the preset", "Give the preset a name, for example: sad.")
            return
        self.accept()
