"""Left-hand panels: scenes, characters, assets and variables.

Panels never change the story themselves; they call Document methods and
redraw when the document says something changed. Lists are updated in place
whenever the set of items is unchanged, so editing a name never destroys the
item the user is typing in.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from PySide6.QtCore import QMimeData, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..layers import PREVIEW, is_layered
from ..model import ProjectError
from .document import AUDIO_EXTS, IMAGE_EXTS, Document
from .icons import icon as ui_icon
from .theme import T
from .widgets import fit_combo

MIME_ASSET = "application/x-vn-asset"  # payload: relative file path
MIME_SPRITE = "application/x-vn-sprite"  # payload: "<character id>/<sprite tag>"
CHARACTER_COLORS = ["#ff8fa3", "#7fb2ff", "#ffd479", "#8fe3a5", "#c59bff", "#ff9f6e", "#7fe0e0"]
VARIABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
THUMB = QSize(96, 60)

_thumb_cache: dict[tuple[str, int], QIcon] = {}


def _placeholder(label: str) -> QIcon:
    pix = QPixmap(THUMB)
    pix.fill(QColor(48, 48, 64))
    p = QPainter(pix)
    p.setPen(QColor(200, 200, 220))
    font = QFont()
    font.setPixelSize(14)
    font.setBold(True)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignCenter, label)
    p.end()
    return QIcon(pix)


def thumbnail(doc: Document, rel: str) -> QIcon:
    if is_layered(rel):  # a layered sprite shows the picture with its default layers on
        rel = (Path(rel).parent / PREVIEW).as_posix()
    path = doc.project.asset_path(rel)
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return _placeholder("missing")
    if key not in _thumb_cache:
        if doc.asset_kind(rel) == "image":
            pix = QPixmap(str(path))
            _thumb_cache[key] = (
                QIcon(pix.scaled(THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                if not pix.isNull()
                else _placeholder("broken")
            )
        else:
            _thumb_cache[key] = _placeholder("AUDIO")
    return _thumb_cache[key]


def swatch(color: str, size: int = 14) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pix)


def local_files(mime: QMimeData) -> list[Path]:
    return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]


def sprite_tag_for(rel: str, char_id: str, char_name: str) -> str:
    """'assets/mira_smile.png' for Mira becomes 'smile'."""
    stem = Path(rel).stem
    for prefix in (char_id, char_name):
        if prefix and stem.lower().startswith(prefix.lower()) and len(stem) > len(prefix):
            rest = stem[len(prefix):].lstrip("_- ")
            if rest:
                return rest
    return stem or "default"


class DragList(QListWidget):
    """A list that can start asset/sprite drags and accept dropped files or assets."""

    files_dropped = Signal(list)  # list[Path]
    asset_dropped = Signal(str)

    def __init__(self, drag_mime: str | None = None, accept_files: bool = False, accept_assets: bool = False):
        super().__init__()
        self._drag_mime = drag_mime
        self._accept_files = accept_files
        self._accept_assets = accept_assets
        self.setDragEnabled(drag_mime is not None)
        self.setAcceptDrops(accept_files or accept_assets)
        self.setDragDropMode(QAbstractItemView.DragDrop if self.acceptDrops() and drag_mime else
                             QAbstractItemView.DragOnly if drag_mime else QAbstractItemView.DropOnly)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setMovement(QListWidget.Static)

    def mimeTypes(self) -> list[str]:
        return [self._drag_mime] if self._drag_mime else []

    def mimeData(self, items) -> QMimeData:
        data = QMimeData()
        if items and self._drag_mime:
            data.setData(self._drag_mime, str(items[0].data(Qt.UserRole)).encode("utf-8"))
        return data

    def _wants(self, md: QMimeData) -> bool:
        return (self._accept_assets and md.hasFormat(MIME_ASSET)) or (self._accept_files and md.hasUrls())

    def dragEnterEvent(self, e) -> None:
        e.acceptProposedAction() if self._wants(e.mimeData()) else e.ignore()

    def dragMoveEvent(self, e) -> None:
        e.acceptProposedAction() if self._wants(e.mimeData()) else e.ignore()

    def dropEvent(self, e) -> None:
        md = e.mimeData()
        if self._accept_assets and md.hasFormat(MIME_ASSET):
            self.asset_dropped.emit(bytes(md.data(MIME_ASSET)).decode("utf-8"))
            e.acceptProposedAction()
        elif self._accept_files and md.hasUrls():
            paths = local_files(md)
            if paths:
                self.files_dropped.emit(paths)
                e.acceptProposedAction()
                return
            e.ignore()
        else:
            e.ignore()


_BUTTON_ICONS = {"Add": "plus", "Delete": "trash", "Up": "up", "Down": "down", "Start here": "flag_start",
                 "Add character": "plus", "Remove": "trash", "Import files…": "import", "Add files…": "import"}


def _buttons(*pairs: tuple[str, object]) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(6)
    for label, slot in pairs:
        button = QPushButton(label)
        glyph = _BUTTON_ICONS.get(label)
        if glyph:
            danger = label in ("Delete", "Remove")
            button.setIcon(ui_icon(glyph, T.bad if danger else T.on_accent if label == "Add" else T.dim, 16))
        if label in ("Delete", "Remove"):
            button.setProperty("danger", True)
        if label == "Add":
            button.setProperty("accent", True)
        button.clicked.connect(lambda _checked=False, s=slot: s())
        row.addWidget(button)
    return row


PANEL_MARGIN = 6  # space between a side panel's edge and its contents
PANEL_SPACING = 8  # space between the parts of a side panel (header, list, buttons, ...)


def panel_layout(panel: QWidget) -> QVBoxLayout:
    """The main column of a side panel: same margins and spacing in every panel."""
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(PANEL_MARGIN, PANEL_MARGIN, PANEL_MARGIN, PANEL_MARGIN)
    layout.setSpacing(PANEL_SPACING)
    return layout


def panel_header(title: str, hint: str = "") -> QWidget:
    """Title plus a one-line hint, used at the top of every side panel."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(4, 2, 4, 4)
    lay.setSpacing(2)
    h = QLabel(title)
    h.setObjectName("h2")
    lay.addWidget(h)
    if hint:
        t = QLabel(hint)
        t.setObjectName("faint")
        t.setWordWrap(True)
        lay.addWidget(t)
    return box


