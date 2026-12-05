"""Editor dialog for the in-game button bar and the config screen.

Opened from the editor's Tools menu. Changes are one undoable edit.
"""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .style_widgets import ColourButton, FontPicker
from .textbox_ui import TextboxTab
from ..ui_config import (
    ALL_ACTIONS,
    DEFAULT_SETTINGS,
    SIZE_PRESETS,
    clean_shortcuts,
    clean_style,
    settings_defs,
    shortcut_layout,
)

SIZE_PRESET_PERCENT = {name: value * 100 for name, value in SIZE_PRESETS.items()}


class BarPreview(QWidget):
    """A small picture of the game screen with the button bar drawn where it will be."""

    def __init__(self):
        super().__init__()
        self.cfg: dict = {}
        self.setMinimumSize(320, 180)

    def set_config(self, cfg: dict) -> None:
        self.cfg = cfg
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = 1280, 720
        scale = min(self.width() / W, self.height() / H)
        ox = (self.width() - W * scale) / 2
        oy = (self.height() - H * scale) / 2
        p.translate(ox, oy)
        p.scale(scale, scale)

        # a stand-in for the story: sky, ground and a dialogue box
        p.fillRect(0, 0, W, H, QColor("#2c3a4a"))
        p.fillRect(0, int(H * 0.6), W, int(H * 0.4), QColor("#3d4f3a"))
        box = QRectF(W * 0.2, H * 0.74, W * 0.6, H * 0.2)
        p.fillRect(box, QColor(12, 14, 24, 200))
        p.setPen(QColor("#ffffff"))
        font = QFont()
        font.setPixelSize(34)
        p.setFont(font)
        p.drawText(box.adjusted(30, 0, -30, 0), Qt.AlignVCenter | Qt.AlignLeft, "Dialogue appears here.")

        if self.cfg.get("enabled", True):
            accent = QColor(self.cfg.get("accent", "#e8799b"))
            for action, label, (x, y, w, h) in shortcut_layout(self.cfg, W, H):
                rect = QRectF(x, y, w, h)
                path = QPainterPath()
                path.addRoundedRect(rect, 6, 6)
                bg = QColor(20, 22, 30)
                bg.setAlphaF(self.cfg.get("opacity", 0.85))
                p.fillPath(path, bg)
                p.setPen(Qt.NoPen)
                p.setBrush(accent)
                m = h * 0.2
                cx, cy = x + h * 0.5, y + h / 2
                p.drawPolygon(QPolygonF([QPointF(cx, cy - m), QPointF(cx + m, cy),
                                         QPointF(cx, cy + m), QPointF(cx - m, cy)]))
                font.setPixelSize(max(8, int(h * 0.42)))
                p.setFont(font)
                p.setPen(QColor("#ffffff"))
                p.drawText(rect.adjusted(h * 0.85, 0, -6, 0), Qt.AlignVCenter | Qt.AlignLeft, label)
        p.end()


