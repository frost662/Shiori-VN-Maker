"""Project data model for the visual novel maker.

A project is a single JSON file (``story.vnproj``) plus an ``assets/`` folder
next to it. Everything the editor produces and the player consumes goes
through the classes in this module, so neither side ever needs to know the
file layout.
"""
from __future__ import annotations

import copy
import json
import math
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vnmaker.effects import EFFECTS, valid_effect

FORMAT_VERSION = 1
PROJECT_EXT = ".vnproj"


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)

# Every block type and the fields it understands, with defaults. The editor
# builds its forms from this table and the engine only reads these fields.
BLOCK_FIELDS: dict[str, dict[str, Any]] = {
    "bg": {"image": "", "fade": True},
    "show": {"char": "", "sprite": "default", "pos": "center", "lift": 0, "scale": 100, "flip": False,
             "effect": "none", "layers": {}, "preset": ""},
    "hide": {"char": ""},
    "say": {"speaker": "", "text": "", "talk_effect": "none"},
    "choice": {"prompt": "", "options": []},
    "set": {"var": "", "op": "=", "value": 0},
    "if": {"var": "", "cmp": "==", "value": 0, "goto": ""},
    "jump": {"goto": ""},
    "music": {"file": ""},
    "sfx": {"file": ""},
    "voice": {"file": ""},
    "effect": {"char": "", "kind": "shake", "ms": 500},
    "end": {},
}

# Named stage positions as a fraction of the screen width.
POSITIONS: dict[str, float] = {
    "far_left": 0.14,
    "left": 0.28,
    "center": 0.50,
    "right": 0.72,
    "far_right": 0.86,
}

COMPARATORS = ("==", "!=", "<", "<=", ">", ">=")
SET_OPS = ("=", "+", "-")


class ProjectError(Exception):
    """Raised when a project file cannot be read or is invalid."""


@dataclass
class Block:
    """One step in a scene. ``data`` holds the fields for ``type``."""

    type: str
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def new(cls, type: str, **overrides: Any) -> "Block":
        if type not in BLOCK_FIELDS:
            raise ProjectError(f"Unknown block type: {type!r}")
        data = copy.deepcopy(BLOCK_FIELDS[type])
        data.update(overrides)
        return cls(type, data)

    def get(self, key: str, default: Any = None) -> Any:
        if key in self.data:
            return self.data[key]
        return BLOCK_FIELDS.get(self.type, {}).get(key, default)

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, **self.data}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Block":
        raw = dict(raw)
        try:
            type_ = raw.pop("type")
        except KeyError:
            raise ProjectError("A block is missing its 'type'") from None
        if type_ not in BLOCK_FIELDS:
            raise ProjectError(f"Unknown block type: {type_!r}")
        return cls(type_, raw)


@dataclass
class Character:
    id: str
    name: str = ""
    color: str = "#ffffff"
    # expression tag -> image path relative to the project folder
    sprites: dict[str, str] = field(default_factory=dict)
    # preset name -> {"sprite": expression tag, "layers": {layer key: on or off}} for .psd sprites
    presets: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"name": self.name, "color": self.color, "sprites": dict(self.sprites)}
        if self.presets:
            data["presets"] = {k: dict(v) for k, v in self.presets.items()}
        return data

    @classmethod
    def from_dict(cls, id: str, raw: dict[str, Any]) -> "Character":
        return cls(
            id=id,
            name=raw.get("name", id),
            color=raw.get("color", "#ffffff"),
            sprites=dict(raw.get("sprites", {})),
            presets={k: dict(v) for k, v in raw.get("presets", {}).items()},
        )


@dataclass
class Scene:
    id: str
    name: str = ""
    blocks: list[Block] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "blocks": [b.to_dict() for b in self.blocks]}

    @classmethod
    def from_dict(cls, id: str, raw: dict[str, Any]) -> "Scene":
        return cls(
            id=id,
            name=raw.get("name", id),
            blocks=[Block.from_dict(b) for b in raw.get("blocks", [])],
        )


