"""Editor widgets for the look settings: colour buttons, a font picker and a form for a whole style."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QWidget,
)

from ..model import ProjectError

FONT_FILTER = "Fonts (*.ttf *.otf)"

# (key, kind, label, [low, high] for numbers)
TEXT_FIELDS: list[tuple] = [
    ("font", "font", "Font"),
    ("size", "int", "Size (px)", 8, 300),
    ("bold", "bool", "Bold"),
    ("italic", "bool", "Italic"),
    ("align", "align", "Alignment"),
    ("color", "color", "Text colour"),
    ("stroke_color", "color", "Outline colour"),
    ("stroke_width", "int", "Outline width (px)", 0, 12),
    ("shadow_color", "color", "Shadow colour"),
    ("shadow_offset", "int", "Shadow distance (px)", 0, 16),
    ("opacity", "percent", "Text opacity"),
]
BUTTON_TEXT_EXTRA: list[tuple] = [("hover_color", "color", "Colour when the mouse is over it")]

BOX_FIELDS: list[tuple] = [
    ("fill", "color", "Fill colour"),
    ("fill_opacity", "percent", "Fill opacity"),
    ("hover_fill", "color", "Fill when the mouse is over it"),
    ("border", "color", "Border colour"),
    ("border_width", "int", "Border width (px)", 0, 12),
    ("border_opacity", "percent", "Border opacity"),
    ("radius", "int", "Corner rounding (px)", 0, 80),
]


def text_fields(with_hover: bool) -> list[tuple]:
    return TEXT_FIELDS + (BUTTON_TEXT_EXTRA if with_hover else [])


class ColourButton(QPushButton):
    """Shows a colour as its hex code. Click to pick another."""

    changed = Signal()

    def __init__(self, value: str):
        super().__init__()
        self.setCursor(self.cursor())
        self._value = value
        self.set_value(value)
        self.clicked.connect(self._pick)

    def value(self) -> str:
        return self._value

    def set_value(self, hex_value: str) -> None:
        self._value = hex_value
        self.setText(hex_value)
        text = "#000000" if QColor(hex_value).lightness() > 140 else "#ffffff"
        self.setStyleSheet(f"background: {hex_value}; color: {text};")

    def _pick(self) -> None:
        colour = QColorDialog.getColor(QColor(self._value), self, "Pick a colour")
        if colour.isValid():
            self.set_value(colour.name())
            self.changed.emit()


class FontPicker(QWidget):
    """A drop-down of the story's font files, with a button to add another."""

    changed = Signal()

    def __init__(self, doc, current: str):
        super().__init__()
        self.doc = doc
        self.combo = QComboBox()
        add = QPushButton("Add font…")
        add.clicked.connect(self._import)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.combo, 1)
        row.addWidget(add)
        self._fill(current)
        self.combo.currentIndexChanged.connect(lambda _i: self.changed.emit())

    def _fill(self, current: str) -> None:
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem("Default font", "")
        files = self.doc.list_assets("font")
        for rel in files:
            self.combo.addItem(Path(rel).name, rel)
        if current and current not in files:
            self.combo.addItem(f"{Path(current).name} (missing)", current)
        self.combo.setCurrentIndex(max(0, self.combo.findData(current)))
        self.combo.blockSignals(False)

    def value(self) -> str:
        return self.combo.currentData() or ""

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a font file", "", FONT_FILTER)
        if not path:
            return
        try:
            rel = self.doc.import_asset(Path(path))
        except ProjectError as exc:
            QMessageBox.warning(self, "Cannot add that font", str(exc))
            return
        self._fill(rel)
        self.changed.emit()


class StyleForm(QWidget):
    """One form with a control for each field of a style. ``value()`` gives the style back."""

    changed = Signal()

    def __init__(self, doc, style: dict[str, Any], fields: list[tuple]):
        super().__init__()
        self.fields = fields
        self.widgets: dict[str, QWidget] = {}
        form = QFormLayout(self)
        for spec in fields:
            key, kind, label = spec[0], spec[1], spec[2]
            if kind == "font":
                widget = FontPicker(doc, style.get(key, ""))
                widget.changed.connect(self.changed.emit)
            elif kind == "color":
                widget = ColourButton(style[key])
                widget.changed.connect(self.changed.emit)
            elif kind == "int":
                widget = QSpinBox()
                widget.setRange(spec[3], spec[4])
                widget.setValue(int(style[key]))
                widget.valueChanged.connect(lambda _v: self.changed.emit())
            elif kind == "percent":
                widget = QSpinBox()
                widget.setRange(0, 100)
                widget.setSuffix(" %")
                widget.setValue(round(float(style[key]) * 100))
                widget.valueChanged.connect(lambda _v: self.changed.emit())
            elif kind == "bool":
                widget = QCheckBox()
                widget.setChecked(bool(style[key]))
                widget.toggled.connect(lambda _c: self.changed.emit())
            else:  # align
                widget = QComboBox()
                for text, value in (("Left", "left"), ("Centre", "center"), ("Right", "right")):
                    widget.addItem(text, value)
                widget.setCurrentIndex(max(0, widget.findData(style[key])))
                widget.currentIndexChanged.connect(lambda _i: self.changed.emit())
            self.widgets[key] = widget
            form.addRow(label, widget)

    def value(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for spec in self.fields:
            key, kind = spec[0], spec[1]
            widget = self.widgets[key]
            if kind in ("font", "color"):
                out[key] = widget.value()
            elif kind in ("int",):
                out[key] = widget.value()
            elif kind == "percent":
                out[key] = widget.value() / 100
            elif kind == "bool":
                out[key] = widget.isChecked()
            else:
                out[key] = widget.currentData()
        return out
