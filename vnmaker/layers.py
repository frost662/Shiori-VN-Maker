"""Layered sprites: one picture made of named layers (from a .psd) that can be switched on and off.

When a .psd is added as a character's sprite, the layer tree is saved as a manifest,
``layers.json``, with each picture layer as its own PNG next to it. Groups keep their
children, so the editor can show a tree you can fold, search and switch as a whole.
Opacity, blend modes, clipping and simple adjustment layers are stored too and drawn
by vnmaker/compose.py. The game only reads these files, so it never needs the .psd or
any PSD library.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

MANIFEST = "layers.json"
PREVIEW = "preview.png"  # the picture with the default layers on, used for thumbnails
FORMAT = 2


@dataclass
class Node:
    kind: str  # "layer", "group", "fill" (solid colour) or "invert"
    key: str  # unique path such as "Face / Eyes open"; this is the name used to switch it
    name: str  # the layer's own name in the .psd
    visible: bool = True  # on by default
    opacity: float = 1.0
    blend: str = "normal"  # see vnmaker/compose.py for the names
    clip: bool = False  # clipped to the layer directly below it
    file: str = ""  # PNG name for "layer" nodes, relative to the manifest's folder
    x: int = 0
    y: int = 0
    color: str = ""  # "#rrggbb" for "fill" nodes
    children: list["Node"] = field(default_factory=list)  # for "group" nodes, bottom to top


@dataclass
class Sheet:
    width: int
    height: int
    nodes: list[Node]  # bottom to top, the order they are drawn in
    skipped: list[str] = field(default_factory=list)  # adjustments this version cannot draw


def is_layered(rel: str) -> bool:
    """True when a sprite path points at a layer manifest rather than a picture."""
    return Path(rel).name == MANIFEST


def walk(nodes: list[Node]) -> Iterator[Node]:
    """Every node, depth first, parents before their children."""
    for node in nodes:
        yield node
        yield from walk(node.children)


def _node_to_dict(node: Node) -> dict:
    data = {
        "kind": node.kind,
        "key": node.key,
        "name": node.name,
        "visible": node.visible,
        "opacity": node.opacity,
        "blend": node.blend,
        "clip": node.clip,
    }
    if node.kind == "layer":
        data.update({"file": node.file, "x": node.x, "y": node.y})
    if node.kind == "fill":
        data["color"] = node.color
    if node.kind == "group":
        data["children"] = [_node_to_dict(child) for child in node.children]
    return data


def _node_from_dict(data: dict) -> Node:
    kind = str(data["kind"])
    if kind not in ("layer", "group", "fill", "invert"):
        raise ValueError(f"unknown layer kind {kind!r}")
    return Node(
        kind=kind,
        key=str(data["key"]),
        name=str(data.get("name", data["key"])),
        visible=bool(data.get("visible", True)),
        opacity=float(data.get("opacity", 1.0)),
        blend=str(data.get("blend", "normal")),
        clip=bool(data.get("clip", False)),
        file=str(data.get("file", "")),
        x=int(data.get("x", 0)),
        y=int(data.get("y", 0)),
        color=str(data.get("color", "")),
        children=[_node_from_dict(child) for child in data.get("children", [])],
    )


def save_sheet(path: Path, sheet: Sheet) -> None:
    data = {
        "format": FORMAT,
        "width": sheet.width,
        "height": sheet.height,
        "nodes": [_node_to_dict(node) for node in sheet.nodes],
        "skipped": list(sheet.skipped),
    }
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_sheet(path: Path) -> Sheet:
    """Read a manifest. Raises ValueError when it is not one this version understands."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{Path(path).name} can't be read: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(f"{Path(path).name} was made by an older version: add the .psd again")
    try:
        nodes = [_node_from_dict(item) for item in data["nodes"]]
        return Sheet(int(data["width"]), int(data["height"]), nodes, list(data.get("skipped", [])))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{Path(path).name} is damaged: {exc}") from exc


def effective(sheet: Sheet, overrides: dict[str, bool] | None) -> dict[str, bool]:
    """Which nodes are drawn: key -> on or off.

    ``overrides`` (key -> bool) wins over each node's default. A node inside a group
    that is off is off too, whatever its own switch says.
    """
    overrides = overrides or {}
    out: dict[str, bool] = {}

    def visit(nodes: list[Node], parent_on: bool) -> None:
        for node in nodes:
            on = parent_on and bool(overrides.get(node.key, node.visible))
            out[node.key] = on
            visit(node.children, on)

    visit(sheet.nodes, True)
    return out
