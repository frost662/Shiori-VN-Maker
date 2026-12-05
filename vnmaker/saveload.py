"""The save and load screen: pages of slots, each with its picture, page buttons and a bar of links.

Its look comes from the story's save options (see ui_config.clean_save_options). It is drawn over the
story like the other panels, and the editor draws the same screen for its live preview.
"""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .overlay import OverlayPanel

SHOT_WIDTH = 320  # the picture kept with each save, pixels wide
NAV_LABELS = {"save": "Save", "load": "Load", "config": "Config", "help": "Help", "title": "Title"}
PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def encode_shot(picture: QPixmap) -> str:
    """A small PNG of the game screen, as text, to keep in the save file."""
    small = picture.scaledToWidth(SHOT_WIDTH, Qt.SmoothTransformation)
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    small.save(buffer, "PNG")
    return base64.b64encode(bytes(buffer.data())).decode("ascii")


def decode_shot(text: Any) -> QPixmap | None:
    if not isinstance(text, str) or not text:
        return None
    try:
        raw = base64.b64decode(text, validate=True)
    except ValueError:
        return None
    picture = QPixmap()
    return picture if picture.loadFromData(raw, "PNG") else None


def load_backdrop(project, relative: str) -> QPixmap | None:
    """The background picture the story chose, or None for the plain colour."""
    if not relative:
        return None
    picture = QPixmap(str(project.asset_path(relative)))
    return None if picture.isNull() else picture


def _stylesheet(o: dict[str, Any], heading_color: str) -> str:
    return (
        f"QLabel#overlayHeading {{ color: {heading_color}; font-size: {o['heading_size']}px; }}"
        f"QPushButton#overlayButton {{ color: {o['text_color']}; border: 2px solid {o['accent_color']}; }}"
        "QPushButton#overlayButton:hover { background: rgba(255, 255, 255, 40); }"
        f"QPushButton#pageButton {{ background: {o['page_color']}; color: {o['page_text_color']};"
        f" border: 2px solid {o['page_color']}; border-radius: {o['page_radius']}px;"
        f" padding: 8px 6px; min-width: 56px; font-size: {o['text_size']}px; font-weight: bold; }}"
        f"QPushButton#pageButton:checked {{ background: {o['page_active_color']};"
        f" border-color: {o['page_active_color']}; }}"
        f"QPushButton#navCurrent {{ color: {o['page_text_color']}; background: {o['page_active_color']};"
        f" border: 2px solid {o['page_active_color']}; padding: 8px 18px; font-size: 16px; }}"
    )