def _fit_names(view: QListWidget) -> None:
    """Long names wrap onto more lines instead of running past the panel edge."""
    view.setWordWrap(True)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)


def _warn(parent: QWidget, title: str, text: str) -> None:
    QMessageBox.warning(parent, title, text)


# ---------------------------------------------------------------------------
class ScenesPanel(QWidget):
    scene_selected = Signal(str)

    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        layout = panel_layout(self)
        layout.addWidget(panel_header("Scenes", "The chapters of your story. Double-click a name to rename it."))
        self.list = QListWidget()
        _fit_names(self.list)
        self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.list.itemSelectionChanged.connect(self._on_select)
        self.list.itemDoubleClicked.connect(lambda item: self.request_rename(item))
        layout.addWidget(self.list, 1)
        layout.addLayout(_buttons(("Add", self.request_add), ("Delete", self.request_delete)))
        layout.addLayout(_buttons(("Up", lambda: self._move(-1)), ("Down", lambda: self._move(1)),
                                  ("Start here", self._set_start)))
        self._ids: list[str] = []
        self._selected = ""
        doc.structure_changed.connect(self.refresh)
        self.refresh()

    def current_scene(self) -> str:
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else ""

    def select(self, sid: str) -> None:
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == sid:
                self.list.setCurrentRow(i)
                return

    def refresh(self) -> None:
        scenes = self.doc.project.scenes
        start = self.doc.project.start
        keep = self.current_scene()
        self.list.blockSignals(True)
        if list(scenes) != self._ids:
            self.list.clear()
            for sid in scenes:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, sid)
                item.setFlags(item.flags() | Qt.ItemIsEditable)
                self.list.addItem(item)
            self._ids = list(scenes)
        for i, sid in enumerate(self._ids):
            item = self.list.item(i)
            item.setText(scenes[sid].name)
            item.setIcon(swatch("#5fd38d") if sid == start else swatch("#00000000"))
            item.setToolTip("This is where the story begins" if sid == start else "")
        target = keep if keep in scenes else (start if start in scenes else next(iter(scenes), ""))
        for i, sid in enumerate(self._ids):
            if sid == target:
                self.list.setCurrentRow(i)
        self.list.blockSignals(False)
        if target != self._selected:
            self._selected = target
            self.scene_selected.emit(target)

    def _on_select(self) -> None:
        sid = self.current_scene()
        if sid and sid != self._selected:
            self._selected = sid
            self.scene_selected.emit(sid)

    def request_rename(self, item: QListWidgetItem | None = None) -> None:
        """Double-click (or select and ask) to rename a scene in a dialog where Enter confirms."""
        item = item or self.list.currentItem()
        if item is None:
            return
        sid = item.data(Qt.UserRole)
        current = self.doc.project.scenes[sid].name
        name, ok = QInputDialog.getText(self, "Rename scene", "Scene name:", text=current)
        name = name.strip()
        if ok and name and name != current:
            self.doc.rename_scene(sid, name)

    def request_add(self) -> None:
        name, ok = QInputDialog.getText(self, "New scene", "Scene name:", text=f"Scene {len(self._ids) + 1}")
        if ok and name.strip():
            sid = self.doc.add_scene(name.strip())
            self.select(sid)

    def request_delete(self) -> None:
        sid = self.current_scene()
        if not sid:
            return
        if len(self._ids) <= 1:
            _warn(self, "Can't delete", "A story needs at least one scene.")
            return
        refs = self.doc.scene_references(sid)
        name = self.doc.project.scenes[sid].name
        text = f"Delete the scene '{name}' and everything in it?"
        if refs:
            text += f"\n\n{refs} choice(s) or jump(s) lead here and will need a new destination."
        if QMessageBox.question(self, "Delete scene", text) == QMessageBox.Yes:
            self.doc.delete_scene(sid)

    def _move(self, delta: int) -> None:
        sid = self.current_scene()
        if sid:
            self.doc.move_scene(sid, delta)

    def _set_start(self) -> None:
        sid = self.current_scene()
        if sid:
            self.doc.set_start(sid)


