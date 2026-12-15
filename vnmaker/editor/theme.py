"""Design tokens and the application stylesheet for the editor.

Every colour used anywhere in the editor comes from here, so the look can be
changed in one place. Widgets pick up styles through object names and
properties (for example ``setProperty("primary", True)``).
"""
from __future__ import annotations

from string import Template

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication


class T:
    """Colour tokens (dark theme)."""

    bg = "#12131a"  # window background
    panel = "#1a1c27"  # side panels and cards-on-background
    surface = "#222536"  # inputs, cards inside panels
    surface_hi = "#2c3046"  # hover
    border = "#31354d"
    text = "#e8eaf2"
    dim = "#a0a6bf"
    faint = "#666d8a"
    accent = "#7c9cff"
    accent_hi = "#9db4ff"
    accent_dim = "#27346b"  # selected rows
    on_accent = "#0b1124"
    ok = "#4ade80"
    warn = "#fbbf24"
    bad = "#f87171"
    letterbox = "#0d0e14"


# One colour per kind of step, used for badges and the step list.
CATEGORY = {
    "say": "#7c9cff",
    "effect": "#f472b6",
    "choice": "#fbbf24",
    "bg": "#2dd4bf",
    "show": "#4ade80",
    "hide": "#94a3b8",
    "set": "#a78bfa",
    "if": "#c084fc",
    "jump": "#818cf8",
    "music": "#f472b6",
    "sfx": "#fb7185",
    "voice": "#38bdf8",
    "end": "#94a3b8",
}

FONT_FAMILIES = ["Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Arial"]

