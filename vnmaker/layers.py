"""Layered sprites: one picture made of named layers (from a .psd) that can be switched on and off.

When a .psd is added as a character's sprite, every picture layer is saved as its
own PNG next to a manifest, ``layers.json``, that lists them bottom to top with
their positions and default visibility. The game only ever reads these PNGs and
the manifest, so it does not need the .psd or any PSD library.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

MANIFEST = "layers.json"
PREVIEW = "preview.png"  # the picture with the default layers on, used for thumbnails
FORMAT = 1


@dataclass
class Layer:
    name: str
    file: str  # PNG name, relative to the manifest's folder
    x: int
    y: int
    visible: bool  # on by default


@dataclass
class Sheet:
    width: int
    height: int
    layers: list[Layer]  # bottom to top, the order they are drawn in


def is_layered(rel: str) -> bool:
    """True when a sprite path points at a layer manifest rather than a picture."""
    return Path(rel).name == MANIFEST


def save_sheet(path: Path, sheet: Sheet) -> None:
    data = {
        "format": FORMAT,
        "width": sheet.width,
        "height": sheet.height,
        "layers": [
            {"name": layer.name, "file": layer.file, "x": layer.x, "y": layer.y, "visible": layer.visible}
            for layer in sheet.layers
        ],
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_sheet(path: Path) -> Sheet:
    """Read a manifest. Raises ValueError when it is not one this version understands."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{Path(path).name} can't be read: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(f"{Path(path).name} is not a layered sprite this version understands")
    layers = [
        Layer(str(item["name"]), str(item["file"]), int(item["x"]), int(item["y"]), bool(item["visible"]))
        for item in data.get("layers", [])
    ]
    return Sheet(int(data["width"]), int(data["height"]), layers)


def shown(sheet: Sheet, overrides: dict[str, bool] | None) -> list[Layer]:
    """The layers that are on, bottom to top. ``overrides`` (name -> on or off) wins over the default."""
    overrides = overrides or {}
    return [layer for layer in sheet.layers if overrides.get(layer.name, layer.visible)]