# ---------------------------------------------------------------------------
class CharactersPanel(QWidget):
    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        outer = panel_layout(self)
        outer.addWidget(panel_header("Characters", "Add people, then drop their pictures on them as sprites."))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # the sections fit the panel's width
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(PANEL_SPACING)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # -- section 1: the people
        people = QGroupBox("People")
        box = QVBoxLayout(people)
        self.chars = QListWidget()
        _fit_names(self.chars)
        self.chars.setMaximumHeight(130)
        self.chars.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.chars.itemSelectionChanged.connect(self._refresh_sprites)
        self.chars.itemDoubleClicked.connect(lambda item: self.request_rename(item))
        box.addWidget(self.chars)
        box.addLayout(_buttons(("Add", self.request_add), ("Delete", self.request_delete),
                               ("Colour…", self.request_color)))
        layout.addWidget(people)

        # -- section 2: the pictures of the chosen person
        pictures = QGroupBox("Pictures")
        box = QVBoxLayout(pictures)
        self.sprite_label = QLabel("Drop images here, or add a .psd with Add sprite…")
        self.sprite_label.setWordWrap(True)
        box.addWidget(self.sprite_label)
        self.sprites = DragList(MIME_SPRITE, accept_files=True, accept_assets=True)
        self.sprites.setViewMode(QListWidget.IconMode)
        self.sprites.setIconSize(QSize(80, 100))
        self.sprites.setGridSize(QSize(104, 140))
        self.sprites.setResizeMode(QListWidget.Adjust)
        self.sprites.setWordWrap(True)
        self.sprites.setMinimumHeight(190)
        self.sprites.files_dropped.connect(self.add_sprites_from_files)
        self.sprites.asset_dropped.connect(lambda rel: self.add_sprite_from_asset(rel))
        # sprites are renamed in a dialog: an in-place editor is too wide for the picture tiles
        self.sprites.itemDoubleClicked.connect(lambda _item: self.request_rename_sprite())
        box.addWidget(self.sprites)
        box.addLayout(_buttons(("Add sprite…", self.request_add_sprite), ("Remove sprite", self.request_remove_sprite)))
        layout.addWidget(pictures)

        # -- section 3: saved looks of a .psd picture
        looks = QGroupBox("PSD presets")
        box = QVBoxLayout(looks)
        self.preset_label = QLabel("Saved looks of a .psd picture (sad, happy, …). Pick one in the Show character step.")
        self.preset_label.setWordWrap(True)
        box.addWidget(self.preset_label)
        self.presets = QListWidget()
        self.presets.setMaximumHeight(96)
        self.presets.setSelectionMode(QAbstractItemView.SingleSelection)
        box.addWidget(self.presets)
        box.addLayout(_buttons(("Add PSD preset…", self.request_add_preset),
                               ("Delete preset", self.request_delete_preset)))
        layout.addWidget(looks)
        layout.addStretch(1)
        self._ids: list[str] = []
        doc.structure_changed.connect(self.refresh)
        doc.assets_changed.connect(self._refresh_sprites)
        doc.content_changed.connect(lambda *_a: self._refresh_presets())
        self.refresh()

    def current_character(self) -> str:
        item = self.chars.currentItem()
        return item.data(Qt.UserRole) if item else ""

    def select(self, cid: str) -> None:
        for i in range(self.chars.count()):
            if self.chars.item(i).data(Qt.UserRole) == cid:
                self.chars.setCurrentRow(i)

    def refresh(self) -> None:
        characters = self.doc.project.characters
        keep = self.current_character()
        self.chars.blockSignals(True)
        if list(characters) != self._ids:
            self.chars.clear()
            for cid in characters:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, cid)
                item.setFlags(item.flags() | Qt.ItemIsEditable)
                self.chars.addItem(item)
            self._ids = list(characters)
        for i, cid in enumerate(self._ids):
            item = self.chars.item(i)
            item.setText(characters[cid].name)
            item.setIcon(swatch(characters[cid].color))
        target = keep if keep in characters else next(iter(characters), "")
        for i, cid in enumerate(self._ids):
            if cid == target:
                self.chars.setCurrentRow(i)
        self.chars.blockSignals(False)
        self._refresh_sprites()

    def _refresh_presets(self) -> None:
        cid = self.current_character()
        char = self.doc.project.characters.get(cid)
        self.presets.clear()
        for name, preset in (char.presets.items() if char else []):
            item = QListWidgetItem(f"{name}   ({preset.get('sprite', '')})")
            item.setData(Qt.UserRole, name)
            self.presets.addItem(item)

    def request_add_preset(self) -> None:
        from .psd_presets import PresetDialog

        cid = self.current_character()
        if not cid:
            _warn(self, "No character", "Add or select a character first.")
            return
        dialog = PresetDialog(self.doc, cid, self)
        if not dialog.exec():
            return
        name, sprite, layers, framing = dialog.values()
        try:
            self.doc.add_preset(cid, name, sprite, layers, framing)
        except ProjectError as exc:
            _warn(self, "Can't add preset", str(exc))

    def request_delete_preset(self) -> None:
        item = self.presets.currentItem()
        cid = self.current_character()
        if item is None or not cid:
            return
        self.doc.remove_preset(cid, item.data(Qt.UserRole))

    def _refresh_sprites(self) -> None:
        self._refresh_presets()
        cid = self.current_character()
        char = self.doc.project.characters.get(cid)
        self.sprites.blockSignals(True)
        self.sprites.clear()
        if char:
            self.sprite_label.setText(f"{char.name}'s sprites (drop images here)")
            for tag, rel in char.sprites.items():
                item = QListWidgetItem(thumbnail(self.doc, rel), tag)
                item.setData(Qt.UserRole, f"{cid}/{tag}")
                item.setData(Qt.UserRole + 1, tag)
                item.setToolTip(rel)
                self.sprites.addItem(item)
        else:
            self.sprite_label.setText("Add a character to start adding sprites")
        self.sprites.blockSignals(False)

    # -- characters
    def request_rename(self, item: QListWidgetItem | None = None) -> None:
        """Double-click (or select and ask) to rename a character in a dialog where Enter confirms."""
        item = item or self.chars.currentItem()
        if item is None:
            return
        cid = item.data(Qt.UserRole)
        current = self.doc.project.characters[cid].name
        name, ok = QInputDialog.getText(self, "Rename character", "Character name:", text=current)
        name = name.strip()
        if ok and name and name != current:
            self.doc.rename_character(cid, name)

    def request_add(self) -> None:
        n = len(self.doc.project.characters)
        name, ok = QInputDialog.getText(self, "New character", "Character name:")
        if ok and name.strip():
            cid = self.doc.add_character(name.strip(), CHARACTER_COLORS[n % len(CHARACTER_COLORS)])
            self.select(cid)

    def request_delete(self) -> None:
        cid = self.current_character()
        if not cid:
            return
        name = self.doc.project.characters[cid].name
        text = f"Delete {name}? Their lines become narration and their appearances are removed."
        if QMessageBox.question(self, "Delete character", text) == QMessageBox.Yes:
            self.doc.delete_character(cid)

    def request_color(self) -> None:
        cid = self.current_character()
        if not cid:
            return
        current = QColor(self.doc.project.characters[cid].color)
        color = QColorDialog.getColor(current, self, "Name colour")
        if color.isValid():
            self.doc.set_character_color(cid, color.name())

    # -- sprites
    def add_sprite_from_asset(self, rel: str, name: str | None = None) -> str | None:
        cid = self.current_character()
        if not cid:
            _warn(self, "No character", "Add or select a character first, then drop the image on them.")
            return None
        if not is_layered(rel) and self.doc.asset_kind(rel) != "image":
            _warn(self, "Not an image", "Sprites have to be pictures or .psd files.")
            return None
        char = self.doc.project.characters[cid]
        return self.doc.add_sprite(cid, sprite_tag_for(name or rel, cid, char.name), rel)

    def add_sprites_from_files(self, paths: list[Path]) -> list[str]:
        added: list[str] = []
        errors: list[str] = []
        notes: list[str] = []
        for path in paths:
            try:
                if path.suffix.lower() == ".psd":
                    rel, skipped = self.doc.import_psd(path)
                    tag = self.add_sprite_from_asset(rel, path.name)
                    if skipped:
                        notes.append(f"{path.name}: these adjustment layers can't be drawn yet and were left out: "
                                     + ", ".join(skipped))
                elif path.suffix.lower() in IMAGE_EXTS:
                    tag = self.add_sprite_from_asset(self.doc.import_asset(path))
                else:
                    raise ProjectError(f"{path.name} is not an image or a .psd file")
                if tag:
                    added.append(tag)
            except ProjectError as exc:
                errors.append(str(exc))
        if errors:
            _warn(self, "Some files were skipped", "\n".join(errors))
        if notes:
            _warn(self, "Some layers were left out", "\n".join(notes))
        return added

    def request_add_sprite(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(IMAGE_EXTS | {".psd"}))
        files, _ = QFileDialog.getOpenFileNames(self, "Add sprites", "", f"Images and .psd ({exts})")
        if files:
            self.add_sprites_from_files([Path(f) for f in files])

    def request_remove_sprite(self) -> None:
        cid, item = self.current_character(), self.sprites.currentItem()
        if cid and item:
            self.doc.remove_sprite(cid, item.data(Qt.UserRole + 1))

    def request_rename_sprite(self) -> None:
        cid = self.current_character()
        item = self.sprites.currentItem()
        if not cid or not item:
            return
        old = item.data(Qt.UserRole + 1)
        new, ok = QInputDialog.getText(self, "Rename sprite", "New name for this sprite:", text=old)
        if not ok or not new.strip() or new.strip() == old:
            return
        try:
            self.doc.rename_sprite(cid, old, new.strip())
        except ProjectError as exc:
            _warn(self, "Can't rename", str(exc))


