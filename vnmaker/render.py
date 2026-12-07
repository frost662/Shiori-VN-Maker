"""Drawing code shared by the player and the editor's stage preview.

All coordinates are logical (the project's resolution, 1280x720 by default);
the caller is responsible for scaling the painter to fit its widget.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from . import layers as layered
from .compose import compose as compose_sheet
from .compose import smooth_scale
from .engine import ChoiceEvent, SayEvent
from .model import POSITIONS, Project
from .textbox import clean_textbox


def stage_x(pos) -> float:
    """Fraction of the screen width for a named or numeric position."""
    if isinstance(pos, (int, float)):
        return float(pos)
    return POSITIONS.get(pos, 0.5)


class Renderer:
    def __init__(self, project: Project):
        self.project = project
        self.W, self.H = project.width, project.height
        self._pix_cache: dict[str, QPixmap | None] = {}
        self._bg_cache: dict[str, QPixmap] = {}
        self._sprite_cache: dict[object, QPixmap] = {}
        self._sheet_cache: dict[str, layered.Sheet | None] = {}
        self._wrap_cache: dict[tuple[str, int], list[str]] = {}

        self.text_font = QFont()
        self.text_font.setPixelSize(30)
        self.name_font = QFont()
        self.name_font.setPixelSize(28)
        self.name_font.setBold(True)
        self.title_font = QFont()
        self.title_font.setPixelSize(76)
        self.title_font.setBold(True)
        self.small_font = QFont()
        self.small_font.setPixelSize(22)

    # ----------------------------------------------------------------- assets
    def clear_cache(self) -> None:
        self._pix_cache.clear()
        self._bg_cache.clear()
        self._sprite_cache.clear()
        self._sheet_cache.clear()

    def pix(self, rel: str) -> QPixmap | None:
        if rel not in self._pix_cache:
            path = self.project.asset_path(rel)
            pix = QPixmap(str(path)) if path.is_file() else QPixmap()
            self._pix_cache[rel] = None if pix.isNull() else pix
        return self._pix_cache[rel]

    def background_pix(self, rel: str) -> QPixmap | None:
        pix = self.pix(rel)
        if pix is None:
            return None
        if rel not in self._bg_cache:
            cover = max(self.W / pix.width(), self.H / pix.height())  # fill the screen, keep the shape
            scaled = smooth_scale(pix.toImage(), round(pix.width() * cover), round(pix.height() * cover))
            x = (scaled.width() - self.W) // 2
            y = (scaled.height() - self.H) // 2
            self._bg_cache[rel] = QPixmap.fromImage(scaled.copy(x, y, self.W, self.H))
        return self._bg_cache[rel]

    def sheet(self, rel: str) -> layered.Sheet | None:
        """The layer manifest a layered sprite points at (None when missing or broken)."""
        if rel not in self._sheet_cache:
            path = self.project.asset_path(rel)
            try:
                self._sheet_cache[rel] = layered.load_sheet(path)
            except (OSError, ValueError, KeyError, TypeError):
                self._sheet_cache[rel] = None
        return self._sheet_cache[rel]

    def fit(self, width: int, height: int) -> float:
        """How much a picture of this size is shrunk (or grown) to fit the stage."""
        return min(self.H * 0.92 / height, self.W * 0.42 / width)

    def sprite_pix(self, rel: str, overrides: dict[str, bool] | None = None, size: float = 1.0) -> QPixmap | None:
        """The picture for a sprite, sized to fit the stage and then multiplied by ``size``.

        ``rel`` is a picture, or a layer manifest; for a manifest ``overrides`` says which
        layers are on (name -> bool). The picture is resampled from its source once, to its
        final size, so a Size above 100% stays sharp instead of being enlarged from a copy.
        """
        if layered.is_layered(rel):
            sheet = self.sheet(rel)
            if sheet is None:
                return None
            ratio = self.fit(sheet.width, sheet.height) * size
            shown = frozenset(k for k, v in layered.effective(sheet, overrides).items() if v)
            key: object = (rel, shown, round(ratio, 4))
            if key not in self._sprite_cache:  # drawn at the size it is shown, never at full PSD size
                folder = self.project.asset_path(rel).parent
                self._sprite_cache[key] = QPixmap.fromImage(compose_sheet(sheet, folder, overrides, ratio))
            return self._sprite_cache[key]
        base = self.pix(rel)
        if base is None:
            return None
        ratio = self.fit(base.width(), base.height()) * size
        key = (rel, round(ratio, 4))
        if key not in self._sprite_cache:
            fitted = smooth_scale(base.toImage(), round(base.width() * ratio), round(base.height() * ratio))
            self._sprite_cache[key] = QPixmap.fromImage(fitted)
        return self._sprite_cache[key]

    def wrap(self, text: str, width: int, font: QFont | None = None) -> list[str]:
        font = font or self.text_font
        key = (text, width, font.pixelSize(), font.family())
        if key in self._wrap_cache:
            return self._wrap_cache[key]
        fm = QFontMetrics(font)
        lines: list[str] = []
        for paragraph in text.split("\n"):
            current = ""
            for word in paragraph.split(" "):
                trial = word if not current else f"{current} {word}"
                if fm.horizontalAdvance(trial) <= width:
                    current = trial
                    continue
                if current:
                    lines.append(current)
                current = ""
                if fm.horizontalAdvance(word) <= width:
                    current = word
                    continue
                for ch in word:  # a single very long word, or text without spaces
                    if fm.horizontalAdvance(current + ch) > width and current:
                        lines.append(current)
                        current = ch
                    else:
                        current += ch
            lines.append(current)
        if len(self._wrap_cache) > 200:
            self._wrap_cache.clear()
        self._wrap_cache[key] = lines
        return lines

    # ------------------------------------------------------------- background
    def paint_background(self, p: QPainter, rel: str, opacity: float = 1.0) -> None:
        p.save()
        p.setOpacity(opacity)
        pix = self.background_pix(rel) if rel else None
        if pix is not None:
            p.drawPixmap(0, 0, pix)
        else:
            grad = QLinearGradient(0, 0, 0, self.H)
            grad.setColorAt(0, QColor(38, 34, 70))
            grad.setColorAt(1, QColor(14, 12, 28))
            p.fillRect(0, 0, self.W, self.H, grad)
            if rel:  # file is named but missing: say so instead of silently hiding it
                p.setPen(QColor(255, 255, 255, 90))
                p.setFont(self.small_font)
                p.drawText(QRectF(0, 20, self.W, 40), Qt.AlignCenter, f"missing background: {rel}")
        p.restore()

    # ---------------------------------------------------------------- sprites
    def sprite_rect(self, cid: str, entry, motion: tuple[float, float, float] = (0.0, 0.0, 1.0)) -> QRectF:
        """Where a stage entry is drawn, in logical coordinates (for hit-testing).

        ``motion`` is an effect's current (dx, dy, scale), see vnmaker/effects.py.
        The picture stands on a line set by its height lift and grows from its feet.
        """
        dx, dy, k = motion
        char = self.project.characters.get(cid)
        cx = (stage_x(entry.pos) + dx) * self.W
        bottom = self.H * (1.0 - entry.lift - dy)
        rel = char.sprites.get(entry.sprite, "") if char else ""
        pix = self.sprite_pix(rel, entry.layers, entry.scale) if rel else None
        if pix is not None:
            w, h = pix.width() * k, pix.height() * k
            return QRectF(cx - w / 2, bottom - h, w, h)
        w, h = self.W * 0.18 * entry.scale * k, self.H * 0.82 * entry.scale * k
        return QRectF(cx - w / 2, bottom - h, w, h)

    def paint_sprite(self, p: QPainter, cid: str, entry, alpha: float = 1.0,
                     motion: tuple[float, float, float] = (0.0, 0.0, 1.0)) -> None:
        char = self.project.characters.get(cid)
        rect = self.sprite_rect(cid, entry, motion)
        rel = char.sprites.get(entry.sprite, "") if char else ""
        pix = self.sprite_pix(rel, entry.layers, entry.scale) if rel else None
        p.save()
        p.setOpacity(alpha)
        if entry.flip:
            mid = round(rect.center().x())
            p.translate(mid, 0)
            p.scale(-1, 1)
            p.translate(-mid, 0)
        if pix is not None:
            unscaled = abs(rect.width() - pix.width()) < 0.5 and abs(rect.height() - pix.height()) < 0.5
            if unscaled:
                # whole-pixel placement: a fractional position makes Qt resample and blur the picture
                p.drawPixmap(round(rect.x()), round(rect.y()), pix)
            else:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawPixmap(rect, pix, QRectF(pix.rect()))
        else:  # placeholder so a missing image is obvious but never fatal
            color = QColor(char.color if char else "#888888")
            path = QPainterPath()
            path.addRoundedRect(rect, 40, 40)
            fill = QColor(color)
            fill.setAlpha(150)
            p.fillPath(path, fill)
            p.setPen(QColor(255, 255, 255, 220))
            p.setFont(self.small_font)
            p.drawText(
                rect.adjusted(6, 6, -6, -6),
                Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                f"{char.name if char else cid}\n[{entry.sprite}]",
            )
        p.restore()

    # ---------------------------------------------------------------- textbox
    def textbox_settings(self) -> dict:
        """The dialogue box settings the story uses (see vnmaker/textbox.py)."""
        return clean_textbox(self.project.ui.get("dialogue_box"))

    def paint_textbox(self, p: QPainter, ev: SayEvent, shown: float, blink: bool = True,
                      box_settings: dict | None = None) -> None:
        cfg = box_settings or self.textbox_settings()
        text_font = QFont(self.text_font)
        text_font.setPixelSize(int(cfg["text_size"]))
        name_font = QFont(self.name_font)
        name_font.setPixelSize(int(cfg["name_size"]))
        side, height = cfg["side"], cfg["height"]
        box = QRectF(side, self.H - cfg["bottom"] - height, self.W - 2 * side, height)
        radius = cfg["radius"]
        path = QPainterPath()
        path.addRoundedRect(box, radius, radius)
        fill = QColor(cfg["fill"])
        fill.setAlphaF(float(cfg["fill_opacity"]))
        p.fillPath(path, fill)
        if cfg["border_width"] > 0:
            border = QColor(cfg["border"])
            border.setAlphaF(float(cfg["border_opacity"]))
            p.setPen(QPen(border, cfg["border_width"]))
            p.drawPath(path)

        if ev.speaker:
            p.setFont(name_font)
            width = QFontMetrics(name_font).horizontalAdvance(ev.speaker) + 52
            tag = QRectF(box.left() + 28, box.top() - 26, width, 52)
            tag_path = QPainterPath()
            tag_path.addRoundedRect(tag, 14, 14)
            color = QColor(ev.color)
            p.fillPath(tag_path, color.darker(220))
            p.setPen(QPen(color, 3))
            p.drawPath(tag_path)
            p.setPen(QColor(255, 255, 255))
            p.drawText(tag, Qt.AlignCenter, ev.speaker)

        p.setFont(text_font)
        p.setPen(QColor(cfg["text_color"]))
        inset = cfg["inset"]
        inner = box.adjusted(inset, 36, -inset, -16)
        line_h = QFontMetrics(text_font).lineSpacing() + 4
        remaining = int(shown)
        y = inner.top()
        for line in self.wrap(ev.text, int(inner.width()), text_font):
            if remaining <= 0:
                break
            p.drawText(
                QRectF(inner.left(), y, inner.width(), line_h),
                Qt.AlignLeft | Qt.AlignVCenter,
                line[:remaining],
            )
            remaining -= len(line) + 1
            y += line_h
        if blink and shown >= len(ev.text) and int(time.monotonic() * 2) % 2 == 0:
            tx, ty = box.right() - 44, box.bottom() - 30
            tri = QPainterPath()
            tri.moveTo(tx - 10, ty - 7)
            tri.lineTo(tx + 10, ty - 7)
            tri.lineTo(tx, ty + 8)
            tri.closeSubpath()
            p.fillPath(tri, QColor(255, 255, 255, 220))

    # ---------------------------------------------------------------- buttons
    def choice_rects(self, count: int, has_prompt: bool) -> list[QRectF]:
        h, gap = 66, 20
        total = count * h + (count - 1) * gap
        top = (self.H - total) / 2 + (30 if has_prompt else 0)
        return [QRectF(self.W * 0.2, top + i * (h + gap), self.W * 0.6, h) for i in range(count)]

    def paint_buttons(self, p: QPainter, rects: list[QRectF], hover: int, labels: list[str]) -> None:
        p.setFont(self.name_font)
        for i, (rect, label) in enumerate(zip(rects, labels)):
            hovered = i == hover
            path = QPainterPath()
            path.addRoundedRect(rect, 16, 16)
            p.fillPath(path, QColor(255, 255, 255, 235) if hovered else QColor(20, 20, 44, 215))
            p.setPen(QPen(QColor(255, 255, 255, 190), 2))
            p.drawPath(path)
            p.setPen(QColor(20, 20, 44) if hovered else QColor(255, 255, 255))
            p.drawText(rect.adjusted(20, 0, -20, 0), Qt.AlignCenter | Qt.TextWordWrap, label)

    def paint_choice(self, p: QPainter, ev: ChoiceEvent, rects: list[QRectF], hover: int) -> None:
        p.fillRect(0, 0, self.W, self.H, QColor(0, 0, 0, 120))
        if ev.prompt:
            p.setPen(QColor(255, 255, 255))
            p.setFont(self.text_font)
            top = rects[0].top() - 70 if rects else self.H * 0.3
            p.drawText(
                QRectF(self.W * 0.15, top, self.W * 0.7, 60),
                Qt.AlignCenter | Qt.TextWordWrap,
                ev.prompt,
            )
        self.paint_buttons(p, rects, hover, [o.text for o in ev.options])