_QSS = Template(
    """
QWidget { color: $text; font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif; font-size: 13px; }
QMainWindow, QDialog, QMessageBox, QWidget#root { background: $bg; }
QLabel { background: transparent; }
QLabel#h1 { font-size: 21px; font-weight: 700; }
QLabel#h2 { font-size: 15px; font-weight: 600; }
QLabel#dim { color: $dim; }
QLabel#faint { color: $faint; font-size: 12px; }
QLabel#fieldLabel { color: $dim; font-size: 12px; font-weight: 600; }
QLabel#sectionTitle { color: $faint; font-size: 11px; font-weight: 700; }

QFrame#panel, QWidget#panel { background: $panel; border-radius: 14px; }
QFrame#rail { background: $panel; border-radius: 14px; }
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 10px; }
QFrame#stageFrame { background: $letterbox; border-radius: 12px; }

/* Toolbar */
QToolBar { background: $panel; border: none; border-bottom: 1px solid $border; spacing: 4px; padding: 6px 12px; }
QToolBar QToolButton { background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 6px 10px; }
QToolBar QToolButton:hover { background: $surface_hi; }
QToolBar QToolButton:pressed { background: $accent_dim; }
QToolBar QToolButton:disabled { color: $faint; }
QToolBar::separator { background: $border; width: 1px; margin: 6px 8px; }
QLabel#brand { font-size: 15px; font-weight: 800; padding: 0 6px; }
QLabel#storyTitle { font-size: 14px; font-weight: 600; padding: 0 8px; color: $dim; }

QToolButton[primary="true"] { background: $accent; color: $on_accent; font-weight: 700; border: none; border-radius: 9px; padding: 7px 16px; }
QToolButton[primary="true"]:hover { background: $accent_hi; }
QToolButton[primary="true"]::menu-button { border: none; width: 18px; }
QToolButton[health] { border-radius: 14px; padding: 5px 12px; font-weight: 600; border: 1px solid $border; }
QToolButton[health="ok"] { color: $ok; }
QToolButton[health="warn"] { color: $warn; }
QToolButton[health="bad"] { color: $bad; border-color: $bad; }
QToolBar QToolButton[health]:hover { background: $surface_hi; }

/* Navigation rail */
QToolButton#navButton { background: transparent; border: none; border-radius: 11px; padding: 9px 2px; color: $dim; font-size: 11px; font-weight: 600; }
QToolButton#navButton:hover { background: $surface; color: $text; }
QToolButton#navButton:checked { background: $accent_dim; color: $text; }

/* Buttons */
QPushButton { background: $surface; border: 1px solid $border; border-radius: 8px; padding: 6px 13px; }
QPushButton:hover { background: $surface_hi; }
QPushButton:pressed { background: $accent_dim; }
QPushButton:disabled { color: $faint; background: $panel; }
QPushButton[accent="true"] { background: $accent; color: $on_accent; border: none; font-weight: 700; }
QPushButton[accent="true"]:hover { background: $accent_hi; }
QPushButton[ghost="true"] { background: transparent; border: 1px solid transparent; color: $dim; padding: 5px 9px; }
QPushButton[ghost="true"]:hover { background: $surface; color: $text; }
QPushButton[danger="true"] { color: $bad; }
QPushButton[chip="true"] { border-radius: 15px; padding: 6px 13px; background: $surface; }
QPushButton::menu-indicator { image: none; width: 0; }
QPushButton[chip="true"]:hover { background: $surface_hi; border-color: $accent; }
QPushButton[chip="true"]:checked { background: $accent_dim; border-color: $accent; color: $text; font-weight: 600; }
QPushButton[segment] { border-radius: 0; padding: 6px 10px; margin-left: -1px; }
QPushButton[segment="first"] { border-top-left-radius: 8px; border-bottom-left-radius: 8px; margin-left: 0; }
QPushButton[segment="last"] { border-top-right-radius: 8px; border-bottom-right-radius: 8px; }
QPushButton[segment="only"] { border-radius: 8px; margin-left: 0; }
QPushButton[segment]:checked { background: $accent_dim; border-color: $accent; color: $text; font-weight: 600; }
QToolButton[tile="true"] { background: $surface; border: 1px solid $border; border-radius: 10px; padding: 6px; color: $dim; }
QToolButton[tile="true"]:hover { border-color: $accent; color: $text; }
QToolButton[tile="true"]:checked { background: $accent_dim; border-color: $accent; color: $text; }

/* Inputs */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox { background: $surface; border: 1px solid $border; border-radius: 8px; padding: 6px 9px; selection-background-color: $accent; selection-color: $on_accent; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus { border-color: $accent; }
QComboBox { background: $surface; border: 1px solid $border; border-radius: 8px; padding: 6px 10px; }
QComboBox:hover { border-color: $accent; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView { background: $panel; border: 1px solid $border; border-radius: 8px; selection-background-color: $accent_dim; selection-color: $text; outline: 0; padding: 4px; }
QCheckBox { spacing: 9px; background: transparent; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid $border; background: $surface; }
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QSlider::groove:horizontal { height: 4px; background: $border; border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal { background: $text; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }

/* Lists and tables */
QListWidget, QListView { background: transparent; border: none; outline: 0; }
QListWidget::item { border-radius: 8px; padding: 6px; }
QListWidget::item:hover { background: $surface; }
QListWidget::item:selected { background: $accent_dim; color: $text; }
QTableWidget { background: $surface; border: 1px solid $border; border-radius: 10px; gridline-color: transparent; selection-background-color: $accent_dim; outline: 0; }
QTableWidget::item { padding: 6px; border: none; }
QTableWidget::item:selected { background: $accent_dim; color: $text; }
QHeaderView::section { background: $panel; color: $dim; border: none; border-bottom: 1px solid $border; padding: 7px; font-weight: 600; }
QTableCornerButton::section { background: $panel; border: none; }

/* Scrolling and splitters */
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 4px; min-height: 36px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: $faint; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border; border-radius: 4px; min-width: 36px; margin: 2px 0; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 10px; }
QSplitter::handle:vertical { height: 10px; }

/* Menus, status bar, tooltips */
QMenuBar { background: $panel; padding: 2px 8px; }
QMenuBar::item { padding: 5px 10px; border-radius: 6px; background: transparent; }
QMenuBar::item:selected { background: $surface_hi; }
QMenu { background: $panel; border: 1px solid $border; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 12px; border-radius: 6px; }
QMenu::item:selected { background: $accent_dim; }
QMenu::item:disabled { color: $faint; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }
QStatusBar { background: $panel; color: $dim; border-top: 1px solid $border; }
QStatusBar::item { border: none; }
QToolTip { background: $surface_hi; color: $text; border: 1px solid $border; padding: 5px 9px; border-radius: 6px; }
QProgressBar { background: $surface; border: none; border-radius: 4px; }
"""
)