# ---------------------------------------------------------------------------
class AssetsPanel(QWidget):
    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        layout = panel_layout(self)
        layout.addWidget(panel_header("Files", "Drop pictures and sounds here from Explorer, then drag them onto the stage. Double-click a name to rename it."))
        top = QHBoxLayout()
        top.addWidget(QLabel("Show"))
        self.filter = QComboBox()
        self.filter.addItems(["All", "Images", "Audio"])
        self.filter.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.filter, 1)
        layout.addLayout(top)
        self.list = DragList(MIME_ASSET, accept_files=True)
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(THUMB)
        self.list.setGridSize(QSize(116, 96))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.files_dropped.connect(self._on_files_dropped)
        self.list.itemDoubleClicked.connect(lambda _item: self.request_rename())
        layout.addWidget(self.list, 1)
        layout.addLayout(_buttons(("Import files…", self.request_import), ("Remove", self.request_remove)))
        doc.assets_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        mode = self.filter.currentText()
        rels: list[str] = []
        if mode in ("All", "Images"):
            rels += self.doc.list_assets("image")
        if mode in ("All", "Audio"):
            rels += self.doc.list_assets("audio")
        self.list.clear()
        for rel in rels:
            item = QListWidgetItem(thumbnail(self.doc, rel), self._short(Path(rel).name))
            item.setData(Qt.UserRole, rel)
            item.setToolTip(f"{rel}\nDouble-click to rename")
            self.list.addItem(item)

    def _short(self, name: str) -> str:
        """A file name that fits under its picture; the full name is in the tooltip."""
        return QFontMetrics(self.list.font()).elidedText(name, Qt.ElideMiddle, 104)

    def request_rename(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        rel = item.data(Qt.UserRole)
        path = Path(rel)
        new, ok = QInputDialog.getText(self, "Rename file", "New name (the extension stays the same):",
                                       text=path.stem)
        if not ok or new.strip() == path.stem:
            return
        try:
            self.doc.rename_asset(rel, new)
        except ProjectError as exc:
            _warn(self, "Can't rename that file", str(exc))

    def import_files(self, paths: list[Path]) -> tuple[list[str], list[str]]:
        added, errors = [], []
        for path in paths:
            try:
                added.append(self.doc.import_asset(path))
            except (ProjectError, OSError) as exc:
                errors.append(str(exc))
        return added, errors

    def _on_files_dropped(self, paths: list[Path]) -> None:
        _added, errors = self.import_files(paths)
        if errors:
            _warn(self, "Some files were skipped", "\n".join(errors))

    def request_import(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(IMAGE_EXTS | AUDIO_EXTS))
        files, _ = QFileDialog.getOpenFileNames(self, "Import pictures and sounds", "", f"Media ({exts})")
        if files:
            self._on_files_dropped([Path(f) for f in files])

    def request_remove(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        rel = item.data(Qt.UserRole)
        used = self.doc.asset_usage(rel)
        if used:
            _warn(self, "In use", f"{Path(rel).name} is used by {used[0]}"
                  + (f" and {len(used) - 1} more place(s)." if len(used) > 1 else "."))
            return
        if QMessageBox.question(self, "Remove file", f"Delete {Path(rel).name} from the project folder?") == QMessageBox.Yes:
            self.doc.delete_asset(rel)


# ---------------------------------------------------------------------------
VALUE_TYPES = (("number", "Number"), ("bool", "Yes/no"), ("text", "Text"))
DEFAULT_VALUE = {"number": 0, "bool": False, "text": ""}
YES_WORDS = {"yes", "true", "on", "1"}
NO_WORDS = {"no", "false", "off", "0"}
STATUS_COLOURS = {"Unused": "faint", "Only read": "warn", "In use": "ok"}  # theme token names


def value_type(value) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    return "text"


def convert_value(value, kind: str):
    """``value`` as the given type, or None if it cannot be read as that type."""
    if kind == "number":
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
        text = str(value).strip()
        try:
            return int(text)
        except ValueError:
            try:
                return float(text)
            except ValueError:
                return None
    if kind == "bool":
        if isinstance(value, bool):
            return value
        low = str(value).strip().lower()
        return True if low in YES_WORDS else False if low in NO_WORDS else None
    return str(value)


def _shown(value) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


class NewVariableDialog(QDialog):
    """Name, type and starting value for a new variable, checked before it is accepted."""

    def __init__(self, parent, taken: set[str], suggested: str):
        super().__init__(parent)
        self.setWindowTitle("New variable")
        self.taken = taken
        self.name = QLineEdit(suggested)
        self.kind = QComboBox()
        for kind, label in VALUE_TYPES:
            self.kind.addItem(label, kind)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.start = QLineEdit("0")
        self.hint = QLabel(
            "Use letters, numbers and underscores, starting with a letter (for example trust_mira). "
            "A number can go up and down; yes / no is on or off; text is words."
        )
        self.hint.setWordWrap(True)
        self.problem = QLabel("")
        self.problem.setStyleSheet("color: #e5484d;")
        form = QFormLayout()
        form.addRow("Name", self.name)
        form.addRow("Type", self.kind)
        form.addRow("Starts at", self.start)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self._accept)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.hint)
        layout.addWidget(self.problem)
        layout.addWidget(box)

    def _kind_changed(self, _index: int) -> None:
        self.start.setText(_shown(DEFAULT_VALUE[self.kind.currentData()]))

    def _accept(self) -> None:
        name = self.name.text().strip()
        if not VARIABLE_NAME.match(name):
            self.problem.setText("That name is not allowed. Use letters, numbers and underscores.")
            return
        if name in self.taken:
            self.problem.setText(f"There is already a variable called {name}.")
            return
        if convert_value(self.start.text(), self.kind.currentData()) is None:
            self.problem.setText("The starting value does not match the type. Numbers need digits, yes / no needs yes or no.")
            return
        self.accept()

    def result_pair(self) -> tuple[str, object]:
        return self.name.text().strip(), convert_value(self.start.text(), self.kind.currentData())


