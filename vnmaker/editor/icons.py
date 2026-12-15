"""Vector icons drawn with QPainter, so the editor needs no image files.

Every icon is described on a 24x24 grid and rendered crisply at any size,
including high-DPI screens.
"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .theme import CATEGORY, T

# Which icon stands for which kind of step.
BLOCK_ICON = {
    "say": "chat",
    "effect": "bolt",
    "choice": "choice",
    "bg": "landscape",
    "show": "person",
    "hide": "eye_off",
    "set": "sliders",
    "if": "diamond",
    "jump": "jump",
    "music": "music",
    "sfx": "bolt",
    "voice": "mic",
    "end": "flag",
}


def _pt(x: float, y: float) -> QPointF:
    return QPointF(x, y)


def _line(p: QPainter, x1: float, y1: float, x2: float, y2: float) -> None:
    p.drawLine(_pt(x1, y1), _pt(x2, y2))


def _poly(p: QPainter, *points: tuple[float, float]) -> None:
    p.drawPolyline(QPolygonF([_pt(x, y) for x, y in points]))


def _polygon(p: QPainter, *points: tuple[float, float]) -> None:
    p.drawPolygon(QPolygonF([_pt(x, y) for x, y in points]))


def _circle(p: QPainter, cx: float, cy: float, r: float) -> None:
    p.drawEllipse(_pt(cx, cy), r, r)


def _path(p: QPainter, build) -> None:
    path = QPainterPath()
    build(path)
    p.drawPath(path)


def _fill(p: QPainter, color: QColor) -> None:
    p.setBrush(color)


# --- the icons ---------------------------------------------------------------
def d_plus(p, c):
    _line(p, 12, 5, 12, 19)
    _line(p, 5, 12, 19, 12)


def d_trash(p, c):
    _line(p, 4, 7, 20, 7)
    _poly(p, (9, 7), (9, 4), (15, 4), (15, 7))
    _poly(p, (6, 7), (7, 20), (17, 20), (18, 7))
    _line(p, 10, 11, 10, 16)
    _line(p, 14, 11, 14, 16)


def d_copy(p, c):
    p.drawRoundedRect(QRectF(9, 9, 11, 11), 2.5, 2.5)
    _poly(p, (15, 9), (15, 6.5), (13.5, 5), (6.5, 5), (5, 6.5), (5, 13.5), (6.5, 15), (9, 15))


def d_up(p, c):
    _poly(p, (6, 15), (12, 9), (18, 15))


def d_down(p, c):
    _poly(p, (6, 9), (12, 15), (18, 9))


def d_undo(p, c):
    _poly(p, (8, 5), (4, 9), (8, 13))

    def build(path):
        path.moveTo(4, 9)
        path.lineTo(14, 9)
        path.cubicTo(20, 9, 20.5, 19, 13, 19)
        path.lineTo(9, 19)

    _path(p, build)


def d_redo(p, c):
    p.translate(24, 0)
    p.scale(-1, 1)
    d_undo(p, c)


def d_play(p, c):
    _fill(p, c)
    _polygon(p, (8, 5.5), (19, 12), (8, 18.5))


def d_play_scene(p, c):
    _line(p, 5, 6, 5, 18)
    _fill(p, c)
    _polygon(p, (9.5, 6), (19.5, 12), (9.5, 18))


def d_check(p, c):
    _circle(p, 12, 12, 9)
    _poly(p, (8, 12.5), (11, 15.5), (16, 9))


def d_alert(p, c):
    _polygon(p, (12, 4), (21, 20), (3, 20))
    _line(p, 12, 10, 12, 14)
    _fill(p, c)
    _circle(p, 12, 16.8, 0.7)


def d_save(p, c):
    def build(path):
        path.moveTo(5, 4)
        path.lineTo(16, 4)
        path.lineTo(20, 8)
        path.lineTo(20, 19)
        path.quadTo(20, 20, 19, 20)
        path.lineTo(5, 20)
        path.quadTo(4, 20, 4, 19)
        path.lineTo(4, 5)
        path.quadTo(4, 4, 5, 4)

    _path(p, build)
    p.drawRect(QRectF(8, 4, 7, 5))
    p.drawRect(QRectF(7, 13, 10, 7))


def d_open(p, c):
    _poly(p, (3, 18), (3, 6), (9, 6), (11, 8), (19, 8), (19, 11))
    _poly(p, (3, 18), (6, 11), (21, 11), (18, 18), (3, 18))


def d_new(p, c):
    _poly(p, (6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3))
    _poly(p, (14, 3), (14, 8), (19, 8))
    _line(p, 12.5, 12, 12.5, 18)
    _line(p, 9.5, 15, 15.5, 15)


def d_scenes(p, c):
    p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
    for x in (7, 17):
        _line(p, x, 5, x, 19)
    for y in (9.5, 14.5):
        _line(p, 3, y, 7, y)
        _line(p, 17, y, 21, y)


def d_person(p, c):
    _circle(p, 12, 8, 4)

    def build(path):
        path.moveTo(4.5, 20)
        path.cubicTo(4.5, 14, 19.5, 14, 19.5, 20)

    _path(p, build)


def d_landscape(p, c):
    p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 3, 3)
    _circle(p, 8.5, 10, 1.6)
    _poly(p, (4, 18), (10, 12.5), (14, 16.5), (16.5, 14), (20, 17.5))


def d_sliders(p, c):
    _line(p, 4, 8, 6.7, 8)
    _line(p, 11.3, 8, 20, 8)
    _circle(p, 9, 8, 2.3)
    _line(p, 4, 16, 13.2, 16)
    _line(p, 17.8, 16, 20, 16)
    _circle(p, 15.5, 16, 2.3)


def d_chat(p, c):
    p.drawRoundedRect(QRectF(4, 5, 16, 11), 3, 3)
    _poly(p, (9, 16), (9, 20), (13.5, 16))


def d_choice(p, c):
    _circle(p, 6, 12, 2)

    def build(path):
        path.moveTo(8, 12)
        path.cubicTo(12, 12, 12, 6, 16, 6)
        path.moveTo(8, 12)
        path.cubicTo(12, 12, 12, 18, 16, 18)

    _path(p, build)
    _circle(p, 18, 6, 2)
    _circle(p, 18, 18, 2)


def d_music(p, c):
    _line(p, 10.5, 17, 10.5, 6)
    _poly(p, (10.5, 6), (18.5, 4), (18.5, 15))
    _fill(p, c)
    p.drawEllipse(QRectF(5.5, 14.5, 5, 5))
    p.drawEllipse(QRectF(13.5, 12.5, 5, 5))


def d_mic(p, c):
    _poly(p, (9, 3.5), (15, 3.5), (15, 13), (9, 13))
    _line(p, 12, 13, 12, 19)
    _line(p, 8, 19.5, 16, 19.5)
    _path(p, lambda path: (path.moveTo(6.5, 13), path.arcTo(QRectF(6.5, 8, 11, 10), 180, 180)))


def d_bolt(p, c):
    _polygon(p, (13, 3), (5, 13.5), (11, 13.5), (10, 21), (19, 10), (13, 10))


def d_jump(p, c):
    _line(p, 4, 12, 19, 12)
    _poly(p, (14, 7), (19, 12), (14, 17))


def d_flag(p, c):
    _line(p, 6, 4, 6, 21)
    _poly(p, (6, 5), (18, 5), (15, 9), (18, 13), (6, 13))


def d_diamond(p, c):
    _polygon(p, (12, 3), (21, 12), (12, 21), (3, 12))


def d_eye_off(p, c):
    def build(path):
        path.moveTo(3, 12)
        path.cubicTo(6, 7, 18, 7, 21, 12)
        path.cubicTo(18, 17, 6, 17, 3, 12)

    _path(p, build)
    _circle(p, 12, 12, 2.5)
    _line(p, 5, 19, 19, 5)


def d_dots(p, c):
    _fill(p, c)
    for x in (6, 12, 18):
        _circle(p, x, 12, 1.7)


def d_close(p, c):
    _line(p, 6, 6, 18, 18)
    _line(p, 18, 6, 6, 18)


def d_import(p, c):
    _line(p, 12, 4, 12, 15)
    _poly(p, (8, 11), (12, 15), (16, 11))
    _poly(p, (5, 17), (5, 20), (19, 20), (19, 17))


def d_flag_start(p, c):
    _line(p, 6, 4, 6, 21)
    _fill(p, c)
    _polygon(p, (6, 5), (18, 5), (15, 9), (18, 13), (6, 13))


def d_help(p, c):
    _circle(p, 12, 12, 9)

    def build(path):
        path.moveTo(9.3, 9.6)
        path.cubicTo(9.5, 6.6, 14.5, 6.6, 14.7, 9.6)
        path.cubicTo(14.8, 11.4, 12, 11.6, 12, 14)

    _path(p, build)
    _fill(p, c)
    _circle(p, 12, 16.9, 0.8)


DRAW = {
    name[2:]: fn
    for name, fn in globals().items()
    if name.startswith("d_") and callable(fn)
}


@lru_cache(maxsize=1024)
def _render(name: str, color: str, size: int) -> QPixmap:
    ratio = 2
    pix = QPixmap(size * ratio, size * ratio)
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.scale(size / 24, size / 24)
    c = QColor(color)
    p.setPen(QPen(c, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    DRAW[name](p, c)
    p.end()
    return pix


def pixmap(name: str, color: str | None = None, size: int = 20) -> QPixmap:
    return _pixmap(name, color or T.dim, size)


@lru_cache(maxsize=1024)
def _pixmap(name: str, color: str, size: int) -> QPixmap:
    return _render(name, color, size)


def icon(name: str, color: str | None = None, size: int = 20) -> QIcon:
    return _icon(name, color or T.dim, size)


@lru_cache(maxsize=512)
def _icon(name: str, color: str, size: int) -> QIcon:
    """An icon that greys out by itself when its button is disabled."""
    out = QIcon()
    out.addPixmap(_render(name, color, size), QIcon.Normal)
    out.addPixmap(_render(name, T.faint, size), QIcon.Disabled)
    return out


def icon_toggle(name: str, off: str | None = None, on: str | None = None, size: int = 22) -> QIcon:
    return _icon_toggle(name, off or T.dim, on or T.text, size)


@lru_cache(maxsize=128)
def _icon_toggle(name: str, off: str, on: str, size: int) -> QIcon:
    """Icon for checkable buttons: muted when off, bright when on."""
    out = QIcon()
    out.addPixmap(_render(name, off, size), QIcon.Normal, QIcon.Off)
    out.addPixmap(_render(name, on, size), QIcon.Normal, QIcon.On)
    out.addPixmap(_render(name, on, size), QIcon.Active, QIcon.Off)
    out.addPixmap(_render(name, on, size), QIcon.Active, QIcon.On)
    return out


@lru_cache(maxsize=128)
def badge(kind: str, size: int = 36) -> QPixmap:
    """The coloured tile that stands for a kind of step."""
    color = CATEGORY.get(kind, T.dim)
    ratio = 2
    pix = QPixmap(size * ratio, size * ratio)
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    tint = QColor(color)
    tint.setAlphaF(0.17)
    p.setPen(Qt.NoPen)
    p.setBrush(tint)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.28, size * 0.28)
    glyph = int(size * 0.56)
    p.drawPixmap(int((size - glyph) / 2), int((size - glyph) / 2), _render(BLOCK_ICON.get(kind, "dots"), color, glyph))
    p.end()
    return pix


def swatch(color: str, size: int = 14) -> QIcon:
    """A small filled circle (character colours, the start-scene marker)."""
    return _swatch(color, size)


@lru_cache(maxsize=128)
def _swatch(color: str, size: int) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pix)
