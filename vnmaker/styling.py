"""Drawing the styled title screen and its text, shared by the player and the editor preview.

Custom fonts are font files in ``assets/`` (.ttf or .otf). Each is registered
with the system once and looked up by its path.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QPainter, QPainterPath, QPen

from .render import Renderer
from .ui_config import FONT_EXTS

_families: dict[str, str] = {}  # font file (full path) -> family name, filled as files are loaded


def register_fonts(project) -> dict[str, str]:
    """Map each font file in the story's assets to the family name it provides.

    Files that cannot be read are left out, so the default font is used instead.
    """
    found: dict[str, str] = {}
    base = project.root / "assets"
    if not base.is_dir():
        return found
    for path in sorted(base.rglob("*")):
        if not (path.is_file() and path.suffix.lower() in FONT_EXTS):
            continue
        key = str(path.resolve())
        if key not in _families:
            ids = QFontDatabase.addApplicationFont(key)
            names = QFontDatabase.applicationFontFamilies(ids) if ids >= 0 else []
            _families[key] = names[0] if names else ""
        family = _families[key]
        if family:
            found[path.relative_to(project.root).as_posix()] = family
    return found


def family_for(fonts: dict[str, str], rel: str) -> str:
    """The family to use for a style's font file, or empty for the default font."""
    return fonts.get(rel, "") if rel else ""


def make_font(style: dict[str, Any], family: str) -> QFont:
    font = QFont()
    if family:
        font.setFamily(family)
    font.setPixelSize(max(6, int(style["size"])))
    font.setBold(bool(style["bold"]))
    font.setItalic(bool(style["italic"]))
    return font


def _wrap(text: str, metrics: QFontMetrics, width: float) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split(" "):
            trial = word if not current else f"{current} {word}"
            if metrics.horizontalAdvance(trial) <= width or not current:
                current = trial
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def draw_text(p: QPainter, rect: QRectF, text: str, style: dict[str, Any], family: str = "") -> None:
    """Draw text inside ``rect`` with the style's font, colour, outline, shadow and opacity."""
    font = make_font(style, family)
    metrics = QFontMetrics(font)
    lines = _wrap(text, metrics, rect.width())
    line_h = metrics.lineSpacing()
    top = rect.top() + (rect.height() - line_h * len(lines)) / 2

    path = QPainterPath()
    for i, line in enumerate(lines):
        width = metrics.horizontalAdvance(line)
        if style["align"] == "left":
            x = rect.left()
        elif style["align"] == "right":
            x = rect.right() - width
        else:
            x = rect.left() + (rect.width() - width) / 2
        path.addText(QPointF(x, top + i * line_h + metrics.ascent()), font, line)

    p.save()
    p.setOpacity(p.opacity() * float(style["opacity"]))
    offset = int(style["shadow_offset"])
    if offset > 0:
        p.fillPath(path.translated(offset, offset), QColor(style["shadow_color"]))
    if style["stroke_width"] > 0:
        pen = QPen(QColor(style["stroke_color"]), style["stroke_width"], Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.strokePath(path, pen)
    p.fillPath(path, QColor(style["color"]))
    p.restore()


def draw_box(p: QPainter, rect: QRectF, box: dict[str, Any], hovered: bool) -> None:
    """The rounded box behind a button, with its fill and border opacity."""
    path = QPainterPath()
    path.addRoundedRect(rect, box["radius"], box["radius"])
    fill = QColor(box["hover_fill"] if hovered else box["fill"])
    fill.setAlphaF(float(box["fill_opacity"]))
    p.fillPath(path, fill)
    if box["border_width"] > 0:
        border = QColor(box["border"])
        border.setAlphaF(float(box["border_opacity"]))
        p.strokePath(path, QPen(border, box["border_width"]))


def paint_title_screen(
    p: QPainter,
    renderer: Renderer,
    cfg: dict[str, Any],
    fonts: dict[str, str],
    title_rect: QRectF | None,
    title_text: str,
    buttons: list[tuple[QRectF, str]],
    hover: int,
) -> None:
    """The whole title screen: background, story title and the buttons."""
    style = cfg["style"]
    renderer.paint_background(p, cfg["background"])
    if title_rect is not None:
        draw_text(p, title_rect, title_text, style["title"], family_for(fonts, style["title"]["font"]))
    button_font = family_for(fonts, style["button_text"]["font"])
    for index, (rect, label) in enumerate(buttons):
        hovered = index == hover
        draw_box(p, rect, style["button_box"], hovered)
        text_style = dict(style["button_text"])
        if hovered:
            text_style["color"] = style["button_text"]["hover_color"]
        draw_text(p, rect.adjusted(14, 0, -14, 0), label, text_style, button_font)
