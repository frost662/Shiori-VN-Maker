"""Draw a layered sprite (see vnmaker/layers.py) into one picture.

Rules follow Photoshop where it matters for expressions:
- each layer or group has an opacity and a blend mode;
- a run of "clipped" layers is drawn only where the layer below them (the base) is
  opaque, so a shadow or blush clipped to a face stays inside the face;
- a group with opacity or a blend mode is flattened first, then placed; a plain
  group is drawn straight into its parent;
- solid colour fills and inverts are drawn over everything below them.
Blend modes Qt cannot draw (hue, saturation, colour, luminosity and a few others)
are drawn as Normal.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .layers import Node, Sheet, effective

BLEND_MODES = {
    "normal": QPainter.CompositionMode.CompositionMode_SourceOver,
    "multiply": QPainter.CompositionMode.CompositionMode_Multiply,
    "screen": QPainter.CompositionMode.CompositionMode_Screen,
    "overlay": QPainter.CompositionMode.CompositionMode_Overlay,
    "darken": QPainter.CompositionMode.CompositionMode_Darken,
    "lighten": QPainter.CompositionMode.CompositionMode_Lighten,
    "color-dodge": QPainter.CompositionMode.CompositionMode_ColorDodge,
    "color-burn": QPainter.CompositionMode.CompositionMode_ColorBurn,
    "hard-light": QPainter.CompositionMode.CompositionMode_HardLight,
    "soft-light": QPainter.CompositionMode.CompositionMode_SoftLight,
    "difference": QPainter.CompositionMode.CompositionMode_Difference,
    "exclusion": QPainter.CompositionMode.CompositionMode_Exclusion,
    "plus": QPainter.CompositionMode.CompositionMode_Plus,
}


def blank(width: int, height: int) -> QImage:
    image = QImage(max(1, width), max(1, height), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    return image


class Composer:
    def __init__(self, sheet: Sheet, folder: Path, on: dict[str, bool]):
        self.sheet = sheet
        self.folder = Path(folder)
        self.on = on
        self._files: dict[str, QImage] = {}

    # -- drawing a list of nodes -----------------------------------------------
    def draw_nodes(self, target: QImage, nodes: list[Node]) -> None:
        i = 0
        while i < len(nodes):
            base = nodes[i]
            j = i + 1
            while j < len(nodes) and nodes[j].clip:
                j += 1
            if j > i + 1 and base.kind in ("layer", "group", "fill"):
                self.draw_clipped(target, base, nodes[i + 1 : j])
            else:
                self.draw_plain(target, base)
            i = j

    def draw_plain(self, target: QImage, node: Node) -> None:
        if not self.on.get(node.key, False):
            return
        if node.kind == "invert":
            inverted = target.convertToFormat(QImage.Format.Format_ARGB32)
            inverted.invertPixels(QImage.InvertMode.InvertRgb)
            self.composite(target, inverted, node.opacity, "normal")
        elif node.kind == "layer":
            image = self.load(node.file)
            if image is None:
                return
            painter = QPainter(target)
            painter.setOpacity(node.opacity)
            painter.setCompositionMode(BLEND_MODES.get(node.blend, BLEND_MODES["normal"]))
            painter.drawImage(node.x, node.y, image)
            painter.end()
        elif node.kind == "group" and node.opacity >= 1.0 and node.blend == "normal":
            self.draw_nodes(target, node.children)  # plain group: no separate picture needed
        else:
            part = blank(self.sheet.width, self.sheet.height)
            self.draw_content(part, node)
            self.composite(target, part, node.opacity, node.blend)

    def draw_clipped(self, target: QImage, base: Node, clips: list[Node]) -> None:
        """The base, then each clipped layer masked by the base's own alpha."""
        if not self.on.get(base.key, False):
            return
        base_image = blank(self.sheet.width, self.sheet.height)
        self.draw_content(base_image, base)
        self.composite(target, base_image, base.opacity, base.blend)
        for clip in clips:
            if not self.on.get(clip.key, False) or clip.kind == "invert":
                continue
            part = blank(self.sheet.width, self.sheet.height)
            self.draw_content(part, clip)
            mask = QPainter(part)
            mask.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            mask.drawImage(0, 0, base_image)
            mask.end()
            self.composite(target, part, clip.opacity, clip.blend)

    # -- helpers ----------------------------------------------------------------
    def draw_content(self, target: QImage, node: Node) -> None:
        """A node's own pixels at full strength, without its opacity or blend mode."""
        if node.kind == "layer":
            image = self.load(node.file)
            if image is not None:
                painter = QPainter(target)
                painter.drawImage(node.x, node.y, image)
                painter.end()
        elif node.kind == "group":
            self.draw_nodes(target, node.children)
        elif node.kind == "fill":
            painter = QPainter(target)
            painter.fillRect(0, 0, target.width(), target.height(), QColor(node.color or "#000000"))
            painter.end()

    def composite(self, target: QImage, part: QImage, opacity: float, blend: str) -> None:
        painter = QPainter(target)
        painter.setOpacity(max(0.0, min(1.0, opacity)))
        painter.setCompositionMode(BLEND_MODES.get(blend, BLEND_MODES["normal"]))
        painter.drawImage(0, 0, part)
        painter.end()

    def load(self, file: str) -> QImage | None:
        if file not in self._files:
            image = QImage(str(self.folder / file))
            self._files[file] = None if image.isNull() else image
        return self._files[file]


def compose(sheet: Sheet, folder: Path, overrides: dict[str, bool] | None) -> QImage:
    """The whole sprite with the chosen layers on (``overrides``: key -> on or off)."""
    composer = Composer(sheet, folder, effective(sheet, overrides))
    out = blank(sheet.width, sheet.height)
    composer.draw_nodes(out, sheet.nodes)
    return out
