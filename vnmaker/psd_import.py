"""Turn a Photoshop .psd into a layered sprite (see vnmaker/layers.py).

Used by the editor only. Needs the ``psd-tools`` package (listed in requirements.txt).
Every picture layer becomes its own PNG, groups are walked into and their layers
named like "Mouth / smile". Layer order, positions and visibility are kept.
Layer opacity and blend modes are not applied; masks and adjustment layers are skipped.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from .layers import MANIFEST, PREVIEW, Layer, Sheet, save_sheet
from .model import ProjectError


def walk(container, prefix: str = "", parent_on: bool = True):
    """Yield (name, layer, on_by_default) for every layer, bottom to top, groups walked inside."""
    for layer in container:
        name = prefix + layer.name
        on = parent_on and bool(layer.visible)
        if layer.is_group():
            yield from walk(layer, name + " / ", on)
        else:
            yield name, layer, on


def _unique(name: str, taken: set[str]) -> str:
    candidate, n = name, 2
    while candidate in taken:
        candidate = f"{name} ({n})"
        n += 1
    taken.add(candidate)
    return candidate


def _paint(canvas: Image.Image, img: Image.Image, left: int, top: int) -> None:
    """Draw a layer onto the preview, clipped to the canvas (layers may hang over its edges)."""
    sx, sy = max(0, -left), max(0, -top)
    dx, dy = max(0, left), max(0, top)
    w = min(img.width - sx, canvas.width - dx)
    h = min(img.height - sy, canvas.height - dy)
    if w <= 0 or h <= 0:
        return
    part = img.crop((sx, sy, sx + w, sy + h))
    canvas.alpha_composite(part, (dx, dy))


def import_psd(source: Path, folder: Path) -> Path:
    """Write the layers of ``source`` into ``folder``. Returns the manifest path."""
    try:
        from psd_tools import PSDImage
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ProjectError("Adding .psd files needs the psd-tools package. Run: pip install psd-tools") from exc
    try:
        psd = PSDImage.open(str(source))
    except Exception as exc:  # psd-tools raises several types for broken files
        raise ProjectError(f"{Path(source).name} is not a readable .psd file: {exc}") from exc

    folder.mkdir(parents=True, exist_ok=True)
    width, height = int(psd.width), int(psd.height)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    layers: list[Layer] = []
    taken: set[str] = set()
    for name, layer, on in walk(psd):
        img = layer.topil()
        if img is None:  # empty or adjustment layer
            continue
        img = img.convert("RGBA")
        left, top = int(layer.bbox[0]), int(layer.bbox[1])
        file = f"layer_{len(layers) + 1:03d}.png"
        img.save(folder / file)
        layer_name = _unique(name, taken)
        layers.append(Layer(layer_name, file, left, top, on))
        if on:
            _paint(canvas, img, left, top)
    if not layers:
        raise ProjectError(f"{Path(source).name} has no picture layers to use")
    canvas.save(folder / PREVIEW)
    manifest = folder / MANIFEST
    save_sheet(manifest, Sheet(width, height, layers))
    return manifest