class SlotCard(QWidget):
    """One save slot: its picture, number, time and the line of story it was saved at."""

    clicked = Signal(int)  # the slot's 0-based index

    def __init__(self, info: dict[str, Any], options: dict[str, Any], parent=None):
        super().__init__(parent)
        self.info = info
        self.options = options
        self._hover = False
        self.setMouseTracking(True)
        self.setMinimumSize(160, 90)
        self.setCursor(Qt.PointingHandCursor if info["enabled"] else Qt.ArrowCursor)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.info["enabled"]:
            self.clicked.emit(self.info["index"])
        else:
            super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        o = self.options
        on = self.info["enabled"]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        full = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        scale = o["card_scale"] / 100
        width, height = full.width() * scale, full.height() * scale
        rect = QRectF(full.center().x() - width / 2, full.center().y() - height / 2, width, height)
        radius = min(float(o["card_radius"]), min(rect.width(), rect.height()) / 2)
        card = QPainterPath()
        card.addRoundedRect(rect, radius, radius)
        fill = QColor(o["card_color"])
        if not on:
            fill.setAlpha(110)
        painter.fillPath(card, fill)
        if o["border_width"] > 0:
            edge = QColor(o["accent_color"] if (self._hover and on) else o["card_border_color"])
            if not on:
                edge.setAlpha(90)
            painter.setPen(QPen(edge, o["border_width"]))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(card)

        pad = rect.height() * 0.08
        inner = rect.adjusted(pad, pad, -pad, -pad)
        picture_rect = QRectF()
        if o["show_thumbnail"]:
            picture_w = min(inner.height() * 16 / 9, inner.width() * 0.5)
            picture_h = picture_w * 9 / 16
            picture_rect = QRectF(inner.left(), inner.top() + (inner.height() - picture_h) / 2,
                                  picture_w, picture_h)
            painter.save()
            clip = QPainterPath()
            clip.addRoundedRect(picture_rect, radius / 2, radius / 2)
            painter.setClipPath(clip)
            shot = self.info.get("shot")
            if shot is not None and not shot.isNull():
                painter.drawPixmap(picture_rect.toRect(), self._cover(shot, picture_rect.size()))
            else:
                painter.fillRect(picture_rect, QColor(0, 0, 0, 90))
            painter.restore()

        left = picture_rect.right() + pad * 2 if not picture_rect.isEmpty() else inner.left()
        text_rect = QRectF(left, inner.top(), inner.right() - left, inner.height())
        lines = self._lines()
        font = QFont()
        font.setPixelSize(o["text_size"])
        painter.setFont(font)
        color = QColor(o["text_color"])
        if not on:
            color.setAlpha(140)
        painter.setPen(color)
        line_h = o["text_size"] * 1.6
        top = text_rect.center().y() - line_h * len(lines) / 2
        metrics = QFontMetrics(font)
        for i, line in enumerate(lines):
            row = QRectF(text_rect.left(), top + i * line_h, text_rect.width(), line_h)
            painter.drawText(row, Qt.AlignVCenter | Qt.AlignLeft,
                             metrics.elidedText(line, Qt.ElideRight, int(text_rect.width())))
        painter.end()

    def _lines(self) -> list[str]:
        o, info = self.options, self.info
        number = f"{info['number']}." if o["show_number"] else ""
        if not info["enabled"] or not info.get("time") and not info.get("preview"):
            return [" ".join(part for part in (number, o["empty_text"]) if part)]
        first = " ".join(part for part in (number, info["time"] if o["show_date"] else "") if part)
        lines = [first]
        if o["show_text"] and info.get("preview"):
            lines.append(info["preview"])
        return lines

    @staticmethod
    def _cover(picture: QPixmap, size: QSize) -> QPixmap:
        scaled = picture.scaled(size.toSize(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x = (scaled.width() - int(size.width())) // 2
        y = (scaled.height() - int(size.height())) // 2
        return scaled.copy(x, y, int(size.width()), int(size.height()))


class SaveLoadPanel(OverlayPanel):
    """The save or load screen. A click on a slot emits ``chosen(index)``; a link emits ``navigate(action)``."""

    chosen = Signal(int)
    navigate = Signal(str)

    def __init__(self, mode: str, slots: list[dict[str, Any]], options: dict[str, Any], accent: str,
                 nav: list[str], backdrop: QPixmap | None = None, parent=None):
        o = options
        heading = o["save_heading"] if mode == "save" else o["load_heading"]
        super().__init__(heading, stylesheet=_stylesheet(o, o["heading_color"] or accent), parent=parent)
        self._options = o
        self._background = QColor(o["background_color"])
        self._backdrop = backdrop or QPixmap()
        self._backdrop_cache: tuple[QSize, QPixmap] | None = None
        per_page = o["columns"] * o["rows"]

        self._pages = QStackedWidget()
        self.page_buttons: list[QPushButton] = []
        page_column = QVBoxLayout()
        page_column.setSpacing(8)
        for page in range(o["pages"]):
            button = QPushButton(str(page + 1))
            button.setObjectName("pageButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, p=page: self.show_page(p))
            page_column.addWidget(button)
            self.page_buttons.append(button)
            host = QWidget()
            grid = QGridLayout(host)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(o["gap"])
            rows = -(-per_page // o["columns"])
            for r in range(rows):
                grid.setRowStretch(r, 1)
            for c in range(o["columns"]):
                grid.setColumnStretch(c, 1)
            for k in range(per_page):
                index = page * per_page + k
                info = slots[index] if index < len(slots) else {
                    "index": index, "number": index + 1, "enabled": False, "time": "", "preview": "", "shot": None}
                card = SlotCard(info, o)
                card.clicked.connect(self.chosen.emit)
                grid.addWidget(card, k // o["columns"], k % o["columns"])
            self._pages.addWidget(host)
        page_column.addStretch(1)
        page_holder = QWidget()
        page_holder.setLayout(page_column)
        page_holder.setVisible(o["pages"] > 1)
        row = QHBoxLayout()
        row.setSpacing(o["gap"])
        row.addWidget(page_holder)
        row.addWidget(self._pages, 1)
        self.body.addLayout(row, 1)
        self.show_page(0)

        # links along the bottom, to the other screens; the one for this screen is switched off
        for i, action in enumerate(nav if o["show_nav"] else []):
            link = QPushButton(NAV_LABELS.get(action, action))
            current = action == mode  # the screen being shown: highlighted, and not a link
            link.setObjectName("navCurrent" if current else "overlayButton")
            link.setCursor(Qt.ArrowCursor if current else Qt.PointingHandCursor)
            link.setEnabled(not current)
            link.clicked.connect(lambda _checked=False, a=action: self.navigate.emit(a))
            self.footer.insertWidget(i, link)

    def show_page(self, page: int) -> None:
        self._pages.setCurrentIndex(page)
        for i, button in enumerate(self.page_buttons):
            button.setChecked(i == page)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._background)
        if not self._backdrop.isNull():
            if self._backdrop_cache is None or self._backdrop_cache[0] != self.size():
                scaled = self._backdrop.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                               Qt.SmoothTransformation)
                self._backdrop_cache = (self.size(), scaled)
            scaled = self._backdrop_cache[1]
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            painter.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
        painter.end()


def _sample_slots(project, count: int, mode: str, picture: QPixmap | None) -> list[dict[str, Any]]:
    lines = ["A quiet platform. The last train was delayed again.",
             "Mira looked up at the sky, then back at the tracks.",
             "Rain hammered the roof of the empty platform."]
    slots = []
    for i in range(count):
        filled = i < 3
        slots.append({
            "index": i, "number": i + 1,
            "enabled": filled or mode == "save",
            "time": "2026-12-04 20:52" if filled else "",
            "preview": lines[i] if filled else "",
            "shot": picture if filled else None,
        })
    return slots


def _first_picture(project) -> QPixmap | None:
    folder = project.asset_path("assets")
    if not folder.is_dir():
        return None
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in PICTURE_SUFFIXES:
            picture = QPixmap(str(path))
            if not picture.isNull():
                return picture
    return None


def render_save_preview(project, mode: str, options: dict[str, Any], accent: str, size: QSize,
                        parent=None) -> QPixmap:
    """The save or load screen as the player shows it at ``size``, with sample saves. For the editor's preview."""
    count = options["columns"] * options["rows"] * options["pages"]
    sample = _first_picture(project)
    nav = ["save", "load", "config", "help", "title"] if mode == "save" else ["load", "config", "help"]
    panel = SaveLoadPanel(mode, _sample_slots(project, count, mode, sample), options, accent, nav,
                          backdrop=load_backdrop(project, options["background_image"]), parent=parent)
    panel.watches_right_click = False
    panel.setGeometry(0, 0, size.width(), size.height())
    panel.show()
    picture = panel.grab()
    panel.hide()
    panel.deleteLater()
    return picture
