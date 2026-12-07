"""The stage: a live preview of the selected step that is also a drop target.

* Drop a picture on it to set the background (or show a character, if the
  picture is one of their sprites), drop a sound to start music.
* Drag a character from the Characters panel onto it to make them appear there.
* Drag a character already on stage left or right to move them.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QMessageBox, QWidget

from ..engine import ChoiceEvent, ChoiceOption, SayEvent
from ..model import POSITIONS, ProjectError
from ..render import Renderer
from .document import Document
from .panels import MIME_ASSET, MIME_SPRITE, local_files

SNAP = 0.03  # snap to a named position when this close (fraction of screen width)
MIN_X, MAX_X = 0.04, 0.96


def snap_position(fraction: float):
    """A named position when close to one, otherwise a rounded number."""
    fraction = max(MIN_X, min(MAX_X, fraction))
    for name, at in POSITIONS.items():
        if abs(fraction - at) <= SNAP:
            return name
    return round(fraction, 3)


class StageCanvas(QWidget):
    block_inserted = Signal(int)  # a drop created a new step at this index
    block_clicked = Signal(int)  # a character was clicked: select the step that shows them

    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        self.renderer = Renderer(doc.project)
        self.scene_id = ""
        self.index = -1
        self._drag: tuple[int, str] | None = None
        self._guides = False
        self._scale = 1.0
        self._offset = QPointF(0, 0)
        self.setMinimumSize(480, 270)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        doc.assets_changed.connect(self._assets_changed)

    # ------------------------------------------------------------------ state
    def set_position(self, scene_id: str, index: int) -> None:
        self.scene_id, self.index = scene_id, index
        self.update()

    def _assets_changed(self) -> None:
        self.renderer.clear_cache()
        self.update()

    def _blocks(self):
        scene = self.doc.project.scenes.get(self.scene_id)
        return scene.blocks if scene else []

    def _selected_block(self):
        blocks = self._blocks()
        return blocks[self.index] if 0 <= self.index < len(blocks) else None

    def _show_block_for(self, cid: str) -> int:
        """Index of the step that last showed this character at or before the selection."""
        blocks = self._blocks()
        for i in range(min(self.index, len(blocks) - 1), -1, -1):
            if blocks[i].type == "show" and blocks[i].get("char") == cid:
                return i
        return -1

    # ------------------------------------------------------------------ paint
    def _fit(self) -> None:
        W, H = self.renderer.W, self.renderer.H
        self._scale = min(self.width() / W, self.height() / H)
        self._offset = QPointF((self.width() - W * self._scale) / 2, (self.height() - H * self._scale) / 2)

    def _logical(self, pos: QPointF) -> QPointF:
        return QPointF((pos.x() - self._offset.x()) / self._scale, (pos.y() - self._offset.y()) / self._scale)

    def paintEvent(self, _event) -> None:
        r = self.renderer
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor(24, 24, 32))
        self._fit()
        p.translate(self._offset)
        p.scale(self._scale, self._scale)
        p.setClipRect(0, 0, r.W, r.H)

        project = self.doc.project
        if self.scene_id not in project.scenes:
            r.paint_background(p, "")
            p.end()
            return
        state = self.doc.preview(self.scene_id, self.index)
        block = self._selected_block()
        r.paint_background(p, state.bg)

        speaker = block.get("speaker", "") if block is not None and block.type == "say" else ""
        for cid, entry in state.stage.items():
            alpha = 0.62 if speaker and speaker in state.stage and cid != speaker else 1.0
            r.paint_sprite(p, cid, entry, alpha)

        if self._guides or self._drag is not None:
            p.setPen(QPen(QColor(255, 255, 255, 110), 2, Qt.DashLine))
            for at in POSITIONS.values():
                p.drawLine(int(at * r.W), 0, int(at * r.W), r.H)

        if self._drag is not None:
            _i, cid = self._drag
            if cid in state.stage:
                p.setPen(QPen(QColor(120, 190, 255), 3, Qt.DashLine))
                p.drawRect(r.sprite_rect(cid, state.stage[cid]))

        if block is not None and block.type == "say":
            char = project.characters.get(block.get("speaker", ""))
            ev = SayEvent(
                block.get("speaker", ""),
                char.name if char else "",
                char.color if char else "#ffffff",
                str(block.get("text", "")),
            )
            r.paint_textbox(p, ev, float(len(ev.text)), blink=False)
        elif block is not None and block.type == "choice":
            options = [ChoiceOption(o.get("text", ""), o.get("goto", "")) for o in block.get("options", [])]
            ev = ChoiceEvent(options, str(block.get("prompt", "")))
            r.paint_choice(p, ev, r.choice_rects(len(options), bool(ev.prompt)), -1)
        elif block is not None and block.type == "end":
            p.fillRect(0, 0, r.W, r.H, QColor(0, 0, 0, 150))
            p.setPen(QColor(255, 255, 255))
            p.setFont(r.title_font)
            p.drawText(QRectF(0, 0, r.W, r.H), Qt.AlignCenter, "The End")
        p.end()

    # --------------------------------------------------------- moving sprites
    def _sprite_at(self, pos: QPointF) -> str:
        """Id of the topmost character under a widget position, ignoring transparent pixels."""
        if self.scene_id not in self.doc.project.scenes:
            return ""
        point = self._logical(pos)
        state = self.doc.preview(self.scene_id, self.index)
        for cid, entry in reversed(list(state.stage.items())):
            rect = self.renderer.sprite_rect(cid, entry)
            if not rect.contains(point):
                continue
            char = self.doc.project.characters.get(cid)
            rel = char.sprites.get(entry.sprite, "") if char else ""
            pix = self.renderer.sprite_pix(rel, entry.layers, entry.scale) if rel else None
            if pix is None:
                return cid
            x, y = int(point.x() - rect.x()), int(point.y() - rect.y())
            if 0 <= x < pix.width() and 0 <= y < pix.height() and pix.toImage().pixelColor(x, y).alpha() > 12:
                return cid
        return ""

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            return
        cid = self._sprite_at(e.position())
        if not cid:
            return
        idx = self._show_block_for(cid)
        if idx >= 0:
            self._drag = (idx, cid)
            self.block_clicked.emit(idx)
            self.setCursor(Qt.ClosedHandCursor)
            self.update()

    def mouseMoveEvent(self, e) -> None:
        if self._drag is not None:
            idx, _cid = self._drag
            fraction = self._logical(e.position()).x() / self.renderer.W
            self.doc.update_block(self.scene_id, idx, pos=snap_position(fraction))
            return
        self.setCursor(Qt.OpenHandCursor if self._sprite_at(e.position()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _e) -> None:
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.ArrowCursor)
            self.update()

    # ------------------------------------------------------------------ drops
    def _wants(self, md) -> bool:
        return md.hasFormat(MIME_ASSET) or md.hasFormat(MIME_SPRITE) or md.hasUrls()

    def dragEnterEvent(self, e) -> None:
        if self._wants(e.mimeData()):
            self._guides = True
            e.acceptProposedAction()
            self.update()
        else:
            e.ignore()

    def dragMoveEvent(self, e) -> None:
        e.acceptProposedAction() if self._wants(e.mimeData()) else e.ignore()

    def dragLeaveEvent(self, _e) -> None:
        self._guides = False
        self.update()

    def dropEvent(self, e) -> None:
        self._guides = False
        fraction = self._logical(e.position()).x() / self.renderer.W
        try:
            inserted = self.handle_drop(e.mimeData(), fraction)
        except (ProjectError, OSError) as exc:
            QMessageBox.warning(self, "Can't use that file", str(exc))
            inserted = None
        if inserted is None:
            e.ignore()
        else:
            e.acceptProposedAction()
        self.update()

    def _sprite_owner(self, rel: str) -> tuple[str, str] | None:
        for cid, char in self.doc.project.characters.items():
            for tag, path in char.sprites.items():
                if path == rel:
                    return cid, tag
        return None

    def handle_drop(self, mime, fraction: float) -> int | None:
        """Turn a drop into a new step after the selected one. Returns its index."""
        if self.scene_id not in self.doc.project.scenes:
            return None
        blocks = self._blocks()
        at = len(blocks) if self.index < 0 else self.index + 1
        pos = snap_position(fraction)
        last: int | None = None

        if mime.hasFormat(MIME_SPRITE):
            cid, _, tag = bytes(mime.data(MIME_SPRITE)).decode("utf-8").partition("/")
            if cid not in self.doc.project.characters:
                return None
            last = self.doc.add_block(self.scene_id, "show", at, char=cid, sprite=tag, pos=pos)
        else:
            if mime.hasFormat(MIME_ASSET):
                rels = [bytes(mime.data(MIME_ASSET)).decode("utf-8")]
            elif mime.hasUrls():
                rels = [self.doc.import_asset(Path(p)) for p in local_files(mime)]
            else:
                return None
            for rel in rels:
                kind = self.doc.asset_kind(rel)
                owner = self._sprite_owner(rel) if kind == "image" else None
                if owner:
                    last = self.doc.add_block(self.scene_id, "show", at, char=owner[0], sprite=owner[1], pos=pos)
                elif kind == "image":
                    last = self.doc.add_block(self.scene_id, "bg", at, image=rel)
                elif kind == "audio":
                    last = self.doc.add_block(self.scene_id, "music", at, file=rel)
                else:
                    continue
                at = last + 1
        if last is not None:
            self.block_inserted.emit(last)
        return last