@dataclass
class Project:
    title: str = "Untitled Story"
    version: str = "1.0"  # the author's version of the story, shown in the editor and the story list
    width: int = 1280
    height: int = 720
    start: str = ""
    characters: dict[str, Character] = field(default_factory=dict)
    variables: dict[str, Any] = field(default_factory=dict)
    scenes: dict[str, Scene] = field(default_factory=dict)
    # Author settings for the player: button bar, config screen, story map positions.
    ui: dict[str, Any] = field(default_factory=dict)
    # Picture (relative to the story folder, under assets/) used as the game's icon; "" for none.
    icon: str = ""
    root: Path = field(default_factory=lambda: Path("."))

    # -- building ---------------------------------------------------------
    def add_scene(self, id: str, name: str = "") -> Scene:
        if id in self.scenes:
            raise ProjectError(f"Scene {id!r} already exists")
        scene = Scene(id, name or id)
        self.scenes[id] = scene
        if not self.start:
            self.start = id
        return scene

    def add_character(self, id: str, name: str = "", color: str = "#ffffff") -> Character:
        if id in self.characters:
            raise ProjectError(f"Character {id!r} already exists")
        char = Character(id, name or id, color)
        self.characters[id] = char
        return char

    # -- assets -----------------------------------------------------------
    def asset_path(self, relative: str) -> Path:
        return self.root / relative

    # -- (de)serialisation ------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "format": FORMAT_VERSION,
            "title": self.title,
            "version": self.version,
            "resolution": [self.width, self.height],
            "start": self.start,
            "variables": dict(self.variables),
            "characters": {k: c.to_dict() for k, c in self.characters.items()},
            "scenes": {k: s.to_dict() for k, s in self.scenes.items()},
        }
        if self.ui:
            data["ui"] = copy.deepcopy(self.ui)
        if self.icon:
            data["icon"] = self.icon
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any], root: Path | None = None) -> "Project":
        version = raw.get("format", 1)
        if not isinstance(version, int) or version > FORMAT_VERSION:
            raise ProjectError(
                f"This project was made with a newer version of the maker (format {version})."
            )
        width, height = raw.get("resolution", [1280, 720])
        project = cls(
            title=raw.get("title", "Untitled Story"),
            version=raw["version"] if isinstance(raw.get("version"), str) and raw["version"] else "1.0",
            width=int(width),
            height=int(height),
            start=raw.get("start", ""),
            variables=dict(raw.get("variables", {})),
            characters={
                k: Character.from_dict(k, v) for k, v in raw.get("characters", {}).items()
            },
            scenes={k: Scene.from_dict(k, v) for k, v in raw.get("scenes", {}).items()},
            ui=dict(raw["ui"]) if isinstance(raw.get("ui"), dict) else {},
            icon=raw["icon"] if isinstance(raw.get("icon"), str) else "",
            root=Path(root) if root else Path("."),
        )
        if not project.start and project.scenes:
            project.start = next(iter(project.scenes))
        return project

    def save(self, path: str | Path | None = None) -> Path:
        """Write the project atomically so a crash never leaves a half file."""
        target = Path(path) if path else self.root / f"story{PROJECT_EXT}"
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, ensure_ascii=False)
        fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.replace(tmp, target)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        self.root = target.parent
        return target

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        path = Path(path)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ProjectError(f"Project file not found: {path}") from None
        except json.JSONDecodeError as exc:
            raise ProjectError(f"{path.name} is not valid JSON: {exc}") from None
        if not isinstance(raw, dict):
            raise ProjectError(f"{path.name} does not look like a project file")
        return cls.from_dict(raw, root=path.parent)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
@dataclass
class Problem:
    level: str  # "error" or "warning"
    scene: str
    index: int  # block index inside the scene, -1 for scene/project level
    message: str

    def __str__(self) -> str:
        where = self.scene or "project"
        if self.index >= 0:
            where += f" #{self.index + 1}"
        return f"[{self.level}] {where}: {self.message}"