class VariablesPanel(QWidget):
    """Every variable the story remembers: its name, type and starting value.

    Select a row to see its status and where it is used underneath, and use
    "Go to first use" to jump to the first step that uses it.
    """

    usage_selected = Signal(str, int)  # scene id, step index

    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        self._rows: list[str] = []  # variable name for each table row, in order
        layout = panel_layout(self)
        layout.addWidget(panel_header(
            "Variables",
            "Things the story remembers, such as trust or money. Use them in If steps, choices and as {name} in dialogue.",
        ))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search variables…")
        self.search.textChanged.connect(lambda _t: self.refresh())
        layout.addWidget(self.search)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Name", "Type", "Starts at"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(42)  # room for a dropdown with the theme's padding
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setMinimumSectionSize(60)
        self.table.setColumnWidth(1, 112)
        self.table.setColumnWidth(2, 92)
        self.setMinimumWidth(300)  # Name, Type and Starts at all fit at this width
        self.table.setMinimumHeight(140)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemDoubleClicked.connect(self._double_clicked)
        self.table.itemChanged.connect(self._on_changed)
        self.table.currentCellChanged.connect(lambda *_a: self._show_details())
        layout.addWidget(self.table, 1)

        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.RichText)
        layout.addWidget(self.details)

        self.goto = QPushButton("Go to first use")
        self.goto.clicked.connect(self._go_to_first_use)
        layout.addWidget(self.goto)
        layout.addLayout(_buttons(("Add…", self.request_add), ("Delete", self.request_delete)))

        doc.structure_changed.connect(self.refresh)
        doc.content_changed.connect(lambda *_a: self.refresh())
        self.refresh()

    # ------------------------------------------------------------ display
    def _status(self, uses: list) -> str:
        if not uses:
            return "Unused"
        if not any(kind == "writes" for _s, _i, kind, _d in uses):
            return "Only read"
        return "In use"

    def refresh(self) -> None:
        variables = self.doc.project.variables
        query = self.search.text().strip().lower()
        names = [n for n in variables if not query or query in n.lower()]
        self.table.blockSignals(True)
        self.table.setRowCount(len(names))
        self._rows = names
        for row, name in enumerate(names):
            value = variables[name]

            name_item = QTableWidgetItem(name)
            name_item.setToolTip(f"{name}: double-click the name to rename it")
            self.table.setItem(row, 0, name_item)

            combo = fit_combo(QComboBox())
            combo.setMinimumWidth(96)
            combo.setMinimumHeight(32)
            for kind, label in VALUE_TYPES:
                combo.addItem(label, kind)
            combo.setCurrentIndex([k for k, _ in VALUE_TYPES].index(value_type(value)))
            combo.setToolTip("What kind of value this variable holds")
            combo.currentIndexChanged.connect(lambda _i, n=name, c=combo: self._type_picked(n, c.currentData()))
            self.table.setCellWidget(row, 1, combo)

            start = QTableWidgetItem(_shown(value))
            start.setToolTip("Double-click to change the starting value")
            self.table.setItem(row, 2, start)
        self.table.blockSignals(False)
        self._show_details()

    def _show_details(self) -> None:
        row = self.table.currentRow()
        self.goto.setEnabled(False)
        if row < 0 or row >= len(self._rows):
            self.details.setText("Select a variable to see its status and where it is used.")
            return
        name = self._rows[row]
        value = self.doc.project.variables.get(name)
        uses = self.doc.variable_usage(name)
        status = self._status(uses)
        changes = sum(1 for _s, _i, k, _d in uses if k == "writes")
        checks = sum(1 for _s, _i, k, _d in uses if k == "reads")
        shows = sum(1 for _s, _i, k, _d in uses if k == "shows")
        advice = {
            "Unused": "Nothing uses it yet. Add a Change variable step, an If step or {" + name + "} in dialogue.",
            "Only read": "Nothing changes it, so it always starts at its starting value. Add a Change variable step.",
            "In use": "" if checks or shows else "Steps change it, but nothing checks or shows it yet.",
        }[status]
        type_label = dict(VALUE_TYPES)[value_type(value)].lower()
        lines = [
            f"<b>{html.escape(name)}</b> is a {html.escape(type_label)} that starts at {html.escape(_shown(value))}.",
            f"Status: <span style='color:{getattr(T, STATUS_COLOURS[status])}'><b>{status}</b></span>. "
            f"Changed in {changes}, checked in {checks}, shown in {shows}.",
        ]
        if advice:
            lines.append(html.escape(advice))
        self.details.setText("<br>".join(lines))
        self.goto.setEnabled(bool(uses))

    # ------------------------------------------------------------ editing
    def _double_clicked(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            self.request_rename(item.row())
        elif item.column() == 2:
            self.table.editItem(item)

    def request_rename(self, row: int) -> None:
        """Rename a variable in a dialog where Enter confirms, and update every step that uses it."""
        if row >= len(self._rows):
            return
        old = self._rows[row]
        text, ok = QInputDialog.getText(self, "Rename variable", "New name:", text=old)
        if ok:
            self._rename_to(old, text)

    def _rename_to(self, old: str, typed: str) -> None:
        variables = self.doc.project.variables
        new_name = typed.strip()
        if new_name == old:
            return
        if not VARIABLE_NAME.match(new_name):
            _warn(self, "Invalid name", "Use letters, numbers and underscores, starting with a letter (for example: trust_mira).")
        elif new_name in variables:
            _warn(self, "Name taken", f"There is already a variable called {new_name}.")
        else:
            self.doc.rename_variable(old, new_name)
            return
        self.refresh()

    def _on_changed(self, item: QTableWidgetItem) -> None:
        row = item.row()
        if row >= len(self._rows) or item.column() != 2:
            return
        old = self._rows[row]
        variables = self.doc.project.variables
        if item.column() == 2:  # starting value typed in
            kind = value_type(variables.get(old))
            new = convert_value(item.text(), kind)
            if new is None:
                _warn(self, "Not a valid value", f"{old} is {kind_label(kind).lower()}. "
                      "Numbers need digits, yes / no needs yes or no.")
            elif new != variables.get(old):
                self.doc.set_variable(old, new)
                return
            self.refresh()
            return

    def _type_picked(self, name: str, kind: str) -> None:
        # later, not inside this signal: the table is rebuilt when the change lands
        QTimer.singleShot(0, lambda: self._apply_type(name, kind))

    def _apply_type(self, name: str, kind: str) -> None:
        variables = self.doc.project.variables
        if name not in variables or value_type(variables[name]) == kind:
            return
        new = convert_value(variables[name], kind)
        self.doc.set_variable(name, DEFAULT_VALUE[kind] if new is None else new)

    def _go_to_first_use(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rows):
            return
        uses = self.doc.variable_usage(self._rows[row])
        if uses:
            scene, index, _kind, _text = uses[0]
            self.usage_selected.emit(scene, index)

    def request_add(self) -> None:
        taken = set(self.doc.project.variables)
        n = 1
        while f"var_{n}" in taken:
            n += 1
        dialog = NewVariableDialog(self, taken, f"var_{n}")
        if dialog.exec() != QDialog.Accepted:
            return
        name, value = dialog.result_pair()
        self.doc.set_variable(name, value)
        if name in self._rows:
            self.table.setCurrentCell(self._rows.index(name), 0)

    def request_delete(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rows):
            return
        name = self._rows[row]
        uses = self.doc.variable_usage(name)
        if uses:
            places = "\n".join(f"• {d}" for _s, _i, _k, d in uses[:8])
            more = f"\n…and {len(uses) - 8} more" if len(uses) > 8 else ""
            _warn(self, f"{name} is still used",
                  f"{name} is used in {len(uses)} place(s), so it cannot be deleted yet:\n\n{places}{more}\n\n"
                  "Remove those steps first, or rename the variable.")
            return
        self.doc.delete_variable(name)


def kind_label(kind: str) -> str:
    return dict(VALUE_TYPES).get(kind, kind)
