"""The step list: every block of the current scene as a readable one-liner."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QStyle,
    QStyledItemDelegate,
)

from ..effects import EFFECTS
from ..model import Block, Problem, Project
from .document import Document
from .icons import BLOCK_ICON, badge, icon, pixmap
from .theme import CATEGORY, T

TYPE_LABELS = {
    "say": "Dialogue",
    "effect": "Effect",
    "choice": "Choice",
    "bg": "Background",
    "show": "Show character",
    "hide": "Hide character",
    "set": "Change variable",
    "if": "If…",
    "jump": "Jump to scene",
    "music": "Music",
    "sfx": "Sound effect",
    "voice": "Voice",
    "end": "The End",
}
CATEGORY_COLORS = CATEGORY
# One line under a step's title in the editor: what the step does, in plain words.
STEP_HINTS = {
    "say": "Shows a line of dialogue or narration on the text box.",
    "effect": "Shakes, pops, bounces or jumps a character on the stage.",
    "choice": "Asks the reader a question and sends them to a step for each answer.",
    "bg": "Changes the background picture behind the characters.",
    "show": "Brings a character onto the stage, or changes their look and place.",
    "hide": "Takes a character off the stage.",
    "set": "Changes a variable, such as trust or money.",
    "if": "Checks a variable and goes to another scene when the check passes.",
    "jump": "Continues the story from another scene.",
    "music": "Starts background music, or stops it.",
    "sfx": "Plays a short sound once.",
    "voice": "Plays a voice clip for the line that follows.",
    "end": "Ends the story here.",
}
ADD_MENU_GROUPS = [
    ["say", "choice"],
    ["show", "hide", "bg", "effect"],
    ["music", "sfx", "voice"],
    ["set", "if", "jump", "end"],
]
SET_VERBS = {"=": "set to", "+": "increase by", "-": "decrease by"}
CMP_LABELS = {"==": "is", "!=": "is not", "<": "is less than", "<=": "is at most", ">": "is more than", ">=": "is at least"}


def _clip(text: str, limit: int = 90) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def position_label(pos) -> str:
    if isinstance(pos, (int, float)):
        return f"{round(pos * 100)}% across"
    return str(pos).replace("_", " ")


def describe(project: Project, block: Block) -> str:
    """One readable line for a step (what the writer sees in the list)."""

    def scene(sid: str) -> str:
        s = project.scenes.get(sid)
        return f"“{s.name}”" if s else "(missing scene)"

    def char(cid: str) -> str:
        c = project.characters.get(cid)
        return c.name if c else "(missing character)"

    t = block.type
    if t == "say":
        speaker = block.get("speaker", "")
        who = char(speaker) if speaker else "Narration"
        return f"{who}: {_clip(block.get('text', '')) or '(empty)'}"
    if t == "choice":
        options = " | ".join(_clip(o.get("text", ""), 28) for o in block.get("options", []))
        prompt = block.get("prompt", "")
        return f"Choice{f' “{_clip(prompt, 30)}”' if prompt else ''}: {options}"
    if t == "bg":
        image = block.get("image", "")
        return f"Background: {Path(image).name if image else '(none chosen)'}"
    if t == "show":
        return f"Show {char(block.get('char', ''))} ({block.get('sprite', '')}), {position_label(block.get('pos', 'center'))}"
    if t == "hide":
        return f"Hide {char(block.get('char', ''))}"
    if t == "effect":
        return f"{EFFECTS.get(block.get('kind', ''), '?')} {char(block.get('char', ''))}"
    if t == "set":
        return f"{block.get('var', '') or '(no variable)'} {SET_VERBS.get(block.get('op', '='), '?')} {block.get('value', '')}"
    if t == "if":
        cmp_ = CMP_LABELS.get(block.get("cmp", "=="), "?")
        return f"If {block.get('var', '') or '(no variable)'} {cmp_} {block.get('value', '')}, go to {scene(block.get('goto', ''))}"
    if t == "jump":
        return f"Jump to {scene(block.get('goto', ''))}"
    if t == "music":
        file = block.get("file", "")
        return f"Music: {Path(file).name}" if file else "Stop the music"
    if t == "sfx":
        file = block.get("file", "")
        return f"Sound: {Path(file).name}" if file else "Sound effect (none chosen)"
    if t == "voice":
        file = block.get("file", "")
        return f"Voice: {Path(file).name}" if file else "Voice clip (none chosen)"
    return "The End"


def describe_parts(project: Project, block: Block) -> tuple[str, str]:
    """(label, detail) for the step cards: a short title and what it does."""
    label = TYPE_LABELS.get(block.type, block.type)
    t = block.type
    if t == "say":
        speaker = block.get("speaker", "")
        c = project.characters.get(speaker) if speaker else None
        who = c.name if c else ("Narration" if not speaker else "(missing character)")
        return who, _clip(block.get("text", ""), 140) or "(empty)"
    if t == "choice":
        options = "  ·  ".join(_clip(o.get("text", ""), 26) for o in block.get("options", []))
        prompt = block.get("prompt", "")
        return "Choice", (f"“{_clip(prompt, 40)}”  " if prompt else "") + options
    if t == "end":
        return label, "The story finishes here"
    if t == "show":
        c = project.characters.get(block.get("char", ""))
        return label, f"{c.name if c else '(missing character)'} ({block.get('sprite', '')}) · {position_label(block.get('pos', 'center'))}"
    if t == "hide":
        c = project.characters.get(block.get("char", ""))
        return label, c.name if c else "(missing character)"
    if t == "effect":
        c = project.characters.get(block.get("char", ""))
        return label, f"{EFFECTS.get(block.get('kind', ''), '?')} · {c.name if c else '(missing character)'}"
    text = describe(project, block)
    if t in ("bg", "music", "sfx", "voice") and ": " in text:
        return label, text.split(": ", 1)[1]
    if t == "jump":
        return label, text.replace("Jump to ", "", 1)
    return label, text


def build_add_menu(parent, on_pick) -> QMenu:
    """Menu of every step type, grouped; ``on_pick(type)`` is called with the choice."""
    menu = QMenu(parent)
    for n, group in enumerate(ADD_MENU_GROUPS):
        if n:
            menu.addSeparator()
        for type_ in group:
            action = menu.addAction(TYPE_LABELS[type_])
            action.setIcon(icon(BLOCK_ICON[type_], CATEGORY_COLORS[type_]))
            action.triggered.connect(lambda _checked=False, t=type_: on_pick(t))
    return menu


ROLE_TYPE = Qt.UserRole + 1
ROLE_LABEL = Qt.UserRole + 2
ROLE_BODY = Qt.UserRole + 3
ROLE_LEVEL = Qt.UserRole + 4  # "", "warn" or "error"
CARD_H = 64


class StepDelegate(QStyledItemDelegate):
    """Paints each step as a card: coloured badge, title, detail, step number."""

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), CARD_H)

    def paint(self, p: QPainter, option, index) -> None:
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(2, 3, -2, -3)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        level = index.data(ROLE_LEVEL) or ""
        kind = index.data(ROLE_TYPE) or "say"
        color = QColor(CATEGORY.get(kind, T.dim))
        p.setPen(QPen(QColor(T.accent if selected else T.bad if level == "error" else T.border), 1.2 if selected else 1))
        p.setBrush(QColor(T.accent_dim if selected else T.surface_hi if hover else T.surface))
        p.drawRoundedRect(r, 10, 10)
        p.drawPixmap(int(r.left() + 12), int(r.top() + (r.height() - 36) / 2), badge(kind, 36))
        left = r.left() + 60
        right = r.right() - 14
        # step number and problem marker on the right
        num_font = QFont(option.font)
        num_font.setPixelSize(11)
        num_font.setBold(True)
        p.setFont(num_font)
        p.setPen(QColor(T.faint))
        num = str(index.row() + 1)
        nw = QFontMetrics(num_font).horizontalAdvance(num)
        p.drawText(QRectF(right - nw, r.top() + 9, nw, 16), Qt.AlignRight | Qt.AlignVCenter, num)
        if level:
            p.drawPixmap(int(right - nw - 22), int(r.top() + 9), pixmap("alert", T.bad if level == "error" else T.warn, 16))
        title_font = QFont(option.font)
        title_font.setPixelSize(13)
        title_font.setBold(True)
        p.setFont(title_font)
        p.setPen(color)
        label = index.data(ROLE_LABEL) or ""
        p.drawText(QRectF(left, r.top() + 8, right - left - 40, 18), Qt.AlignLeft | Qt.AlignVCenter, label)
        body_font = QFont(option.font)
        body_font.setPixelSize(13)
        p.setFont(body_font)
        p.setPen(QColor(T.text if selected else T.dim))
        body = QFontMetrics(body_font).elidedText(index.data(ROLE_BODY) or "", Qt.ElideRight, int(right - left))
        p.drawText(QRectF(left, r.top() + 29, right - left, 20), Qt.AlignLeft | Qt.AlignVCenter, body)
        p.restore()


class BlockList(QListWidget):
    index_changed = Signal(int)  # the person picked a different step (-1 for none)
    moved = Signal(int, int)  # step dragged from one position to another
    delete_requested = Signal(int)
    duplicate_requested = Signal(int)

    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        self.scene_id = ""
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(True)
        self.setItemDelegate(StepDelegate(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self.currentRowChanged.connect(self.index_changed.emit)

    # ---------------------------------------------------------------- content
    def set_scene(self, scene_id: str) -> None:
        self.scene_id = scene_id
        self.refresh(select=0)

    def current_index(self) -> int:
        return self.currentRow()

    def select(self, index: int) -> None:
        self.setCurrentRow(max(-1, min(index, self.count() - 1)))

    def refresh(self, select: int | None = None) -> None:
        """Sync rows with the scene. Rows are updated in place when the count is
        unchanged, so a selection or an open editor is never disturbed."""
        scene = self.doc.project.scenes.get(self.scene_id)
        blocks = scene.blocks if scene else []
        problems: dict[int, list[Problem]] = {}
        for problem in self.doc.problems():
            if problem.scene == self.scene_id and problem.index >= 0:
                problems.setdefault(problem.index, []).append(problem)
        keep = self.currentRow()
        self.blockSignals(True)
        if self.count() != len(blocks):
            self.clear()
            for _ in blocks:
                self.addItem(QListWidgetItem())
        for i, block in enumerate(blocks):
            item = self.item(i)
            item.setText(f"{i + 1}.  {describe(self.doc.project, block)}")  # also used for accessibility/tests
            label, body = describe_parts(self.doc.project, block)
            found = problems.get(i, [])
            item.setData(ROLE_TYPE, block.type)
            item.setData(ROLE_LABEL, label)
            item.setData(ROLE_BODY, body)
            item.setData(ROLE_LEVEL, "error" if any(p.level == "error" for p in found) else "warn" if found else "")
            item.setData(Qt.UserRole, i)
            item.setToolTip("\n".join(p.message for p in found))
        row = keep if select is None else select
        self.setCurrentRow(max(-1, min(row, len(blocks) - 1)) if blocks else -1)
        self.blockSignals(False)

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        if self.count() == 0:
            p = QPainter(self.viewport())
            p.setPen(QColor(T.faint))
            p.drawText(self.viewport().rect().adjusted(24, 0, -24, 0), Qt.AlignCenter | Qt.TextWordWrap,
                       "This scene is empty.\nAdd a step with the buttons above, or drag a picture onto the stage.")

    # ------------------------------------------------------------ interaction
    def move_row(self, src: int, dst: int) -> None:
        self.moved.emit(src, dst)

    def dropEvent(self, e) -> None:
        """Work out the new position ourselves instead of letting Qt shuffle the
        items, so the document stays the single source of truth."""
        src = self.currentRow()
        target = self.indexAt(e.position().toPoint())
        row = target.row() if target.isValid() else self.count()
        if target.isValid() and self.dropIndicatorPosition() == QAbstractItemView.BelowItem:
            row += 1
        dst = row - 1 if row > src else row
        e.setDropAction(Qt.IgnoreAction)
        e.accept()
        if src >= 0 and dst != src:
            QTimer.singleShot(0, lambda: self.move_row(src, dst))

    def keyPressEvent(self, e) -> None:
        row = self.currentRow()
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and row >= 0:
            self.delete_requested.emit(row)
        elif e.key() == Qt.Key_D and e.modifiers() & Qt.ControlModifier and row >= 0:
            self.duplicate_requested.emit(row)
        else:
            super().keyPressEvent(e)

    def _context_menu(self, pos) -> None:
        row = self.indexAt(pos).row()
        if row < 0:
            return
        self.setCurrentRow(row)
        menu = QMenu(self)
        menu.addAction("Duplicate").triggered.connect(lambda: self.duplicate_requested.emit(row))
        menu.addAction("Delete").triggered.connect(lambda: self.delete_requested.emit(row))
        menu.exec(self.viewport().mapToGlobal(pos))
