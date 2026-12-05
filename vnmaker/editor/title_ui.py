"""Editor dialog for the title screen, opened from the Story menu.

Four tabs: the layout (background, music, where the title and the buttons
sit, the button names and order, with a live preview), the look (fonts,
colours, outlines, shadows, opacity), the gallery pictures, and the help text.
Everything is applied as one undoable change.
"""
from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QScrollArea,
    QLabel,
    QAbstractItemView,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..extras import render_gallery_preview
from ..saveload import render_save_preview
from ..model import ProjectError
from ..render import Renderer
from ..styling import paint_title_screen, register_fonts
from ..ui_config import (
    BOX_STYLE_DEFAULT,
    DEFAULT_GALLERY_OPTIONS,
    DEFAULT_HELP,
    SIZE_PRESETS,
    TITLE_ACTIONS,
    TITLE_STYLE_DEFAULT,
    clean_style,
    SAVE_BOOL_KEYS,
    SAVE_COLOR_KEYS,
    SAVE_INT_RANGES,
    SAVE_TEXT_KEYS,
    DEFAULT_SAVE_OPTIONS,
    clean_save_options,
    clean_title,
    title_layout,
)
from .style_widgets import BOX_FIELDS, ColourButton, StyleForm, text_fields
from .widgets import fit_combo

ANCHOR_CHOICES = [("Top", "top"), ("Centre", "center"), ("Bottom", "bottom"), ("Left", "left"), ("Right", "right")]
SIZE_CHOICES = [("Small", "small"), ("Medium", "medium"), ("Large", "large")]
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
SOUND_FILTER = "Sounds (*.wav *.ogg *.mp3 *.flac *.m4a)"


def _choice(text: str) -> QPushButton:
    button = QPushButton(text)
    button.setCheckable(True)
    button.setCursor(Qt.PointingHandCursor)
    return button


def _wrap(layout) -> QWidget:
    holder = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    holder.setLayout(layout)
    return holder


def _int(low: int, high: int, value: int, suffix: str) -> QSpinBox:
    spin = QSpinBox()
    spin.setRange(low, high)
    spin.setSuffix(suffix)
    spin.setValue(int(value))
    return spin


def _asset_combo(doc, kind: str, empty_text: str | None, current: str) -> QComboBox:
    """A drop-down of the project's pictures or sounds. Keeps a saved choice even if its file is gone."""
    combo = QComboBox()
    if empty_text is not None:
        combo.addItem(empty_text, "")
    files = doc.list_assets(kind)
    for rel in files:
        combo.addItem(rel, rel)
    if current and current not in files:
        combo.addItem(f"{current} (missing)", current)
    combo.setCurrentIndex(max(0, combo.findData(current)))
    return fit_combo(combo)


class TitlePreview(QWidget):
    """The title screen as the player will see it, drawn by the same code the player uses."""

    def __init__(self, project):
        super().__init__()
        self.project = project
        self.renderer = Renderer(project)
        self.fonts: dict[str, str] = {}
        self.cfg: dict = {}
        self.setMinimumSize(480, 270)

    def set_config(self, cfg: dict) -> None:
        self.cfg = cfg
        self.fonts = register_fonts(self.project)  # picks up fonts added since the last change
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        W, H = self.project.width, self.project.height
        scale = min(self.width() / W, self.height() / H)
        p.translate((self.width() - W * scale) / 2, (self.height() - H * scale) / 2)
        p.scale(scale, scale)
        p.setClipRect(0, 0, W, H)

        layout = title_layout(self.cfg, W, H)
        title_rect = QRectF(*layout["title"]) if layout["title"] is not None else None
        buttons = [(QRectF(*rect), label) for _action, label, rect in layout["buttons"]]
        paint_title_screen(p, self.renderer, self.cfg, self.fonts, title_rect, self.project.title, buttons, -1)
        p.end()


