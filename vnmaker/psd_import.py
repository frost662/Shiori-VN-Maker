"""Turn a Photoshop .psd into a layered sprite (see vnmaker/layers.py).

Used by the editor only. Needs the ``psd-tools`` package (listed in requirements.txt).
The layer tree is kept: groups, opacity, blend modes, clipping masks and layer masks
(baked into each layer's PNG). Invert and solid colour adjustment layers are kept too.
Other adjustment layers (curves, levels, hue/saturation, gradients, ...) cannot be
drawn yet, so they are left out and listed in ``ImportResult.skipped``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops

from .compose import compose
from .layers import MANIFEST, PREVIEW, Node, Sheet, save_sheet
from .model import ProjectError

# psd-tools blend mode name -> name in vnmaker/compose.py. Anything else becomes "normal".
BLEND_NAMES = {
    "PASS_THROUGH": "normal",
    "NORMAL": "normal",
    "MULTIPLY": "multiply",
    "SCREEN": "screen",
    "OVERLAY": "overlay",
    "DARKEN": "darken",
    "LIGHTEN": "lighten",
    "COLOR_DODGE": "color-dodge",
    "COLOR_BURN": "color-burn",
    "HARD_LIGHT": "hard-light",
    "SOFT_LIGHT": "soft-light",
    "DIFFERENCE": "difference",
    "EXCLUSION": "exclusion",
    "LINEAR_DODGE": "plus",
}


PREVIEW_SIZE = 1024  # longest side of the preview picture, in pixels


@dataclass
class ImportResult:
    manifest: Path
    skipped: list[str] = field(default_factory=list)  # adjustment layers that were left out


def _opacity(layer) -> float:
    return max(0.0, min(1.0, float(getattr(layer, "opacity", 255)) / 255.0))


def _blend(layer) -> str:
    name = getattr(getattr(layer, "blend_mode", None), "name", "NORMAL")
    return BLEND_NAMES.get(name, "normal")


def _apply_mask(layer, image: Image.Image) -> Image.Image:
    """Bake a layer mask into the layer's alpha (outside the mask, the mask's default colour)."""
    try:
        if not layer.has_mask():
            return image
        mask = layer.mask
        if mask.disabled:
            return image
        mask_image = mask.topil()
        if mask_image is None:
            return image
    except Exception:  # a mask this version cannot read is ignored rather than failing the import
        return image
    full = Image.new("L", image.size, int(getattr(mask, "background_color", 0) or 0))
    full.paste(mask_image.convert("L"), (int(mask.left) - int(layer.left), int(mask.top) - int(layer.top)))
    image.putalpha(ImageChops.multiply(image.getchannel("A"), full))
    return image


def _fill_color(layer) -> str:
    """The colour of a solid colour fill layer as "#rrggbb", or "" when it can't be read."""
    try:
        desc = layer.data

        def channel(key: bytes) -> int:
            value = desc.get(key)
            return max(0, min(255, round(float(getattr(value, "value", value)))))

        return "#%02x%02x%02x" % (channel(b"Rd  "), channel(b"Grn "), channel(b"Bl  "))
    except Exception:
        return ""


class _Builder:
    def __init__(self, folder: Path):
        self.folder = folder
        self.taken: set[str] = set()
        self.files = 0
        self.skipped: list[str] = []

    def unique(self, path: str) -> str:
        candidate, n = path, 2
        while candidate in self.taken:
            candidate = f"{path} ({n})"
            n += 1
        self.taken.add(candidate)
        return candidate

    def build(self, container, prefix: str = "") -> list[Node]:
        from psd_tools.api import adjustments as adj
        from psd_tools.api.layers import AdjustmentLayer, FillLayer

        nodes: list[Node] = []
        for layer in container:
            name = layer.name or "Layer"
            key = self.unique(prefix + name)
            common = {
                "visible": bool(layer.visible),
                "opacity": _opacity(layer),
                "blend": _blend(layer),
                "clip": bool(getattr(layer, "clipping", False)),
            }
            if layer.is_group():
                children = self.build(layer, key + " / ")
                if children:  # a group with no pictures in it has nothing to show
                    nodes.append(Node("group", key, name, children=children, **common))
                continue
            if isinstance(layer, adj.Invert):
                nodes.append(Node("invert", key, name, **common))
                continue
            if isinstance(layer, adj.SolidColorFill):
                color = _fill_color(layer)
                if color:
                    nodes.append(Node("fill", key, name, color=color, **common))
                else:
                    self.skipped.append(name)
                continue
            if isinstance(layer, (AdjustmentLayer, FillLayer)):
                self.skipped.append(name)
                continue
            image = layer.topil()
            if image is None:  # an empty layer
                continue
            image = _apply_mask(layer, image.convert("RGBA"))
            self.files += 1
            file = f"layer_{self.files:03d}.png"
            image.save(self.folder / file)
            nodes.append(Node("layer", key, name, file=file, x=int(layer.left), y=int(layer.top), **common))
        return nodes


def import_psd(source: Path, folder: Path) -> ImportResult:
    """Write the layers of ``source`` into ``folder``: PNGs, a preview and the manifest."""
    try:
        from psd_tools import PSDImage
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ProjectError("Adding .psd files needs the psd-tools package. Run: pip install psd-tools") from exc
    try:
        psd = PSDImage.open(str(source))
    except Exception as exc:  # psd-tools raises several types for broken files
        raise ProjectError(f"{Path(source).name} is not a readable .psd file: {exc}") from exc

    folder.mkdir(parents=True, exist_ok=True)
    builder = _Builder(folder)
    nodes = builder.build(psd)
    if builder.files == 0 and not any(node.kind != "layer" for node in nodes):
        raise ProjectError(f"{Path(source).name} has no picture layers to use")
    sheet = Sheet(int(psd.width), int(psd.height), nodes, builder.skipped)
    # the preview only shows the picture as a thumbnail, so it is kept small
    scale = min(1.0, PREVIEW_SIZE / max(1, sheet.width, sheet.height))
    compose(sheet, folder, None, scale).save(str(folder / PREVIEW))
    manifest = folder / MANIFEST
    save_sheet(manifest, sheet)
    return ImportResult(manifest, builder.skipped)