class ButtonBarTab(QWidget):
    """Where the bar sits, how big it is, and which buttons it has. A preview shows it live."""

    POSITIONS = [("Top", "top"), ("Bottom", "bottom"), ("Left", "left"), ("Right", "right")]
    SIZES = [("Small", "small"), ("Medium", "medium"), ("Large", "large")]

    def __init__(self, cfg: dict, accent: str = "#e8799b"):
        super().__init__()
        self.cfg = copy.deepcopy(cfg)
        self.accent = accent
        self._current_anchor = cfg["anchor"]

        self.enabled = QCheckBox("Show the button bar during play")
        self.enabled.setChecked(cfg["enabled"])

        # position: four edges
        self.position_group = QButtonGroup(self)
        position_row = QHBoxLayout()
        self.position_buttons: dict[str, QPushButton] = {}
        for text, value in self.POSITIONS:
            button = self._choice_button(text)
            self.position_group.addButton(button)
            self.position_buttons[value] = button
            position_row.addWidget(button)
            button.clicked.connect(lambda _c=False, v=value: self._set_anchor(v))
        self.margin = self._int(0, 300, cfg["margin"], " px")

        # size: presets plus a fine adjustment
        self.size_group = QButtonGroup(self)
        size_row = QHBoxLayout()
        self.size_buttons: dict[str, QPushButton] = {}
        for text, value in self.SIZES:
            button = self._choice_button(text)
            self.size_group.addButton(button)
            self.size_buttons[value] = button
            size_row.addWidget(button)
            button.clicked.connect(lambda _c=False, v=value: self._set_size(v))
        self.scale = QDoubleSpinBox()
        self.scale.setRange(50, 200)
        self.scale.setSuffix(" %")
        self.scale.setSingleStep(5)
        self.scale.setValue(cfg["scale"] * 100)

        self.orientation = QComboBox()
        self.orientation.addItem("Stacked (vertical)", "vertical")
        self.orientation.addItem("In a row (horizontal)", "horizontal")
        self.orientation.setCurrentIndex(0 if cfg["orientation"] == "vertical" else 1)
        self.button_w = self._int(40, 800, cfg["button_width"], " px")
        self.button_h = self._int(16, 300, cfg["button_height"], " px")
        self.spacing = self._int(0, 80, cfg["spacing"], " px")
        self.opacity = self._percent(cfg["opacity"] * 100, " %")

        form = QFormLayout()
        form.addRow(self.enabled)
        form.addRow("Position", self._wrap(position_row))
        form.addRow("Distance from that edge", self.margin)
        form.addRow("Size", self._wrap(size_row))
        form.addRow("Fine size (scale)", self.scale)
        form.addRow("Orientation", self.orientation)
        form.addRow("Button width", self.button_w)
        form.addRow("Button height", self.button_h)
        form.addRow("Gap between buttons", self.spacing)
        form.addRow("Background opacity", self.opacity)

        # the buttons themselves: tick to show, rename, reorder
        self.list = QListWidget()
        self.label = QLineEdit()
        self.label.setMaxLength(20)
        self.up = QPushButton("Move up")
        self.down = QPushButton("Move down")
        self.up.clicked.connect(lambda: self._move(-1))
        self.down.clicked.connect(lambda: self._move(1))
        self.list.currentRowChanged.connect(self._row_changed)
        self.label.textChanged.connect(self._label_changed)
        self.list.itemChanged.connect(lambda _item: self._refresh())
        buttons_box = QHBoxLayout()
        buttons_box.addWidget(self.up)
        buttons_box.addWidget(self.down)
        buttons_box.addStretch(1)

        side = QVBoxLayout()
        side.addWidget(QLabel("Buttons, in order. Tick to show, select one to rename it."))
        side.addWidget(self.list, 1)
        side.addLayout(buttons_box)
        side.addWidget(QLabel("Label"))
        side.addWidget(self.label)

        self.preview = BarPreview()
        preview_box = QVBoxLayout()
        preview_box.addWidget(QLabel("Preview (updates as you change things)"))
        preview_box.addWidget(self.preview, 1)

        right = QVBoxLayout()
        right.addLayout(preview_box, 3)
        right.addLayout(side, 2)

        layout = QHBoxLayout(self)
        layout.addLayout(form, 1)
        layout.addLayout(right, 1)

        for widget in (self.enabled, self.margin, self.scale, self.orientation,
                       self.button_w, self.button_h, self.spacing, self.opacity):
            signal = widget.toggled if isinstance(widget, QCheckBox) else (
                widget.currentIndexChanged if isinstance(widget, QComboBox) else widget.valueChanged)
            signal.connect(lambda *_a: self._refresh())
        self._sync_presets()
        self._fill_list()

    # ----------------------------------------------------------- helpers
    def _wrap(self, layout) -> QWidget:
        holder = QWidget()
        layout.setContentsMargins(0, 0, 0, 0)
        holder.setLayout(layout)
        return holder

    def _choice_button(self, text: str) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _percent(self, value: float, suffix: str) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(0, 100)
        spin.setSuffix(suffix)
        spin.setValue(int(round(value)))
        return spin

    def _int(self, low: int, high: int, value: int, suffix: str) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setSuffix(suffix)
        spin.setValue(int(value))
        return spin

    def _set_anchor(self, anchor: str) -> None:
        # top and bottom read best as a row, left and right as a column; the author can still change it
        self.orientation.setCurrentIndex(1 if anchor in ("top", "bottom") else 0)
        self._current_anchor = anchor
        self._refresh()

    def _set_size(self, name: str) -> None:
        self.scale.setValue(SIZE_PRESET_PERCENT[name])
        self._refresh()

    def _sync_presets(self) -> None:
        for name, button in self.size_buttons.items():
            button.setChecked(abs(self.scale.value() - SIZE_PRESET_PERCENT[name]) < 0.5)
        for value, button in self.position_buttons.items():
            button.setChecked(value == self._current_anchor)

    # ------------------------------------------------------- the data
    def _collect(self) -> dict:
        for i in range(self.list.count()):
            self.cfg["buttons"][i]["enabled"] = self.list.item(i).checkState() == Qt.Checked
        self.cfg.update(
            enabled=self.enabled.isChecked(),
            anchor=self._current_anchor,
            margin=self.margin.value(),
            scale=self.scale.value() / 100,
            orientation=self.orientation.currentData(),
            button_width=self.button_w.value(),
            button_height=self.button_h.value(),
            spacing=self.spacing.value(),
            opacity=self.opacity.value() / 100,
        )
        return clean_shortcuts(self.cfg)

    def _refresh(self) -> None:
        self._sync_presets()
        cfg = self._collect()
        cfg["accent"] = self.accent
        self.preview.set_config(cfg)

    def _fill_list(self, keep_row: int = -1) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for button in self.cfg["buttons"]:
            item = QListWidgetItem(f"{ALL_ACTIONS[button['action']]}  →  “{button['label']}”")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if button["enabled"] else Qt.Unchecked)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if keep_row >= 0:
            self.list.setCurrentRow(keep_row)
        elif self.list.count():
            self.list.setCurrentRow(0)
        self._refresh()

    def _row_changed(self, row: int) -> None:
        self.label.blockSignals(True)
        self.label.setText(self.cfg["buttons"][row]["label"] if row >= 0 else "")
        self.label.blockSignals(False)

    def _label_changed(self, text: str) -> None:
        row = self.list.currentRow()
        if row >= 0:
            self.cfg["buttons"][row]["label"] = text or ALL_ACTIONS[self.cfg["buttons"][row]["action"]]
            self._fill_list(row)

    def _move(self, delta: int) -> None:
        row = self.list.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < len(self.cfg["buttons"]):
            return
        buttons = self.cfg["buttons"]
        buttons[row], buttons[target] = buttons[target], buttons[row]
        self._fill_list(target)

    def result(self) -> dict:
        return self._collect()