class TitleTab(QWidget):
    """Background, music, placement of the title and the menu, and the six buttons."""

    def __init__(self, doc, cfg: dict):
        super().__init__()
        self.doc = doc
        self.buttons: list[dict] = copy.deepcopy(cfg["buttons"])
        self.anchors = {"title": cfg["title"]["anchor"], "menu": cfg["menu"]["anchor"]}
        self.style: dict = copy.deepcopy(cfg["style"])
        self._anchor_buttons: dict[str, dict[str, QPushButton]] = {}
        self._size_buttons: dict[str, QPushButton] = {}

        # pictures and music
        self.background = _asset_combo(doc, "image", "No picture (plain colour)", cfg["background"])
        self.music = _asset_combo(doc, "audio", "No music", cfg["music"])
        add_picture = QPushButton("Add picture…")
        add_picture.clicked.connect(lambda: self._import(self.background, "image", PICTURE_FILTER))
        add_music = QPushButton("Add music…")
        add_music.clicked.connect(lambda: self._import(self.music, "audio", SOUND_FILTER))

        # the title text
        self.title_show = QCheckBox("Show the story title")
        self.title_show.setChecked(cfg["title"]["show"])
        self.title_margin = _int(0, 600, cfg["title"]["margin"], " px")

        # the menu
        self.menu_margin = _int(0, 600, cfg["menu"]["margin"], " px")
        self.orientation = QComboBox()
        self.orientation.addItem("Stacked (vertical)", "vertical")
        self.orientation.addItem("In a row (horizontal)", "horizontal")
        self.orientation.setCurrentIndex(0 if cfg["menu"]["orientation"] == "vertical" else 1)
        self.scale = QDoubleSpinBox()
        self.scale.setRange(50, 200)
        self.scale.setSuffix(" %")
        self.scale.setSingleStep(5)
        self.scale.setValue(cfg["menu"]["scale"] * 100)
        self.button_w = _int(80, 800, cfg["menu"]["button_width"], " px")
        self.button_h = _int(16, 300, cfg["menu"]["button_height"], " px")
        self.spacing = _int(0, 80, cfg["menu"]["spacing"], " px")

        form = QFormLayout()
        form.addRow("Background", _wrap(self._row(self.background, add_picture)))
        form.addRow("Music", _wrap(self._row(self.music, add_music)))
        form.addRow(self.title_show)
        form.addRow("Title position", self._anchor_row("title"))
        form.addRow("Title distance from edge", self.title_margin)
        form.addRow("Button position", self._anchor_row("menu"))
        form.addRow("Buttons distance from edge", self.menu_margin)
        form.addRow("Button size", self._size_row())
        form.addRow("Fine size (scale)", self.scale)
        form.addRow("Orientation", self.orientation)
        form.addRow("Button width", self.button_w)
        form.addRow("Button height", self.button_h)
        form.addRow("Gap between buttons", self.spacing)

        # the six buttons: tick to show, rename, reorder
        self.list = QListWidget()
        self.label = QLineEdit()
        self.label.setMaxLength(20)
        up = QPushButton("Move up")
        down = QPushButton("Move down")
        up.clicked.connect(lambda: self._move(-1))
        down.clicked.connect(lambda: self._move(1))
        self.list.currentRowChanged.connect(self._row_changed)
        self.label.textChanged.connect(self._label_changed)
        self.list.itemChanged.connect(lambda _item: self._refresh())
        order = QHBoxLayout()
        order.addWidget(up)
        order.addWidget(down)
        order.addStretch(1)
        side = QVBoxLayout()
        side.addWidget(QLabel("Buttons, in order. Tick to show, select one to rename it."))
        side.addWidget(self.list, 1)
        side.addLayout(order)
        side.addWidget(QLabel("Button text"))
        side.addWidget(self.label)

        self.preview = TitlePreview(doc.project)
        right = QVBoxLayout()
        right.addWidget(QLabel("Preview (updates as you change things)"))
        right.addWidget(self.preview, 3)
        right.addLayout(side, 2)

        layout = QHBoxLayout(self)
        layout.addLayout(form, 1)
        layout.addLayout(right, 1)

        for widget in (self.background, self.music, self.title_show, self.title_margin, self.menu_margin,
                       self.orientation, self.scale, self.button_w, self.button_h, self.spacing):
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(lambda *_a: self._refresh())
            elif isinstance(widget, QCheckBox):
                widget.toggled.connect(lambda *_a: self._refresh())
            else:
                widget.valueChanged.connect(lambda *_a: self._refresh())
        self._fill_list()

    # ------------------------------------------------------------- widgets
    def _row(self, *widgets) -> QHBoxLayout:
        row = QHBoxLayout()
        for widget in widgets:
            row.addWidget(widget, 1)
        return row

    def _anchor_row(self, which: str) -> QWidget:
        group = QButtonGroup(self)
        group.setExclusive(True)
        row = QHBoxLayout()
        buttons: dict[str, QPushButton] = {}
        for text, value in ANCHOR_CHOICES:
            button = _choice(text)
            group.addButton(button)
            row.addWidget(button)
            buttons[value] = button
            button.clicked.connect(lambda _c=False, v=value, w=which: self._set_anchor(w, v))
        self._anchor_buttons[which] = buttons
        return _wrap(row)

    def _size_row(self) -> QWidget:
        group = QButtonGroup(self)
        group.setExclusive(True)
        row = QHBoxLayout()
        for text, name in SIZE_CHOICES:
            button = _choice(text)
            group.addButton(button)
            row.addWidget(button)
            self._size_buttons[name] = button
            button.clicked.connect(lambda _c=False, n=name: self._set_size(n))
        return _wrap(row)

    def _set_anchor(self, which: str, value: str) -> None:
        self.anchors[which] = value
        if which == "menu":  # a bar along the top or bottom reads best as a row
            self.orientation.setCurrentIndex(1 if value in ("top", "bottom") else 0)
        self._refresh()

    def _set_size(self, name: str) -> None:
        self.scale.setValue(SIZE_PRESETS[name] * 100)
        self._refresh()

    def _sync_widgets(self) -> None:
        for which, buttons in self._anchor_buttons.items():
            for value, button in buttons.items():
                button.setChecked(value == self.anchors[which])
        for name, button in self._size_buttons.items():
            button.setChecked(abs(self.scale.value() - SIZE_PRESETS[name] * 100) < 0.5)

    def _import(self, combo: QComboBox, kind: str, file_filter: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", file_filter)
        if not path:
            return
        try:
            rel = self.doc.import_asset(Path(path))
        except ProjectError as exc:
            QMessageBox.warning(self, "Cannot add that file", str(exc))
            return
        if combo.findData(rel) < 0:
            combo.addItem(rel, rel)
        combo.setCurrentIndex(combo.findData(rel))

    def set_style(self, style: dict) -> None:
        """Called by the Look tab whenever a font or colour changes."""
        self.style = style
        self._refresh()

    # ----------------------------------------------------------- the list
    def _fill_list(self, keep_row: int = -1) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for button in self.buttons:
            item = QListWidgetItem(f"{TITLE_ACTIONS[button['action']]}  →  “{button['label']}”")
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
        self.label.setText(self.buttons[row]["label"] if row >= 0 else "")
        self.label.blockSignals(False)

    def _label_changed(self, text: str) -> None:
        row = self.list.currentRow()
        if row >= 0:
            self.buttons[row]["label"] = text or TITLE_ACTIONS[self.buttons[row]["action"]]
            self._fill_list(row)

    def _move(self, delta: int) -> None:
        row = self.list.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < len(self.buttons):
            return
        self.buttons[row], self.buttons[target] = self.buttons[target], self.buttons[row]
        self._fill_list(target)

    # ------------------------------------------------------- the data
    def _collect(self) -> dict:
        for i in range(self.list.count()):
            self.buttons[i]["enabled"] = self.list.item(i).checkState() == Qt.Checked
        raw = {
            "background": self.background.currentData() or "",
            "music": self.music.currentData() or "",
            "title": {
                "show": self.title_show.isChecked(),
                "anchor": self.anchors["title"],
                "margin": self.title_margin.value(),
            },
            "menu": {
                "anchor": self.anchors["menu"],
                "margin": self.menu_margin.value(),
                "orientation": self.orientation.currentData(),
                "button_width": self.button_w.value(),
                "button_height": self.button_h.value(),
                "spacing": self.spacing.value(),
                "scale": self.scale.value() / 100,
            },
            "buttons": copy.deepcopy(self.buttons),
            "style": copy.deepcopy(self.style),
        }
        return clean_title(raw)

    def _refresh(self) -> None:
        self._sync_widgets()
        self.preview.set_config(self._collect())

    def result(self) -> dict:
        return self._collect()


class LookTitleTab(QWidget):
    """Fonts, colours, outlines, shadows and opacity for the title, the button text and the buttons."""

    def __init__(self, doc, style: dict, on_change):
        super().__init__()
        self.on_change = on_change
        self.forms: dict[str, StyleForm] = {}
        tabs = QTabWidget()
        sections = [
            ("title", "Story title", text_fields(with_hover=False)),
            ("button_text", "Button text", text_fields(with_hover=True)),
            ("button_box", "Button box", BOX_FIELDS),
        ]
        for key, label, fields in sections:
            form = StyleForm(doc, style.get(key, TITLE_STYLE_DEFAULT.get(key, BOX_STYLE_DEFAULT)), fields)
            form.changed.connect(self._changed)
            self.forms[key] = form
            tabs.addTab(form, label)
        note = QLabel(
            "Fonts come from font files in the story (Add font…). Outlines and shadows work on the title "
            "and button text. The button box sets how see-through the buttons are."
        )
        note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(note)
        layout.addWidget(tabs, 1)

    def _changed(self) -> None:
        self.on_change({key: form.value() for key, form in self.forms.items()})


LIST_STYLE = (
    "QListWidget { background: #1b1d26; color: #e8eaf0; border: 1px solid #3a3f4f; border-radius: 6px; }"
    "QListWidget::item { color: #e8eaf0; padding: 4px; }"
    "QListWidget::item:selected { background: #2f3650; color: #ffffff; }"
)
EDIT_THUMB = QSize(190, 107)


def _picture_icon(project, rel: str) -> QIcon:
    canvas = QPixmap(EDIT_THUMB)
    canvas.fill(QColor("#262a36"))
    picture = QPixmap(str(project.asset_path(rel)))
    painter = QPainter(canvas)
    if picture.isNull():
        painter.setPen(QColor("#e5484d"))
        painter.drawText(canvas.rect(), Qt.AlignCenter, "missing")
    else:
        scaled = picture.scaled(EDIT_THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap((EDIT_THUMB.width() - scaled.width()) // 2,
                           (EDIT_THUMB.height() - scaled.height()) // 2, scaled)
    painter.end()
    return QIcon(canvas)


class GalleryPreview(QLabel):
    """The gallery as the player shows it, drawn again after each change and scaled to fit here."""

    def __init__(self):
        super().__init__()
        self._picture = QPixmap()
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(360, 202)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setStyleSheet("background: #14151c; border: 1px solid #3a3f4f; border-radius: 6px;")

    def set_picture(self, picture: QPixmap) -> None:
        self._picture = picture
        self._show()

    def _show(self) -> None:
        if self._picture.isNull():
            return
        area = self.contentsRect().size()
        self.setPixmap(self._picture.scaled(area, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._show()


class GalleryTab(QWidget):
    """The CG gallery: which pictures, their names and captions, when each unlocks, and how the screen looks.

    Pictures are shown as thumbnails. Drag them to change their order. Select
    one to change it in the panel on the right, which also shows it large.
    """

    def __init__(self, doc, entries: list[dict], options: dict):
        super().__init__()
        self.doc = doc
        self.entries = copy.deepcopy(entries)
        self.options = dict(options)

        # the gallery screen as a whole
        self.heading = QLineEdit(self.options["title"])
        self.heading.setMaxLength(40)
        self.columns = QSpinBox()
        self.columns.setRange(2, 6)
        self.columns.setValue(int(self.options["columns"]))
        self.show_locked = QCheckBox("Show locked pictures as slots")
        self.show_locked.setChecked(bool(self.options["show_locked"]))
        self.locked_label = QLineEdit(self.options["locked_label"])
        self.locked_label.setMaxLength(24)
        overall = QHBoxLayout()
        overall.addWidget(QLabel("Heading"))
        overall.addWidget(self.heading, 2)
        overall.addWidget(QLabel("Per row"))
        overall.addWidget(self.columns)
        overall.addWidget(self.show_locked)
        overall.addWidget(QLabel("Label on locked"))
        overall.addWidget(self.locked_label, 1)

        # the look: card size and corners, the background and the colours
        o = self.options
        self._accent = clean_style(doc.project.ui.get("config_style"))["accent"]  # the story's accent colour
        self.card_scale = _int(50, 100, o["card_scale"], "%")
        self.card_radius = _int(0, 40, o["card_radius"], " px")
        self.card_colour = ColourButton(o["card_color"])
        self.background_colour = ColourButton(o["background_color"])
        self.background_image = _asset_combo(doc, "image", "None (plain colour)", o["background_image"])
        add_background = QPushButton("Add picture…")
        add_background.clicked.connect(self._import_background)
        picture_row = QHBoxLayout()
        picture_row.addWidget(self.background_image, 1)
        picture_row.addWidget(add_background)
        self.heading_colour = ColourButton(o["heading_color"] or self._accent)
        self.text_colour = ColourButton(o["text_color"])
        self.button_colour = ColourButton(o["accent_color"])
        cards_form = QFormLayout()
        cards_form.addRow("Card size", self.card_scale)
        cards_form.addRow("Corner rounding", self.card_radius)
        cards_form.addRow("Card frame", self.card_colour)
        colours_form = QFormLayout()
        colours_form.addRow("Background colour", self.background_colour)
        colours_form.addRow("Background picture", _wrap(picture_row))
        colours_form.addRow("Heading colour", self.heading_colour)
        colours_form.addRow("Text colour", self.text_colour)
        colours_form.addRow("Button colour", self.button_colour)
        standard = QPushButton("Standard look")
        standard.setToolTip("Puts back the default card size, corners, colours and background.")
        standard.clicked.connect(self._standard_look)
        self.look_preview = GalleryPreview()
        look_left = QVBoxLayout()
        look_left.addLayout(cards_form)
        look_left.addLayout(colours_form)
        look_left.addWidget(standard, 0, Qt.AlignRight)
        look_right = QVBoxLayout()
        look_right.addWidget(QLabel("Live preview: the gallery as the player sees it"))
        look_right.addWidget(self.look_preview, 1)
        look_page = QWidget()
        look_row = QHBoxLayout(look_page)
        look_row.addLayout(look_left, 1)
        look_row.addLayout(look_right, 2)

        # the thumbnails
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(EDIT_THUMB)
        self.list.setGridSize(QSize(EDIT_THUMB.width() + 22, EDIT_THUMB.height() + 50))
        self.list.setMovement(QListWidget.Snap)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setWordWrap(True)
        self.list.setStyleSheet(LIST_STYLE)
        self.list.setMinimumWidth(460)
        self.list.currentRowChanged.connect(self._row_changed)
        self.list.model().rowsMoved.connect(lambda *_a: QTimer.singleShot(0, self._sync_order))
        add_files = QPushButton("Add pictures…")
        add_files.clicked.connect(self._add_files)
        add_all = QPushButton("Add all pictures")
        add_all.clicked.connect(self._add_all)
        remove = QPushButton("Remove")
        remove.clicked.connect(self._remove)
        left_buttons = QHBoxLayout()
        for button in (add_files, add_all, remove):
            left_buttons.addWidget(button)
        left = QVBoxLayout()
        left.addWidget(self.list, 1)
        left.addLayout(left_buttons)

        # the selected picture
        self.preview = QLabel("Choose a picture")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(360, 203)
        self.preview.setStyleSheet("background: #14151c; border: 1px solid #3a3f4f; border-radius: 6px;")
        self.image = QComboBox()
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setPlaceholderText("Shown under the picture in the gallery")
        self.caption = QPlainTextEdit()
        self.caption.setPlaceholderText("Optional words shown under the picture when it is viewed full size")
        self.caption.setFixedHeight(70)
        self.unlocked = QCheckBox("Unlocked from the start (otherwise it unlocks when the story shows it)")
        form = QFormLayout()
        form.addRow("Picture", self.image)
        form.addRow("Name", self.name)
        form.addRow("Caption", self.caption)
        form.addRow(self.unlocked)
        self.hint = QLabel("A picture unlocks when a background step in the story shows it during play.")
        self.hint.setWordWrap(True)
        right = QVBoxLayout()
        right.addWidget(self.preview, 1)
        right.addLayout(form)
        right.addWidget(self.hint)

        body = QHBoxLayout()
        body.addLayout(left, 3)
        body.addLayout(right, 2)
        pages = QTabWidget()
        pages.addTab(_wrap(body), "Pictures")
        pages.addTab(look_page, "Look and preview")
        self._pages = pages
        layout = QVBoxLayout(self)
        layout.addLayout(overall)
        layout.addWidget(pages, 1)

        self._fill_images()
        self.image.currentIndexChanged.connect(lambda _i: self._edit())
        self.name.textChanged.connect(lambda _t: self._edit())
        self.caption.textChanged.connect(self._edit)
        self.unlocked.toggled.connect(lambda _c: self._edit())
        self._fill()

        # the live preview: redrawn a moment after any change to the gallery or its look
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._refresh_preview)
        soon = lambda *_args: self._refresh_preview_soon()  # noqa: E731
        for signal in (
            self.heading.textChanged, self.columns.valueChanged, self.show_locked.toggled,
            self.locked_label.textChanged, self.card_scale.valueChanged, self.card_radius.valueChanged,
            self.background_image.currentIndexChanged, self.card_colour.changed,
            self.background_colour.changed, self.heading_colour.changed, self.text_colour.changed,
            self.button_colour.changed, self.name.textChanged, self.caption.textChanged,
            self.unlocked.toggled, self.image.currentIndexChanged, self.list.model().rowsMoved,
            add_files.clicked, add_all.clicked, remove.clicked, self._pages.currentChanged,
        ):
            signal.connect(soon)
        self._refresh_preview_soon()

    # ------------------------------------------------------------ the list
    def _fill_images(self) -> None:
        self.image.blockSignals(True)
        self.image.clear()
        for rel in self.doc.list_assets("image"):
            self.image.addItem(rel, rel)
        self.image.blockSignals(False)

    def _label(self, entry: dict) -> str:
        name = entry["title"] or Path(entry["image"]).stem
        state = "unlocked from the start" if entry["unlocked"] else "unlocks in the story"
        return f"{name}\n{state}"

    def _fill(self, keep: int = -1) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for index, entry in enumerate(self.entries):
            item = QListWidgetItem(_picture_icon(self.doc.project, entry["image"]), self._label(entry))
            item.setData(Qt.UserRole, index)
            item.setTextAlignment(Qt.AlignCenter)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if self.entries:
            self.list.setCurrentRow(keep if 0 <= keep < len(self.entries) else 0)
        else:
            self._row_changed(-1)

    def _sync_order(self) -> None:
        """After a drag: rebuild the entries in the order the thumbnails now show."""
        order = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
        current = self.list.currentRow()
        self.entries = [self.entries[i] for i in order]
        self._fill(current)

    def _row_changed(self, row: int) -> None:
        enabled = row >= 0
        for widget in (self.image, self.name, self.caption, self.unlocked):
            widget.setEnabled(enabled)
        if not enabled:
            self.preview.setPixmap(QPixmap())
            self.preview.setText("No pictures yet. Add some with the buttons below.")
            return
        entry = self.entries[row]
        for widget in (self.image, self.name, self.caption, self.unlocked):
            widget.blockSignals(True)
        self.image.setCurrentIndex(max(0, self.image.findData(entry["image"])))
        self.name.setText(entry["title"])
        self.caption.setPlainText(entry.get("caption", ""))
        self.unlocked.setChecked(entry["unlocked"])
        for widget in (self.image, self.name, self.caption, self.unlocked):
            widget.blockSignals(False)
        self._show_preview(entry["image"])

    def _show_preview(self, rel: str) -> None:
        picture = QPixmap(str(self.doc.project.asset_path(rel)))
        if picture.isNull():
            self.preview.setPixmap(QPixmap())
            self.preview.setText("This picture is missing from the assets folder.")
        else:
            self.preview.setText("")
            self.preview.setPixmap(picture.scaled(self.preview.size(), Qt.KeepAspectRatio,
                                                  Qt.SmoothTransformation))

    def _edit(self) -> None:
        row = self.list.currentRow()
        if row < 0:
            return
        entry = self.entries[row]
        entry["image"] = self.image.currentData() or entry["image"]
        entry["title"] = self.name.text()
        entry["caption"] = self.caption.toPlainText()
        entry["unlocked"] = self.unlocked.isChecked()
        item = self.list.item(row)  # only the selected thumbnail changes, so typing stays quick
        item.setText(self._label(entry))
        item.setIcon(_picture_icon(self.doc.project, entry["image"]))

    # ------------------------------------------------------------ buttons
    def _add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Add pictures", "", PICTURE_FILTER)
        added = 0
        for path in paths:
            try:
                rel = self.doc.import_asset(Path(path))
            except ProjectError as exc:
                QMessageBox.warning(self, "Cannot add that picture", str(exc))
                continue
            added += self._add(rel)
        if added:
            self._fill_images()
            self._fill(len(self.entries) - 1)

    def _add_all(self) -> None:
        self._fill_images()
        added = sum(self._add(rel) for rel in self.doc.list_assets("image"))
        if added:
            self._fill(len(self.entries) - 1)

    def _add(self, rel: str) -> int:
        if any(entry["image"] == rel for entry in self.entries):
            return 0
        self.entries.append({"image": rel, "title": Path(rel).stem, "caption": "", "unlocked": False})
        return 1

    def _remove(self) -> None:
        row = self.list.currentRow()
        if row >= 0:
            del self.entries[row]
            self._fill(row)

    # ---------------------------------------------------------------- data
    def options_result(self) -> dict:
        heading = self.heading_colour.value()
        return clean_title({"gallery_options": {
            "title": self.heading.text().strip() or "Gallery",
            "columns": self.columns.value(),
            "show_locked": self.show_locked.isChecked(),
            "locked_label": self.locked_label.text().strip() or "Locked",
            "card_scale": self.card_scale.value(),
            "card_radius": self.card_radius.value(),
            "card_color": self.card_colour.value(),
            "background_color": self.background_colour.value(),
            "background_image": self.background_image.currentData() or "",
            # the story's accent colour is stored as "use the accent", so a later change to it follows through
            "heading_color": "" if heading == self._accent else heading,
            "text_color": self.text_colour.value(),
            "accent_color": self.button_colour.value(),
        }})["gallery_options"]

    def _refresh_preview_soon(self) -> None:
        self._preview_timer.start()

    def _refresh_preview(self) -> None:
        if not self.look_preview.isVisible():
            return  # redrawn when the Look page or this tab is shown
        size = QSize(self.doc.project.width, self.doc.project.height)
        self.look_preview.set_picture(render_gallery_preview(
            self.doc.project, self.entries, self.options_result(), self._accent, size, parent=self.look_preview))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_preview_soon()

    def _import_background(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", PICTURE_FILTER)
        if not path:
            return
        try:
            rel = self.doc.import_asset(Path(path))
        except ProjectError as exc:
            QMessageBox.warning(self, "Cannot add that picture", str(exc))
            return
        if self.background_image.findData(rel) < 0:
            self.background_image.addItem(rel, rel)
        self.background_image.setCurrentIndex(self.background_image.findData(rel))

    def _standard_look(self) -> None:
        d = DEFAULT_GALLERY_OPTIONS
        self.card_scale.setValue(d["card_scale"])
        self.card_radius.setValue(d["card_radius"])
        self.card_colour.set_value(d["card_color"])
        self.background_colour.set_value(d["background_color"])
        self.background_image.setCurrentIndex(0)  # the first entry is "no picture"
        self.heading_colour.set_value(self._accent)
        self.text_colour.set_value(d["text_color"])
        self.button_colour.set_value(d["accent_color"])
        self._refresh_preview_soon()

    def result(self) -> list[dict]:
        return clean_title({"gallery": self.entries})["gallery"]


class HelpTab(QWidget):
    def __init__(self, text: str):
        super().__init__()
        self.edit = QPlainTextEdit(text)
        reset = QPushButton("Restore the standard help")
        reset.clicked.connect(lambda: self.edit.setPlainText(DEFAULT_HELP))
        hint = QLabel("Shown when a player presses Help on the title screen. Each line is a new line.")
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self.edit, 1)
        layout.addWidget(reset)

    def result(self) -> str:
        return self.edit.toPlainText()[:4000]


def edit_title_screen(parent, doc) -> bool:
    """Open the title screen editor. Returns True if the changes were applied."""
    project = doc.project
    cfg = clean_title(project.ui.get("title_screen"))

    dialog = QDialog(parent)
    dialog.setWindowTitle("Title screen")
    dialog.resize(1200, 720)
    layout_tab = TitleTab(doc, cfg)
    look_tab = LookTitleTab(doc, cfg["style"], lambda style: layout_tab.set_style(
        {**layout_tab.style, **style}))
    gallery_tab = GalleryTab(doc, cfg["gallery"], cfg["gallery_options"])
    save_tab = SaveTab(doc, cfg["save_options"])
    help_tab = HelpTab(cfg["help_text"])
    tabs = QTabWidget()
    tabs.addTab(layout_tab, "Layout, music and buttons")
    tabs.addTab(look_tab, "Look: fonts, colours and opacity")
    tabs.addTab(gallery_tab, "Gallery")
    tabs.addTab(save_tab, "Save and load")
    tabs.addTab(help_tab, "Help")

    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    outer = QVBoxLayout(dialog)
    outer.addWidget(tabs, 1)
    outer.addWidget(box)

    if dialog.exec() != QDialog.Accepted:
        return False
    new = layout_tab.result()
    new["gallery"] = gallery_tab.result()
    new["gallery_options"] = gallery_tab.options_result()
    new["save_options"] = save_tab.options_result()
    new["help_text"] = help_tab.result()
    new = clean_title(new)
    with doc.edit(key="title-screen"):
        project.ui["title_screen"] = new
    return True


SAVE_LABELS = {
    "save_heading": "Heading when saving", "load_heading": "Heading when loading",
    "columns": "Slots across", "rows": "Slots down", "pages": "Pages", "gap": "Space between slots",
    "show_nav": "Show the bar of links",
    "card_scale": "Slot size", "card_radius": "Corner rounding", "card_color": "Slot colour",
    "card_border_color": "Slot border colour", "border_width": "Slot border width",
    "show_thumbnail": "Show the saved picture", "show_number": "Show the slot number",
    "show_date": "Show the date", "show_text": "Show the story line", "empty_text": "Text on an empty slot",
    "text_size": "Text size", "heading_size": "Heading size", "heading_color": "Heading colour",
    "text_color": "Text colour", "accent_color": "Highlight colour",
    "page_color": "Page button colour", "page_active_color": "Current page colour",
    "page_text_color": "Page text colour", "page_radius": "Page corner rounding",
    "background_color": "Background colour", "background_image": "Background picture",
}
SAVE_SECTIONS = [
    ("Layout", ["save_heading", "load_heading", "columns", "rows", "pages", "gap", "show_nav"]),
    ("Slots", ["card_scale", "card_radius", "card_color", "card_border_color", "border_width",
               "show_thumbnail", "show_number", "show_date", "show_text", "empty_text"]),
    ("Text and colours", ["text_size", "heading_size", "heading_color", "text_color", "accent_color"]),
    ("Pages", ["page_color", "page_active_color", "page_text_color", "page_radius"]),
    ("Background", ["background_color", "background_image"]),
]
SAVE_PIXELS = {"card_radius", "border_width", "gap", "text_size", "heading_size", "page_radius"}


class SaveTab(QWidget):
    """The save and load screens' look, with a live preview of either one."""

    def __init__(self, doc, options: dict) -> None:
        super().__init__()
        self.doc = doc
        o = clean_save_options(options)
        self._accent = clean_style(doc.project.ui.get("config_style"))["accent"]
        self.controls: dict[str, QWidget] = {}

        forms_host = QWidget()
        forms = QVBoxLayout(forms_host)
        for title, keys in SAVE_SECTIONS:
            box = QGroupBox(title)
            form = QFormLayout(box)
            for key in keys:
                form.addRow(SAVE_LABELS[key], self._control(key, o[key]))
            forms.addWidget(box)
        standard = QPushButton("Standard look")
        standard.setToolTip("Puts back the default layout, colours and background.")
        standard.clicked.connect(self._standard_look)
        forms.addWidget(standard, 0, Qt.AlignRight)
        forms.addStretch(1)
        scroll = QScrollArea()
        # a row wider than the panel scrolls sideways instead of being cut off at the edge
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setWidgetResizable(True)
        scroll.setWidget(forms_host)

        self.which = QComboBox()
        self.which.addItems(["Save screen", "Load screen"])
        self.look_preview = GalleryPreview()
        which_row = QHBoxLayout()
        which_row.addWidget(QLabel("Showing"))
        which_row.addWidget(self.which)
        which_row.addStretch(1)
        right = QVBoxLayout()
        right.addLayout(which_row)
        right.addWidget(self.look_preview, 1)
        page = QHBoxLayout(self)
        page.addWidget(scroll, 1)
        page.addLayout(right, 2)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._refresh_preview)
        soon = lambda *_args: self._refresh_preview_soon()  # noqa: E731
        for w in self.controls.values():
            signal = (w.valueChanged if isinstance(w, QSpinBox) else
                      w.toggled if isinstance(w, QCheckBox) else
                      w.textChanged if isinstance(w, QLineEdit) else
                      w.currentIndexChanged if isinstance(w, QComboBox) else w.changed)
            signal.connect(soon)
        self.which.currentIndexChanged.connect(soon)
        self._refresh_preview_soon()

    def _control(self, key: str, value) -> QWidget:
        if key in SAVE_INT_RANGES:
            low, high = SAVE_INT_RANGES[key]
            suffix = "%" if key == "card_scale" else (" px" if key in SAVE_PIXELS else "")
            widget = _int(low, high, value, suffix)
        elif key in SAVE_BOOL_KEYS:
            widget = QCheckBox()
            widget.setChecked(bool(value))
        elif key in SAVE_TEXT_KEYS:
            widget = QLineEdit(value)
        elif key == "background_image":
            combo = _asset_combo(self.doc, "image", "None (plain colour)", value)
            add = QPushButton("Add picture…")
            add.clicked.connect(self._import_background)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(combo, 1)
            row.addWidget(add)
            host = QWidget()
            host.setLayout(row)
            self.controls[key] = combo
            return host
        else:  # a colour; the heading colour shows the story's accent while it is empty
            widget = ColourButton(value or self._accent)
        self.controls[key] = widget
        return widget

    def _value(self, key: str):
        w = self.controls[key]
        if key in SAVE_INT_RANGES:
            return w.value()
        if key in SAVE_BOOL_KEYS:
            return w.isChecked()
        if key in SAVE_TEXT_KEYS:
            return w.text().strip()
        if key == "background_image":
            return w.currentData() or ""
        colour = w.value()
        if key == "heading_color" and colour == self._accent:
            return ""  # follows the story's accent if that changes later
        return colour

    def _set(self, key: str, value) -> None:
        w = self.controls[key]
        if key in SAVE_INT_RANGES:
            w.setValue(value)
        elif key in SAVE_BOOL_KEYS:
            w.setChecked(bool(value))
        elif key in SAVE_TEXT_KEYS:
            w.setText(value)
        elif key == "background_image":
            w.setCurrentIndex(max(0, w.findData(value)))
        else:
            w.set_value(value or self._accent)

    def options_result(self) -> dict:
        raw = {key: self._value(key) for key in DEFAULT_SAVE_OPTIONS}
        return clean_title({"save_options": raw})["save_options"]

    def _import_background(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", PICTURE_FILTER)
        if not path:
            return
        try:
            rel = self.doc.import_asset(Path(path))
        except ProjectError as exc:
            QMessageBox.warning(self, "Cannot add that picture", str(exc))
            return
        combo = self.controls["background_image"]
        if combo.findData(rel) < 0:
            combo.addItem(rel, rel)
        combo.setCurrentIndex(combo.findData(rel))

    def _standard_look(self) -> None:
        for key, value in DEFAULT_SAVE_OPTIONS.items():
            self._set(key, self._accent if key == "heading_color" else value)
        self._refresh_preview_soon()

    def _refresh_preview_soon(self) -> None:
        self._timer.start()

    def _refresh_preview(self) -> None:
        if not self.look_preview.isVisible():
            return  # redrawn when this tab or its preview is shown
        mode = "save" if self.which.currentIndex() == 0 else "load"
        size = QSize(self.doc.project.width, self.doc.project.height)
        self.look_preview.set_picture(render_save_preview(
            self.doc.project, mode, self.options_result(), self._accent, size, parent=self.look_preview))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_preview_soon()
