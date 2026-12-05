"""The in-game config screen, built from the story's settings list (see ui_config).

It opens inside the game window. Layout follows the usual visual-novel config
screen: a grid of cards, one per option. Choices and on/off toggles are rows of
buttons, numbers are sliders with a label at each end, and a sample window at
the bottom shows the effect of the window opacity straight away. Every change
is passed to ``on_change`` at once, so the story shows it while the screen is open.
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .overlay import OverlayPanel

TOGGLE_OPTIONS = [{"value": True, "label": "Enabled"}, {"value": False, "label": "Disabled"}]


def _rgba(hex_value: str, alpha: float) -> str:
    color = QColor(hex_value)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {round(alpha * 255)})"


def _stylesheet(look: dict[str, Any]) -> str:
    family = look.get("font_family") or ""
    font = f'font-family: "{family}";' if family else ""
    accent = look["accent"]
    border_w = look["border_width"]
    radius = look["radius"]
    return f"""
    #overlayPanel {{ background: {look["background"]}; {font} }}
    QLabel#title {{ color: {look["title_color"]}; font-size: {look["title_size"]}px; font-weight: bold; }}
    QFrame#card {{
        background: {_rgba(look["card_color"], look["card_opacity"])};
        border: {border_w}px solid {look["border_color"]}; border-radius: {radius}px;
    }}
    QLabel#header {{ color: {look["heading_color"]}; font-weight: bold; font-size: {look["text_size"] - 1}px; }}
    QLabel#end {{ color: {look["text_color"]}; font-size: {max(8, look["text_size"] - 3)}px; }}
    QPushButton#pill {{
        background: {look["pill_color"]}; color: {look["text_color"]};
        border: 2px solid {accent}; border-radius: {max(0, radius - 2)}px;
        padding: 6px 12px; font-weight: bold; font-size: {look["text_size"]}px;
    }}
    QPushButton#pill:hover {{ background: {_rgba(look["selected_color"], 0.18)}; }}
    QPushButton#pill:checked {{ background: {look["selected_color"]}; color: #ffffff; }}
    /* Return uses the same look as the other buttons, so it is readable on the story's own colours */
    QPushButton#action, QPushButton#overlayButton {{
        background: {look["pill_color"]}; color: {look["text_color"]};
        border: 2px solid {accent}; border-radius: {max(0, radius - 2)}px;
        padding: 8px 18px; font-weight: bold; font-size: {look["text_size"]}px;
    }}
    QPushButton#action:hover, QPushButton#overlayButton:hover {{ background: {_rgba(look["selected_color"], 0.18)}; }}
    QSlider::groove:horizontal {{ height: 6px; background: {_rgba(accent, 0.25)}; border-radius: 3px; }}
    QSlider::handle:horizontal {{
        background: {accent}; width: 16px; margin: -6px 0; border-radius: 8px;
    }}
    QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 3px; }}
    QFrame#sample {{ background: #14141c; border-radius: 8px; }}
    QLabel#sample_text {{ color: #ffffff; font-size: {look["text_size"] + 2}px; }}
    QLabel#sample_name {{ color: #ffd9e3; font-weight: bold; font-size: {look["text_size"] + 1}px; }}
    """


class ConfigScreen(OverlayPanel):
    """One card per option. Changes apply at once; leaving the screen keeps them."""

    def __init__(
        self,
        parent,
        defs: list[dict[str, Any]],
        values: dict[str, Any],
        style: dict[str, Any],
        on_change: Callable[[dict[str, Any]], None] | None = None,
    ):
        super().__init__(style.get("title", "Config").upper(), stylesheet=_stylesheet(style), parent=parent)
        self.heading.setObjectName("title")
        self.defs = defs
        self.on_change = on_change
        self._values: dict[str, Any] = dict(values)
        self._setters: dict[str, Callable[[Any], None]] = {}

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(14)
        for index, d in enumerate(defs):
            grid.addWidget(self._card(d), index // 2, index % 2)
        if not defs:
            grid.addWidget(QLabel("This story has no options to change."), 0, 0, 1, 2)

        restore = QPushButton("Restore default")
        restore.setObjectName("action")
        restore.setCursor(Qt.PointingHandCursor)
        restore.clicked.connect(self._restore_defaults)
        self.footer.insertWidget(0, restore)

        self.body.addLayout(grid, 1)
        self.body.addWidget(self._sample_window())
        self._refresh_sample()

    # ------------------------------------------------------------- building
    def _card(self, d: dict[str, Any]) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        box = QVBoxLayout(card)
        header = QLabel(d["label"].upper())
        header.setObjectName("header")
        box.addWidget(header)
        box.addWidget(self._slider(d) if d["kind"] == "slider" else self._pills(d))
        return card

    def _pills(self, d: dict[str, Any]) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        group = QButtonGroup(holder)
        group.setExclusive(True)
        options = TOGGLE_OPTIONS if d["kind"] == "toggle" else d["options"]
        buttons: list[tuple[QPushButton, Any]] = []
        for option in options:
            button = QPushButton(option["label"].upper())
            button.setObjectName("pill")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            group.addButton(button)
            row.addWidget(button, 1)
            buttons.append((button, option["value"]))
            button.clicked.connect(
                lambda _checked=False, v=option["value"], sid=d["id"]: self._set(sid, v)
            )

        def show(value: Any) -> None:
            for button, option_value in buttons:
                button.setChecked(option_value == value)

        self._setters[d["id"]] = show
        show(self._values.get(d["id"], d["default"]))
        return holder

    def _slider(self, d: dict[str, Any]) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(int(d["min"]), int(d["max"]))
        step = max(1, int(d["step"]))
        slider.setSingleStep(step)
        slider.setPageStep(step)
        slider.valueChanged.connect(lambda v, sid=d["id"]: self._set(sid, v))
        left = QLabel(d.get("left", ""))
        left.setObjectName("end")
        right = QLabel(d.get("right", ""))
        right.setObjectName("end")
        row.addWidget(left)
        row.addWidget(slider, 1)
        row.addWidget(right)

        def show(value: Any) -> None:
            slider.blockSignals(True)
            slider.setValue(int(value))
            slider.blockSignals(False)

        self._setters[d["id"]] = show
        show(self._values.get(d["id"], d["default"]))
        return holder

    def _sample_window(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("sample")
        box = QVBoxLayout(frame)
        name = QLabel("Sample")
        name.setObjectName("sample_name")
        line = QLabel("This is how the dialogue window looks with these settings.")
        line.setObjectName("sample_text")
        line.setWordWrap(True)
        box.addWidget(name)
        box.addWidget(line)
        self._sample_effect = QGraphicsOpacityEffect(frame)
        frame.setGraphicsEffect(self._sample_effect)
        return frame

    # -------------------------------------------------------------- behaviour
    def _set(self, sid: str, value: Any) -> None:
        if self._values.get(sid) == value:
            return
        self._values[sid] = value
        self._refresh_sample()
        if self.on_change:
            self.on_change(self.values())

    def _refresh_sample(self) -> None:
        opacity = self._values.get("window_opacity", 100)
        self._sample_effect.setOpacity(max(0.3, min(1.0, float(opacity) / 100)))

    def _restore_defaults(self) -> None:
        for d in self.defs:
            self._values[d["id"]] = d["default"]
            setter = self._setters.get(d["id"])
            if setter:
                setter(d["default"])
        self._refresh_sample()
        if self.on_change:
            self.on_change(self.values())

    def values(self) -> dict[str, Any]:
        return dict(self._values)