def stylesheet() -> str:
    tokens = {k: v for k, v in vars(T).items() if not k.startswith("_")}
    return _QSS.substitute(tokens)


def apply_theme(app: QApplication) -> None:
    """Dark Fusion palette (for native dialogs) plus the stylesheet and font."""
    app.setStyle("Fusion")
    p = QPalette()
    for role, value in (
        (QPalette.Window, T.bg),
        (QPalette.WindowText, T.text),
        (QPalette.Base, T.surface),
        (QPalette.AlternateBase, T.panel),
        (QPalette.Text, T.text),
        (QPalette.Button, T.surface),
        (QPalette.ButtonText, T.text),
        (QPalette.ToolTipBase, T.surface_hi),
        (QPalette.ToolTipText, T.text),
        (QPalette.Highlight, T.accent),
        (QPalette.HighlightedText, T.on_accent),
        (QPalette.PlaceholderText, T.faint),
    ):
        p.setColor(role, QColor(value))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(T.faint))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(T.faint))
    app.setPalette(p)
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(stylesheet())


# ---------------------------------------------------------------- light and dark
# The dark values above are the default. Both sets are kept so the editor can switch;
# the contrast of each set is checked in tests/test_theme.py.
_DARK_TOKENS = {k: v for k, v in vars(T).items() if not k.startswith("_")}
_DARK_CATEGORY = dict(CATEGORY)
_LIGHT_TOKENS = {
    "bg": "#eef1f7",
    "panel": "#ffffff",
    "surface": "#f4f6fb",
    "surface_hi": "#e4e9f3",
    "border": "#cfd5e3",
    "text": "#1b2033",
    "dim": "#4d5670",
    "faint": "#5d6479",
    "accent": "#3f63d8",
    "accent_hi": "#2f52c4",
    "accent_dim": "#dde5ff",
    "on_accent": "#ffffff",
    "ok": "#15803d",
    "warn": "#a35a00",
    "bad": "#c53030",
    "letterbox": "#dfe3ec",
}
_LIGHT_CATEGORY = {
    "say": "#3f63d8",
    "effect": "#b8307c",
    "choice": "#a35a00",
    "bg": "#0f8a7a",
    "show": "#15803d",
    "hide": "#5b6478",
    "set": "#6d4fd6",
    "if": "#8b3fc4",
    "jump": "#4f46c7",
    "music": "#b8307c",
    "sfx": "#c4333f",
    "voice": "#0369a1",
    "end": "#5b6478",
}
THEMES = ("dark", "light")
_current_theme = "dark"


def set_theme(name: str) -> None:
    """Switch the colour tokens. Call before the editor's windows are built."""
    global _current_theme
    light = name == "light"
    for key, value in (_LIGHT_TOKENS if light else _DARK_TOKENS).items():
        setattr(T, key, value)
    CATEGORY.clear()
    CATEGORY.update(_LIGHT_CATEGORY if light else _DARK_CATEGORY)
    _current_theme = "light" if light else "dark"


def current_theme() -> str:
    return _current_theme


def saved_theme() -> str:
    """The colours chosen last time, from the same settings as the story list. Dark if unknown."""
    try:
        value = QSettings("VNMaker", "Editor").value("theme", "dark")
    except Exception:  # settings unavailable: keep the default
        return "dark"
    return "light" if value == "light" else "dark"


def save_theme(name: str) -> None:
    try:
        QSettings("VNMaker", "Editor").setValue("theme", name)
    except Exception:  # not saved this time; the editor still works
        pass
