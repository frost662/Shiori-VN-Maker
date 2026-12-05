"""Panels that open inside the game window, over the story.

Settings, the gallery, help, the backlog and the save/load slots used to be
separate windows. They are now widgets placed over the player, so the whole
experience stays in one window. Each panel emits ``closed`` when it should go
away; the player hides it and carries on with the story.
"""
from __future__ import annotations

import html

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

BASE_STYLE = """
#overlayPanel { background: rgba(10, 10, 20, 230); }
QLabel#overlayHeading { color: #ffffff; font-size: 28px; font-weight: bold; }
QLabel#overlayText { color: #e6e6f0; font-size: 16px; }
QPushButton#overlayButton {
    background: rgba(255, 255, 255, 20); color: #ffffff;
    border: 2px solid rgba(255, 255, 255, 140); border-radius: 6px;
    padding: 8px 18px; font-size: 16px;
}
QPushButton#overlayButton:hover { background: rgba(255, 255, 255, 50); }
QPushButton#overlayButton:disabled { color: rgba(255, 255, 255, 80); border-color: rgba(255, 255, 255, 50); }
QListWidget, QTextBrowser {
    background: rgba(255, 255, 255, 18); color: #f2f2f8;
    border: 1px solid rgba(255, 255, 255, 60); border-radius: 6px; font-size: 16px;
}
QListWidget::item { color: #f2f2f8; padding: 6px; }
QListWidget::item:selected { background: rgba(255, 255, 255, 40); color: #ffffff; }
"""


class OverlayPanel(QWidget):
    """A full-window panel with a heading, a body and a Return button at the bottom."""

    closed = Signal()
    watches_right_click = True  # False for a panel that is only drawn, never clicked

    def __init__(self, title: str, stylesheet: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("overlayPanel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet(BASE_STYLE + stylesheet)

        self.heading = QLabel(title)
        self.heading.setObjectName("overlayHeading")
        self.body = QVBoxLayout()
        self.footer = QHBoxLayout()
        self.return_button = QPushButton("Return")
        self.return_button.setObjectName("overlayButton")
        self.return_button.setCursor(Qt.PointingHandCursor)
        self.return_button.clicked.connect(self.close_panel)
        self.footer.addStretch(1)
        self.footer.addWidget(self.return_button)

        root = QVBoxLayout(self)
        root.setContentsMargins(48, 32, 48, 28)
        root.setSpacing(14)
        root.addWidget(self.heading)
        root.addLayout(self.body, 1)
        root.addLayout(self.footer)

    def close_panel(self) -> None:
        self.closed.emit()

    def back(self) -> None:
        """One step back, as the right mouse button and Escape do. Panels with sub-pages override this."""
        self.close_panel()

    # A right-click anywhere in the panel goes back. Children (lists, text, sliders) would
    # otherwise swallow the click, so the panel watches the application while it is shown.
    def showEvent(self, event) -> None:
        super().showEvent(event)
        app = QApplication.instance()
        if app is not None and self.watches_right_click:
            app.installEventFilter(self)

    def hideEvent(self, event) -> None:
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().hideEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if isinstance(obj, QWidget) and (obj is self or self.isAncestorOf(obj)):
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.RightButton:
                self.back()
                return True
            if event.type() == QEvent.ContextMenu:  # no pop-up menus inside a panel
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.back()
            return
        super().keyPressEvent(event)


class BacklogPanel(OverlayPanel):
    """What has been said so far, newest at the bottom."""

    def __init__(self, log: list[tuple[str, str]], parent=None):
        super().__init__("Backlog", parent=parent)
        view = QTextBrowser()
        if log:
            parts = []
            for name, text in log:
                who = f"<b>{html.escape(name)}</b><br>" if name else ""
                parts.append(f"<p>{who}{html.escape(text)}</p>")
            view.setHtml("".join(parts))
        else:
            view.setPlainText("Nothing has been said yet.")
        view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())
        self.body.addWidget(view, 1)


class SlotPanel(OverlayPanel):
    """Eight save slots. Choose one with a double-click or Enter; it emits ``chosen(index)``."""

    chosen = Signal(int)

    def __init__(self, title: str, labels: list[str], enabled: list[bool], parent=None):
        super().__init__(title, parent=parent)
        self.list = QListWidget()
        for label, on in zip(labels, enabled):
            item = QListWidgetItem(label)
            if not on:
                item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
            self.list.addItem(item)
        self.list.setCurrentRow(next((i for i, on in enumerate(enabled) if on), 0))
        self.list.itemActivated.connect(self._activated)
        self.body.addWidget(self.list, 1)
        self.list.setFocus()

    def _activated(self, item: QListWidgetItem) -> None:
        row = self.list.row(item)
        if item.flags() & Qt.ItemIsEnabled:
            self.chosen.emit(row)
