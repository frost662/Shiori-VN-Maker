"""The story map: every scene as a box, every jump or choice as an arrow.

Drag boxes to arrange them (the positions are saved in the story and can be
undone). Double-click a box to open that scene in the editor. Red boxes have
errors, green ones are the start scene.
"""
from __future__ import annotations

import math
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QDialog,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..model import auto_layout, scene_links
from .theme import T

NODE_W = 210
NODE_H = 78
EDGE_COLORS = {"jump": "faint", "choice": "accent", "if": "warn"}  # theme token names


def _short(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _boundary(center: QPointF, toward: QPointF) -> QPointF:
    """Where the line from ``center`` towards ``toward`` leaves the node's box."""
    dx = toward.x() - center.x()
    dy = toward.y() - center.y()
    if dx == 0 and dy == 0:
        return center
    tx = (NODE_W / 2) / abs(dx) if dx else math.inf
    ty = (NODE_H / 2) / abs(dy) if dy else math.inf
    t = min(tx, ty)
    return QPointF(center.x() + dx * t, center.y() + dy * t)


class _Node(QGraphicsRectItem):
    def __init__(self, sid: str, title: str, detail: str, start: bool, error: bool, on_moved, on_open):
        super().__init__(0, 0, NODE_W, NODE_H)
        self.sid = sid
        self.on_moved = on_moved
        self.on_open = on_open
        self.on_geometry = None  # set by StoryMap, redraws the arrows while dragging
        self._press = None

        self.setFlags(
            QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setCursor(Qt.OpenHandCursor)
        if error:
            edge = QColor(T.bad)
        elif start:
            edge = QColor(T.ok)
        else:
            edge = QColor(T.faint)
        self.setPen(QPen(edge, 2.5 if (start or error) else 1.5))
        self.setBrush(QBrush(QColor(T.surface)))
        self.setZValue(1)

        head = QFont()
        head.setPointSize(11)
        head.setBold(True)
        title_item = QGraphicsSimpleTextItem(_short(title, 24), self)
        title_item.setFont(head)
        title_item.setBrush(QBrush(QColor(T.text)))
        title_item.setPos(12, 10)
        detail_item = QGraphicsSimpleTextItem(detail, self)
        detail_item.setBrush(QBrush(QColor(T.dim)))
        detail_item.setPos(12, 42)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged and self.on_geometry:
            self.on_geometry()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self._press = self.pos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self._press is not None and (self.pos() - self._press).manhattanLength() > 0.5:
            self.on_moved(self.sid, self.pos())
        self._press = None

    def mouseDoubleClickEvent(self, event):
        self.on_open(self.sid)


class StoryMap(QWidget):
    def __init__(self, doc, on_open: Callable[[str], None], parent=None):
        super().__init__(parent)
        self.doc = doc
        self.on_open = on_open
        self.canvas = QGraphicsScene(self)
        self.canvas.setBackgroundBrush(QBrush(QColor(T.letterbox)))
        self.view = QGraphicsView(self.canvas)
        self.view.setRenderHint(QPainter.Antialiasing)
        self.view.setDragMode(QGraphicsView.RubberBandDrag)
        self.view.setMinimumSize(720, 480)

        self.hint = QLabel(
            "Drag boxes to arrange them. Double-click a box to open its scene. "
            "Arrows: jumps (grey), choices (blue), conditions (amber)."
        )
        self.hint.setWordWrap(True)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.rebuild)
        tidy = QPushButton("Tidy layout")
        tidy.clicked.connect(self.tidy)
        fit = QPushButton("Fit")
        fit.clicked.connect(self.fit)
        bar = QHBoxLayout()
        bar.addWidget(self.hint, 1)
        bar.addWidget(refresh)
        bar.addWidget(tidy)
        bar.addWidget(fit)

        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(self.view, 1)

        self._edges: list = []
        self._nodes: dict[str, _Node] = {}
        self.rebuild()
        self.fit()
        # stay in step with the story while the map is open (bound methods, so Qt
        # drops these connections when the map closes)
        doc.structure_changed.connect(self.rebuild)
        doc.content_changed.connect(self._content_changed)

    # ------------------------------------------------------------- building
    def _content_changed(self, scene: str, _index: int) -> None:
        # moving a box also reports a change (with no scene); the map already shows that
        if scene:
            self.rebuild()

    def rebuild(self) -> None:
        project = self.doc.project
        self.canvas.clear()
        self._edges = []
        self._nodes = {}
        positions = auto_layout(project)
        errors = {p.scene for p in self.doc.problems() if p.level == "error"}

        for sid, scene in project.scenes.items():
            is_start = sid == project.start
            detail = f"{'Start · ' if is_start else ''}{len(scene.blocks)} steps"
            node = _Node(sid, scene.name or sid, detail, is_start, sid in errors, self._moved, self.on_open)
            node.on_geometry = self._draw_edges
            x, y = positions[sid]
            node.setPos(x, y)
            self.canvas.addItem(node)
            self._nodes[sid] = node
        self._draw_edges()

    def _draw_edges(self) -> None:
        for item in self._edges:
            if item.scene() is self.canvas:
                self.canvas.removeItem(item)
        self._edges = []
        for link in scene_links(self.doc.project):
            a = self._nodes.get(link.source)
            b = self._nodes.get(link.target)
            if a is None or b is None or a is b:
                continue
            color = QColor(getattr(T, EDGE_COLORS.get(link.kind, "faint")))
            start_c = a.sceneBoundingRect().center()
            end_c = b.sceneBoundingRect().center()
            start = _boundary(start_c, end_c)
            end = _boundary(end_c, start_c)
            mid_x = (start.x() + end.x()) / 2

            path = QPainterPath(start)
            path.cubicTo(QPointF(mid_x, start.y()), QPointF(mid_x, end.y()), end)
            line = QGraphicsPathItem(path)
            line.setPen(QPen(color, 2))
            line.setZValue(0)
            self.canvas.addItem(line)
            self._edges.append(line)

            direction = QPointF(end.x() - mid_x, end.y() - start.y())
            length = math.hypot(direction.x(), direction.y())
            if length > 0:
                ux, uy = direction.x() / length, direction.y() / length
                base = QPointF(end.x() - ux * 12, end.y() - uy * 12)
                side = QPointF(-uy * 6, ux * 6)
                arrow = QPolygonF([end, base + side, base - side])
                head = QGraphicsPolygonItem(arrow)
                head.setBrush(QBrush(color))
                head.setPen(QPen(color))
                head.setZValue(0)
                self.canvas.addItem(head)
                self._edges.append(head)

            label = QGraphicsSimpleTextItem(link.label)
            label.setBrush(QBrush(color))
            label.setPos(mid_x - 40, (start.y() + end.y()) / 2 - 8)
            label.setZValue(2)
            self.canvas.addItem(label)
            self._edges.append(label)

    # -------------------------------------------------------------- actions
    def _moved(self, sid: str, pos: QPointF) -> None:
        with self.doc.edit(key="move-map-box", structural=False):
            graph = self.doc.project.ui.setdefault("graph", {})
            graph.setdefault("positions", {})[sid] = [round(pos.x(), 1), round(pos.y(), 1)]

    def tidy(self) -> None:
        with self.doc.edit(key="tidy-story-map", structural=False):
            self.doc.project.ui.pop("graph", None)
        self.rebuild()

    def fit(self) -> None:
        bounds = self.canvas.itemsBoundingRect()
        if not bounds.isEmpty():
            self.view.fitInView(bounds.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)


def open_story_map(parent, doc, open_scene: Callable[[str], None]) -> QDialog:
    """Show the story map in its own window. Keep the returned dialog alive if you hold it."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Story map")
    dialog.resize(1000, 650)
    layout = QVBoxLayout(dialog)
    layout.addWidget(StoryMap(doc, open_scene, dialog))
    dialog.show()
    return dialog