class ConfigTab(QWidget):
    """Choose which config-screen options a story offers, and their defaults."""

    def __init__(self, current: list[dict]):
        super().__init__()
        known = {d["id"]: d for d in current}
        candidates = list(current) + [d for d in DEFAULT_SETTINGS if d["id"] not in known]
        self.rows: list[tuple[QCheckBox, QLineEdit, QWidget, dict]] = []

        grid = QFormLayout()
        for d in candidates:
            shown = QCheckBox(f"{d['id']}")
            shown.setChecked(d["id"] in known)
            name = QLineEdit(d["label"])
            name.setMaxLength(40)
            default = self._default_widget(d, known.get(d["id"], d))
            grid.addRow(shown, self._pair(name, default))
            self.rows.append((shown, name, default, d))
        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addStretch(1)

    def _pair(self, name: QLineEdit, default: QWidget) -> QWidget:
        holder = QWidget()
        box = QHBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(name, 1)
        box.addWidget(default, 1)
        return holder

    def _default_widget(self, d: dict, current: dict) -> QWidget:
        if d["kind"] == "choice":
            combo = QComboBox()
            for option in d["options"]:
                combo.addItem(option["label"], option["value"])
            combo.setCurrentIndex(max(0, combo.findData(current.get("default", d["default"]))))
            return combo
        if d["kind"] == "toggle":
            box = QCheckBox("On by default")
            box.setChecked(bool(current.get("default", d["default"])))
            return box
        spin = QSpinBox()
        spin.setRange(int(d["min"]), int(d["max"]))
        spin.setSingleStep(int(d["step"]))
        spin.setValue(int(current.get("default", d["default"])))
        return spin

    def result(self) -> list[dict]:
        out = []
        for shown, name, default, d in self.rows:
            if not shown.isChecked():
                continue
            item = dict(d)
            item["label"] = name.text() or d["label"]
            if isinstance(default, QComboBox):
                item["default"] = default.currentData()
            elif isinstance(default, QCheckBox):
                item["default"] = default.isChecked()
            else:
                item["default"] = default.value()
            out.append(item)
        return out