def validate(project: Project, check_assets: bool = True) -> list[Problem]:
    """Return everything wrong (or suspicious) in a project."""
    problems: list[Problem] = []

    def err(scene: str, index: int, msg: str) -> None:
        problems.append(Problem("error", scene, index, msg))

    def warn(scene: str, index: int, msg: str) -> None:
        problems.append(Problem("warning", scene, index, msg))

    def check_file(scene: str, index: int, rel: str, what: str) -> None:
        if rel and check_assets and not project.asset_path(rel).is_file():
            err(scene, index, f"{what} file not found: {rel}")

    if not project.scenes:
        err("", -1, "The project has no scenes")
        return problems
    if project.start not in project.scenes:
        err("", -1, f"Start scene {project.start!r} does not exist")

    for char in project.characters.values():
        for tag, rel in char.sprites.items():
            if check_assets and not project.asset_path(rel).is_file():
                err("", -1, f"Sprite {char.id}/{tag} file not found: {rel}")

    targets: dict[str, set[str]] = {sid: set() for sid in project.scenes}

    def check_goto(scene: str, index: int, goto: str) -> None:
        if goto not in project.scenes:
            err(scene, index, f"Goes to unknown scene {goto!r}")
        else:
            targets[scene].add(goto)

    def check_var(scene: str, index: int, var: str) -> None:
        if not var:
            err(scene, index, "No variable chosen")
        elif var not in project.variables:
            warn(scene, index, f"Variable {var!r} has no starting value (assumed 0)")

    for sid, scene in project.scenes.items():
        for i, block in enumerate(scene.blocks):
            t = block.type
            if t == "bg":
                if not block.get("image"):
                    err(sid, i, "Background has no image")
                check_file(sid, i, block.get("image", ""), "Background")
            elif t == "show":
                cid = block.get("char", "")
                char = project.characters.get(cid)
                if char is None:
                    err(sid, i, f"Shows unknown character {cid!r}")
                elif block.get("preset"):
                    preset = char.presets.get(block.get("preset"))
                    if preset is None:
                        err(sid, i, f"{cid} has no preset named {block.get('preset')!r}")
                    elif preset.get("sprite") not in char.sprites:
                        err(sid, i, f"Preset {block.get('preset')!r} uses a sprite that is gone")
                elif block.get("sprite") not in char.sprites:
                    warn(sid, i, f"{cid} has no sprite named {block.get('sprite')!r}")
                if block.get("pos") not in POSITIONS and not isinstance(
                    block.get("pos"), (int, float)
                ):
                    err(sid, i, f"Unknown position {block.get('pos')!r}")
                if not _number(block.get("scale", 100)) or float(block.get("scale", 100)) <= 0:
                    err(sid, i, "Size must be more than 0%")
                if not _number(block.get("lift", 0)):
                    err(sid, i, "Height must be a number")
                if not valid_effect(str(block.get("effect", "none"))):
                    err(sid, i, f"Unknown effect {block.get('effect')!r}")
            elif t == "hide":
                if block.get("char") not in project.characters:
                    err(sid, i, f"Hides unknown character {block.get('char')!r}")
            elif t == "say":
                speaker = block.get("speaker", "")
                if speaker and speaker not in project.characters:
                    err(sid, i, f"Unknown speaker {speaker!r}")
                if not str(block.get("text", "")).strip():
                    warn(sid, i, "Dialogue line is empty")
                if not valid_effect(str(block.get("talk_effect", "none"))):
                    err(sid, i, f"Unknown effect {block.get('talk_effect')!r}")
            elif t == "effect":
                cid = block.get("char", "")
                if cid not in project.characters:
                    err(sid, i, f"Effect on unknown character {cid!r}")
                if block.get("kind") not in EFFECTS:
                    err(sid, i, f"Unknown effect {block.get('kind')!r}")
            elif t == "choice":
                options = block.get("options", [])
                if not options:
                    err(sid, i, "Choice has no options")
                for opt in options:
                    if not opt.get("text"):
                        warn(sid, i, "A choice option has no text")
                    check_goto(sid, i, opt.get("goto", ""))
                    step = opt.get("step")
                    if step not in (None, "next"):
                        if not isinstance(step, int) or isinstance(step, bool) or step < 0:
                            err(sid, i, f"Choice option has a bad step {step!r}")
                        else:
                            target = project.scenes.get(opt.get("goto") or sid)
                            if target is not None and step > len(target.blocks):
                                err(sid, i, f"Choice option points past the end of {target.name!r}")
                    cond = opt.get("cond")
                    if cond:
                        check_var(sid, i, cond.get("var", ""))
                    effect = opt.get("effect")
                    if effect:
                        if effect.get("op", "=") not in SET_OPS:
                            err(sid, i, f"Unknown operation {effect.get('op')!r} in a choice option")
                        check_var(sid, i, effect.get("var", ""))
            elif t == "set":
                if block.get("op") not in SET_OPS:
                    err(sid, i, f"Unknown operation {block.get('op')!r}")
                check_var(sid, i, block.get("var", ""))
            elif t == "if":
                if block.get("cmp") not in COMPARATORS:
                    err(sid, i, f"Unknown comparison {block.get('cmp')!r}")
                check_var(sid, i, block.get("var", ""))
                check_goto(sid, i, block.get("goto", ""))
            elif t == "jump":
                check_goto(sid, i, block.get("goto", ""))
            elif t in ("music", "sfx", "voice"):
                check_file(sid, i, block.get("file", ""), t.capitalize())

    # Scenes nobody can reach.
    if project.start in project.scenes:
        seen: set[str] = set()
        stack = [project.start]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(targets.get(cur, ()))
        for sid in project.scenes:
            if sid not in seen:
                warn(sid, -1, "No other scene leads here")
    return problems


