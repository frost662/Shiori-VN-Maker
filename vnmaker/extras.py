"""The title screen's extras, shown inside the game window: the CG gallery and help.

A gallery picture unlocks the first time a story shows it as a background
(a ``bg`` step). Unlocks are kept with the saves, so they survive restarts.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .overlay import OverlayPanel

THUMB = QSize(240, 135)  # the picture size thumbnails are drawn at


def is_unlocked(entry: dict[str, Any], unlocked: set[str]) -> bool:
    return bool(entry.get("unlocked")) or entry["image"] in unlocked


def thumbnail(path, locked: bool, label: str = "?", radius: int = 8, frame: str = "#1e1c2c") -> QPixmap:
    """A card picture: the frame colour with rounded corners, and the picture (or a ? for a locked one)."""
    canvas = QPixmap(THUMB)
    canvas.fill(Qt.transparent)
    picture = QPixmap(str(path)) if path.is_file() else QPixmap()
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    card = QPainterPath()
    card.addRoundedRect(QRectF(canvas.rect()), radius, radius)
    painter.fillPath(card, QColor(frame))
    painter.setClipPath(card)
    if not picture.isNull() and not locked:
        scaled = picture.scaled(THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap((THUMB.width() - scaled.width()) // 2, (THUMB.height() - scaled.height()) // 2, scaled)
    else:
        font = QFont()
        font.setPixelSize(44)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(200, 200, 220))
        painter.drawText(canvas.rect(), Qt.AlignCenter, "?" if locked else label)
    painter.end()
    return canvas


class GalleryPanel(OverlayPanel):
    """The pictures of the story: a grid of thumbnails, and each one full size with its caption.

    The heading, the number of columns, whether locked pictures show, the text on
    them, the card size and corners, the background and the colours all come from
    the story's gallery options. An empty heading colour uses the story's accent.
    """

    def __init__(self, project, entries: list[dict[str, Any]], unlocked: set[str], options: dict[str, Any],
                 accent: str = "#e8799b", parent=None):
        heading = options.get("heading_color") or accent
        text = options.get("text_color") or "#e6e6f0"
        button = options.get("accent_color") or "#ffffff"
        super().__init__(options["title"], stylesheet=(
            f"QLabel#overlayHeading {{ color: {heading}; }}"
            f"QLabel#overlayText {{ color: {text}; }}"
            f"QPushButton#overlayButton {{ color: {text}; border: 2px solid {button}; }}"
            "QPushButton#overlayButton:hover { background: rgba(255, 255, 255, 40); }"
        ), parent=parent)
        self.project = project
        self.entries = entries
        self.unlocked = set(unlocked)
        self.options = options
        self._background = QColor(options.get("background_color") or "#0a0a14")
        self._backdrop = QPixmap()  # the background picture, if the story has one and the file exists
        if options.get("background_image"):
            self._backdrop = QPixmap(str(project.asset_path(options["background_image"])))
        self._backdrop_cache: tuple[QSize, QPixmap] | None = None
        self._picture: QPixmap | None = None
        self._open_order: list[int] = []  # unlocked pictures, in gallery order, for Previous / Next
        self._pos = 0

        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)

        # page 0: the grid of thumbnails
        grid_page = QWidget()
        grid_layout = QVBoxLayout(grid_page)
        grid_layout.setContentsMargins(0, 0, 0, 0)
        self.status = QLabel()
        self.status.setObjectName("overlayText")
        self.grid = QListWidget()
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setSpacing(8)
        self.grid.setWordWrap(True)
        self.grid.itemActivated.connect(self._activated)
        grid_layout.addWidget(self.status)
        grid_layout.addWidget(self.grid, 1)
        self.stack.addWidget(grid_page)

        # page 1: one picture full size, with its caption and Previous / Next
        view_page = QWidget()
        view_layout = QVBoxLayout(view_page)
        view_layout.setContentsMargins(0, 0, 0, 0)
        self.picture_label = QLabel()
        self.picture_label.setAlignment(Qt.AlignCenter)
        self.picture_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.caption = QLabel()
        self.caption.setObjectName("overlayText")
        self.caption.setAlignment(Qt.AlignCenter)
        self.caption.setWordWrap(True)
        nav = QHBoxLayout()
        self.prev_button = QPushButton("‹  Previous")
        self.back_button = QPushButton("Back to gallery")
        self.next_button = QPushButton("Next  ›")
        for button in (self.prev_button, self.back_button, self.next_button):
            button.setObjectName("overlayButton")
            button.setCursor(Qt.PointingHandCursor)
            nav.addWidget(button)
        self.prev_button.clicked.connect(lambda: self._step(-1))
        self.next_button.clicked.connect(lambda: self._step(1))
        self.back_button.clicked.connect(self._back)
        view_layout.addWidget(self.picture_label, 1)
        view_layout.addWidget(self.caption)
        view_layout.addLayout(nav)
        self.stack.addWidget(view_page)

        self._fill()

    # ----------------------------------------------------------- the grid
    def _visible_indexes(self) -> list[int]:
        show_locked = self.options.get("show_locked", True)
        return [i for i, entry in enumerate(self.entries)
                if show_locked or is_unlocked(entry, self.unlocked)]

    def _fill(self) -> None:
        self.grid.clear()
        opened = 0
        for index in self._visible_indexes():
            entry = self.entries[index]
            is_open = is_unlocked(entry, self.unlocked)
            opened += is_open
            path = self.project.asset_path(entry["image"])
            look = {"radius": int(self.options.get("card_radius", 8)),
                    "frame": self.options.get("card_color") or "#1e1c2c"}
            if is_open:
                icon = QIcon(thumbnail(path, locked=False, **look))
                text = entry["title"] or path.stem
            else:
                icon = QIcon(thumbnail(path, locked=True, **look))
                text = self.options.get("locked_label", "Locked")
            item = QListWidgetItem(icon, text)
            item.setData(Qt.UserRole, index)
            item.setTextAlignment(Qt.AlignCenter)
            self.grid.addItem(item)
        self.status.setText(f"{opened} of {len(self.entries)} unlocked. Choose a picture to see it full size.")
        self._layout_grid()
        self.stack.setCurrentIndex(0)

    def _layout_grid(self) -> None:
        """Size the thumbnails so the chosen number of columns fits the window.

        Each card gets its share of the row; the card scale makes it a smaller part of that share.
        """
        columns = int(self.options.get("columns", 3))
        cell = max(160, (self.grid.viewport().width() - 16) // columns)
        width = int((cell - 16) * int(self.options.get("card_scale", 100)) / 100)
        height = int(width * THUMB.height() / THUMB.width())
        self.grid.setIconSize(QSize(width, height))
        self.grid.setGridSize(QSize(cell, height + 48))

    # ------------------------------------------------------- the viewer
    def _activated(self, item: QListWidgetItem) -> None:
        index = item.data(Qt.UserRole)
        if is_unlocked(self.entries[index], self.unlocked):
            self._show_picture(index)

    def _show_picture(self, index: int) -> None:
        entry = self.entries[index]
        self._picture = QPixmap(str(self.project.asset_path(entry["image"])))
        self.caption.setText(entry.get("caption") or entry.get("title") or "")
        self._open_order = [i for i in self._visible_indexes() if is_unlocked(self.entries[i], self.unlocked)]
        self._pos = self._open_order.index(index) if index in self._open_order else 0
        many = len(self._open_order) > 1
        self.prev_button.setEnabled(many)
        self.next_button.setEnabled(many)
        self.stack.setCurrentIndex(1)
        QTimer.singleShot(0, self._render)

    def _render(self) -> None:
        if self._picture is None or self._picture.isNull():
            self.picture_label.setText("This picture is missing from the assets folder.")
            return
        self.picture_label.setPixmap(
            self._picture.scaled(self.picture_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _step(self, delta: int) -> None:
        if len(self._open_order) < 2:
            return
        self._pos = (self._pos + delta) % len(self._open_order)
        self._show_picture(self._open_order[self._pos])

    def _back(self) -> None:
        self.stack.setCurrentIndex(0)

    def back(self) -> None:
        # a picture goes back to the thumbnails first; the thumbnails then close the gallery
        if self.stack.currentIndex() == 1:
            self._back()
        else:
            super().back()

    # ----------------------------------------------------------- events
    def paintEvent(self, event) -> None:
        """The background: the colour, with the picture covering it if the story chose one."""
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

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.stack.currentIndex() == 0:
            self._layout_grid()
        else:
            self._render()

    def keyPressEvent(self, event) -> None:
        if self.stack.currentIndex() == 1:
            if event.key() in (Qt.Key_Escape, Qt.Key_Backspace):
                self._back()
                return
            if event.key() in (Qt.Key_Right, Qt.Key_Space, Qt.Key_Return):
                self._step(1)
                return
            if event.key() == Qt.Key_Left:
                self._step(-1)
                return
        super().keyPressEvent(event)


class HelpPanel(OverlayPanel):
    """The author's help text, shown from the title screen."""

    def __init__(self, text: str, title: str = "Help", parent=None):
        super().__init__(title, parent=parent)
        view = QTextBrowser()
        view.setPlainText(text)
        self.body.addWidget(view, 1)


def render_gallery_preview(project, entries: list[dict[str, Any]], options: dict[str, Any], accent: str,
                           size: QSize, parent=None) -> QPixmap:
    """The gallery as the player shows it at ``size``, drawn once. The editor uses it for its live preview."""
    panel = GalleryPanel(project, entries, set(), options, accent=accent, parent=parent)
    panel.watches_right_click = False
    panel.setGeometry(0, 0, size.width(), size.height())
    panel.show()
    picture = panel.grab()
    panel.hide()
    panel.deleteLater()
    return picture