class LookTab(QWidget):
    """The config screen's font, title, colours, card style and sizes."""

    def __init__(self, doc, style: dict):
        super().__init__()
        self.style = clean_style(style)
        self.title = QLineEdit(self.style["title"])
        self.title.setMaxLength(24)
        self.font = FontPicker(doc, self.style["font"])
        self.colours: dict[str, ColourButton] = {}
        self.sizes: dict[str, QSpinBox] = {}
        self.card_opacity = QSpinBox()
        self.card_opacity.setRange(0, 100)
        self.card_opacity.setSuffix(" %")
        self.card_opacity.setValue(round(self.style["card_opacity"] * 100))

        form = QFormLayout(self)
        form.addRow("Screen title", self.title)
        form.addRow("Font", self.font)
        for key, label in (
            ("accent", "Accent colour (buttons, markers)"),
            ("background", "Background colour"),
            ("title_color", "Title colour"),
            ("heading_color", "Heading colour"),
            ("text_color", "Text colour"),
            ("card_color", "Card colour"),
            ("border_color", "Card border colour"),
            ("pill_color", "Option button colour"),
            ("selected_color", "Chosen option colour"),
        ):
            self.colours[key] = ColourButton(self.style[key])
            form.addRow(label, self.colours[key])
        for key, label, low, high, suffix in (
            ("title_size", "Title size (px)", 8, 120, " px"),
            ("text_size", "Text size (px)", 8, 60, " px"),
            ("border_width", "Card border width (px)", 0, 12, " px"),
            ("radius", "Corner rounding (px)", 0, 40, " px"),
        ):
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setSuffix(suffix)
            spin.setValue(int(self.style[key]))
            self.sizes[key] = spin
            form.addRow(label, spin)
        form.addRow("Card opacity", self.card_opacity)
        form.addRow(QLabel("Outlines and shadows are set in the Title screen's Look tab."))

    def result(self) -> dict:
        raw = {
            "title": self.title.text().strip() or "Config",
            "font": self.font.value(),
            "card_opacity": self.card_opacity.value() / 100,
        }
        raw.update({key: button.value() for key, button in self.colours.items()})
        raw.update({key: spin.value() for key, spin in self.sizes.items()})
        return clean_style(raw)


def edit_game_ui(parent, doc) -> bool:
    """Open the dialog; apply the result as one undoable change. Returns True if applied."""
    project = doc.project
    dialog = QDialog(parent)
    dialog.setWindowTitle("Game buttons and config screen")
    dialog.resize(900, 520)

    look = clean_style(project.ui.get("config_style"))
    buttons_tab = ButtonBarTab(clean_shortcuts(project.ui.get("shortcuts")), look["accent"])
    config_tab = ConfigTab(settings_defs(project.ui.get("settings")))
    look_tab = LookTab(doc, project.ui.get("config_style"))
    box_tab = TextboxTab(doc, project.ui.get("dialogue_box"))
    tabs = QTabWidget()
    tabs.addTab(buttons_tab, "Button bar")
    tabs.addTab(config_tab, "Config screen")
    tabs.addTab(look_tab, "Look")
    tabs.addTab(box_tab, "Dialogue box")

    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(tabs)
    layout.addWidget(box)

    if dialog.exec() != QDialog.Accepted:
        return False
    shortcuts = buttons_tab.result()
    settings = config_tab.result()
    style = look_tab.result()
    box = box_tab.result()
    with doc.edit(key="game-ui"):
        doc.project.ui["shortcuts"] = shortcuts
        doc.project.ui["settings"] = settings
        doc.project.ui["config_style"] = style
        doc.project.ui["dialogue_box"] = box
    return True