# ---------------------------------------------------------------------------
# Story map: links between scenes and an automatic layout
# ---------------------------------------------------------------------------
MAP_COLUMN_W = 300  # distance between columns on the story map (logical pixels)
MAP_ROW_H = 130  # distance between boxes in one column


@dataclass(frozen=True)
class Link:
    source: str
    target: str
    kind: str  # "choice", "if" or "jump"
    label: str


def scene_links(project: Project) -> list[Link]:
    """Every jump, choice and condition that leads from one scene to another.

    Links to scenes that do not exist are left out (validation reports them).
    The same pair of scenes joined the same way is listed once.
    """
    links: list[Link] = []
    seen: set[tuple[str, str, str]] = set()

    def add(source: str, target: str, kind: str, label: str) -> None:
        key = (source, target, kind)
        if target in project.scenes and key not in seen:
            seen.add(key)
            links.append(Link(source, target, kind, label))

    for sid, scene in project.scenes.items():
        for block in scene.blocks:
            if block.type == "choice":
                for option in block.get("options", []) or []:
                    if isinstance(option, dict) and option.get("goto") and option["goto"] != sid:
                        add(sid, option["goto"], "choice", str(option.get("text") or "Choice"))
            elif block.type == "if" and block.get("goto"):
                label = f"if {block.get('var', '')} {block.get('cmp', '==')} {block.get('value', 0)}"
                add(sid, block.get("goto"), "if", label.strip())
            elif block.type == "jump" and block.get("goto"):
                add(sid, block.get("goto"), "jump", "jump")
    return links


def auto_layout(project: Project) -> dict[str, tuple[float, float]]:
    """Where each scene box goes on the story map.

    Scenes are placed in columns by how many links away they are from the start
    scene. Scenes nobody can reach get a column of their own at the far right.
    Positions the author has dragged to (saved in ``ui["graph"]``) win over this.
    """
    outgoing: dict[str, list[str]] = {sid: [] for sid in project.scenes}
    for link in scene_links(project):
        outgoing[link.source].append(link.target)

    depth: dict[str, int] = {}
    if project.start in project.scenes:
        depth[project.start] = 0
        queue = [project.start]
        while queue:
            current = queue.pop(0)
            for nxt in outgoing[current]:
                if nxt not in depth:
                    depth[nxt] = depth[current] + 1
                    queue.append(nxt)
    unreachable_col = (max(depth.values()) + 1) if depth else 0
    for sid in project.scenes:
        depth.setdefault(sid, unreachable_col)

    rows: dict[int, int] = {}
    layout: dict[str, tuple[float, float]] = {}
    for sid in project.scenes:  # scene order inside a column
        col = depth[sid]
        row = rows.get(col, 0)
        rows[col] = row + 1
        layout[sid] = (40.0 + col * MAP_COLUMN_W, 40.0 + row * MAP_ROW_H)

    saved = (project.ui.get("graph") or {}).get("positions") or {}
    for sid, pos in saved.items():
        if sid not in project.scenes or not isinstance(pos, (list, tuple)) or len(pos) != 2:
            continue
        try:
            x, y = float(pos[0]), float(pos[1])
        except (TypeError, ValueError):
            continue
        if math.isfinite(x) and math.isfinite(y):
            layout[sid] = (x, y)
    return layout
