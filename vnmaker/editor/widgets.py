"""Small reusable widgets: flow layout, segmented control, chips, cards."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


def fit_combo(box: QComboBox) -> QComboBox:
    """A dropdown that never widens its row: a long file name shrinks to an elided name instead."""
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(8)
    box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    return box


class FlowLayout(QLayout):
    """Lays widgets out left to right and wraps to a new row when full."""

    def __init__(self, parent=None, spacing: int = 8):
        super().__init__(parent)
        self._items = []
        self._space = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._layout(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _layout(self, rect: QRect, apply: bool) -> int:
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, row_h = area.x(), area.y(), 0
        for item in self._items:
            if item.widget() is not None and item.widget().isHidden():
                continue
            hint = item.sizeHint()
            if x + hint.width() > area.right() + 1 and row_h > 0:
                x = area.x()
                y += row_h + self._space
                row_h = 0
            if apply:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._space
            row_h = max(row_h, hint.height())
        return y + row_h - rect.y() + m.bottom()


def chip(text: str, icon=None, checkable: bool = False, tooltip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setProperty("chip", True)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    if icon is not None:
        b.setIcon(icon)
    if tooltip:
        b.setToolTip(tooltip)
    return b


def ghost_button(text: str = "", icon=None, tooltip: str = "", danger: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("ghost", True)
    if danger:
        b.setProperty("danger", True)
    b.setCursor(Qt.PointingHandCursor)
    if icon is not None:
        b.setIcon(icon)
    if tooltip:
        b.setToolTip(tooltip)
        b.setAccessibleName(tooltip)
    return b


class Segmented(QWidget):
    """A row of mutually exclusive buttons. ``changed`` carries the chosen key."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, (key, label) in enumerate(options):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            pos = "only" if len(options) == 1 else "first" if i == 0 else "last" if i == len(options) - 1 else "mid"
            b.setProperty("segment", pos)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self._group.addButton(b)
            self._buttons[key] = b
            lay.addWidget(b)

    def set_current(self, key: str | None) -> None:
        """Select ``key`` without emitting; no button is checked for unknown keys."""
        self._group.setExclusive(False)
        for k, b in self._buttons.items():
            b.setChecked(k == key)
        self._group.setExclusive(True)

    def current(self) -> str | None:
        for k, b in self._buttons.items():
            if b.isChecked():
                return k
        return None

    def button(self, key: str) -> QPushButton:
        return self._buttons[key]


class Card(QFrame):
    """A rounded container with a vertical layout."""

    def __init__(self, parent=None, margins=(14, 12, 14, 12), spacing=8):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)
