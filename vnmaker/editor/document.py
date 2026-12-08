"""The editor's document: a Project plus undo/redo, dirty tracking and asset import.

Every change to the story goes through ``Document.edit()`` so undo and the
"unsaved changes" marker can never be bypassed by a widget.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from ..engine import State, StoryEngine
from ..model import BLOCK_FIELDS, Block, Project, ProjectError
from ..ui_config import FONT_EXTS

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
AUDIO_EXTS = {".wav", ".ogg", ".mp3", ".flac", ".m4a"}
FONT_EXTS_SET = set(FONT_EXTS)  # custom fonts, used by the title screen and config screen
UNDO_LIMIT = 100
COALESCE_SECONDS = 1.5
PROJECT_FIELDS = ("title", "version", "width", "height", "start", "characters", "variables", "scenes", "ui", "icon")


def slug(text: str, fallback: str = "item") -> str:
    out = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return out or fallback


def unique_id(base: str, taken) -> str:
    base = slug(base)
    if base not in taken:
        return base
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"


class Document(QObject):
    structure_changed = Signal()  # scenes/blocks/characters added, removed, moved; undo; load
    content_changed = Signal(str, int)  # a field inside one block changed (scene id, index)
    dirty_changed = Signal(bool)
    assets_changed = Signal()  # files added to or removed from assets/

    def __init__(self, project: Project, path: Path | None = None):
        super().__init__()
        self.project = project
        self.path = Path(path) if path else None
        self.dirty = False
        self._undo: list[str] = []
        self._redo: list[str] = []
        self._last_key: str | None = None
        self._last_time = 0.0
        self._version = 0
        self._problems: tuple[int, list] | None = None

    # ------------------------------------------------------------ construction
    @classmethod
    def create_new(cls, folder: Path, title: str = "Untitled Story", version: str = "1.0",
                   width: int = 1280, height: int = 720) -> "Document":
        folder = Path(folder)
        (folder / "assets").mkdir(parents=True, exist_ok=True)
        project = Project(title=title, version=version, width=width, height=height, root=folder)
        project.add_scene("start", "Start")
        doc = cls(project, folder / "story.vnproj")
        doc.set_dirty(True)
        return doc

    @classmethod
    def open(cls, path: Path) -> "Document":
        return cls(Project.load(path), Path(path))

    # ------------------------------------------------------------------ state
    def set_dirty(self, value: bool) -> None:
        if value != self.dirty:
            self.dirty = value
            self.dirty_changed.emit(value)

    def _snapshot(self) -> str:
        return json.dumps(self.project.to_dict())

    def _restore(self, text: str) -> None:
        fresh = Project.from_dict(json.loads(text), root=self.project.root)
        for name in PROJECT_FIELDS:
            setattr(self.project, name, getattr(fresh, name))

    @contextmanager
    def edit(self, key: str | None = None, structural: bool = True, scene: str = "", index: int = -1):
        """Wrap any mutation of the project. ``key`` merges quick successive edits
        (typing in one field) into a single undo step."""
        now = time.monotonic()
        merge = key is not None and key == self._last_key and now - self._last_time < COALESCE_SECONDS
        pushed = not merge
        if pushed:
            self._undo.append(self._snapshot())
            del self._undo[:-UNDO_LIMIT]
        try:
            yield self.project
        except BaseException:
            if pushed:  # the edit failed, so there is nothing to undo
                self._undo.pop()
            raise
        self._redo.clear()
        self._version += 1
        self._last_key, self._last_time = key, now
        self.set_dirty(True)
        if structural:
            self.structure_changed.emit()
        else:
            self.content_changed.emit(scene, index)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self._snapshot())
        self._restore(self._undo.pop())
        self._version += 1
        self._last_key = None
        self.set_dirty(True)
        self.structure_changed.emit()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self._snapshot())
        self._restore(self._redo.pop())
        self._version += 1
        self._last_key = None
        self.set_dirty(True)
        self.structure_changed.emit()
        return True

    def problems(self) -> list:
        """validate() result, cached until the story or its files change."""
        if self._problems is None or self._problems[0] != self._version:
            from ..model import validate

            self._problems = (self._version, validate(self.project))
        return self._problems[1]

    def save(self, path: Path | None = None) -> Path:
        target = Path(path) if path else self.path
        if target is None:
            raise ProjectError("This project has no file yet")
        if path and Path(path).parent != self.project.root:
            raise ProjectError("Save As to a new folder is not supported yet: assets live beside the story file")
        self.path = self.project.save(target)
        self.set_dirty(False)
        return self.path

    # ----------------------------------------------------------------- assets
    def list_assets(self, kind: str) -> list[str]:
        """Relative paths of project files of one kind ("image" or "audio")."""
        exts = {"image": IMAGE_EXTS, "font": FONT_EXTS_SET}.get(kind, AUDIO_EXTS)
        base = self.project.root / "assets"
        if not base.is_dir():
            return []
        layered = base / "layered"  # pieces of .psd character sprites belong to their character, not to Files
        found = [
            p.relative_to(self.project.root).as_posix()
            for p in base.rglob("*")
            if p.is_file() and p.suffix.lower() in exts and layered not in p.parents
        ]
        return sorted(found, key=str.lower)

    def asset_kind(self, rel: str) -> str:
        ext = Path(rel).suffix.lower()
        return "image" if ext in IMAGE_EXTS else "audio" if ext in AUDIO_EXTS else "font" if ext in FONT_EXTS_SET else ""

    def import_psd(self, source: Path) -> tuple[str, list[str]]:
        """Make a layered sprite from a .psd under assets/layered/.

        Returns the manifest's relative path and the names of adjustment layers that were left out.
        """
        from ..layers import MANIFEST
        from ..psd_import import import_psd

        source = Path(source)
        if source.suffix.lower() != ".psd":
            raise ProjectError(f"{source.name} is not a .psd file")
        base = self.project.root / "assets" / "layered"
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", source.stem).strip("_") or "sprite"
        folder, n = base / stem, 2
        while folder.exists():
            folder = base / f"{stem}_{n}"
            n += 1
        result = import_psd(source, folder)
        return (folder / MANIFEST).relative_to(self.project.root).as_posix(), result.skipped

    def sprite_sheet(self, rel: str):
        """The layers of a layered sprite, or None for a plain picture or a broken manifest."""
        from ..layers import is_layered, load_sheet

        if not is_layered(rel):
            return None
        try:
            return load_sheet(self.project.asset_path(rel))
        except (OSError, ValueError):
            return None

    def import_asset(self, source: Path) -> str:
        """Copy a file into assets/ (never overwriting) and return its relative path."""
        source = Path(source)
        if source.suffix.lower() not in IMAGE_EXTS | AUDIO_EXTS | FONT_EXTS_SET:
            raise ProjectError(f"{source.name}: only images, audio and fonts (.ttf, .otf) can be added")
        assets = self.project.root / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        try:
            inside = source.resolve().relative_to(assets.resolve())
            return (Path("assets") / inside).as_posix()
        except ValueError:
            pass
        target = assets / source.name
        n = 2
        while target.exists():
            target = assets / f"{source.stem}_{n}{source.suffix}"
            n += 1
        shutil.copy2(source, target)
        self._version += 1
        self.assets_changed.emit()
        return target.relative_to(self.project.root).as_posix()

    def asset_usage(self, rel: str) -> list[str]:
        """Human-readable list of places that use a file (empty if unused)."""
        used = []
        for char in self.project.characters.values():
            used += [f"{char.name}'s sprite '{tag}'" for tag, path in char.sprites.items() if path == rel]
        for scene in self.project.scenes.values():
            for i, b in enumerate(scene.blocks):
                if (b.type == "bg" and b.get("image") == rel) or (
                    b.type in ("music", "sfx", "voice") and b.get("file") == rel
                ):
                    used.append(f"scene '{scene.name}', step {i + 1}")
        return used

    def delete_asset(self, rel: str) -> None:
        used = self.asset_usage(rel)
        if used:
            raise ProjectError(f"{Path(rel).name} is still used by {used[0]}" + (f" and {len(used) - 1} more" if len(used) > 1 else ""))
        path = self.project.asset_path(rel)
        if path.is_file():
            path.unlink()
        self._version += 1
        self.assets_changed.emit()

    def set_title(self, title: str) -> None:
        with self.edit(key="title"):
            self.project.title = title

    def set_version(self, version: str) -> None:
        with self.edit(key="version"):
            self.project.version = version

    def rename_asset(self, rel: str, new_stem: str) -> str:
        """Rename a picture or sound file and update every step, sprite and setting that uses it.

        Renaming moves the file on disk, which undo can't reverse, so the undo history is cleared.
        Returns the new relative path.
        """
        old_path = self.project.asset_path(rel)
        if not old_path.is_file():
            raise ProjectError(f"{Path(rel).name} is not in the project folder any more.")
        clean = re.sub(r'[\\/:*?"<>|]+', "_", new_stem.strip()).strip(" .")
        if not clean:
            raise ProjectError("Give the file a name.")
        new_rel = (Path(rel).parent / f"{clean}{old_path.suffix}").as_posix()
        if new_rel == rel:
            return rel
        new_path = self.project.asset_path(new_rel)
        if new_path.exists():
            raise ProjectError(f"There is already a file called {new_path.name} in assets.")
        old_path.rename(new_path)
        data = self.project.to_dict()
        _rewrite_strings(data, rel, new_rel)
        renamed = Project.from_dict(data, root=self.project.root)
        for name in PROJECT_FIELDS:
            setattr(self.project, name, getattr(renamed, name))
        self._undo.clear()
        self._redo.clear()
        self.set_dirty(True)
        self._version += 1
        self.assets_changed.emit()
        return new_rel

    def set_icon(self, rel: str) -> None:
        """Use the picture at ``rel`` (under assets/) as the game icon; "" removes it."""
        with self.edit(key="icon"):
            self.project.icon = rel

    # ----------------------------------------------------------------- scenes
    def add_scene(self, name: str) -> str:
        with self.edit():
            sid = unique_id(name, self.project.scenes)
            self.project.add_scene(sid, name)
        return sid

    def rename_scene(self, sid: str, name: str) -> None:
        with self.edit(key=f"scene-name:{sid}"):
            self.project.scenes[sid].name = name

    def delete_scene(self, sid: str) -> None:
        with self.edit():
            del self.project.scenes[sid]
            if self.project.start == sid:
                self.project.start = next(iter(self.project.scenes), "")

    def move_scene(self, sid: str, delta: int) -> None:
        keys = list(self.project.scenes)
        i = keys.index(sid)
        j = max(0, min(len(keys) - 1, i + delta))
        if i == j:
            return
        with self.edit():
            keys.insert(j, keys.pop(i))
            self.project.scenes = {k: self.project.scenes[k] for k in keys}

    def set_start(self, sid: str) -> None:
        with self.edit():
            self.project.start = sid

    def scene_references(self, sid: str) -> int:
        count = 0
        for scene in self.project.scenes.values():
            for b in scene.blocks:
                if b.type in ("jump", "if") and b.get("goto") == sid:
                    count += 1
                elif b.type == "choice":
                    count += sum(1 for o in b.get("options", []) if o.get("goto") == sid)
        return count

    # ------------------------------------------------------------- characters
    def add_character(self, name: str, color: str = "#ffffff") -> str:
        with self.edit():
            cid = unique_id(name, self.project.characters)
            self.project.add_character(cid, name, color)
        return cid

    def delete_character(self, cid: str) -> None:
        with self.edit():
            del self.project.characters[cid]
            for scene in self.project.scenes.values():
                kept = []
                for b in scene.blocks:
                    if b.type in ("show", "hide") and b.get("char") == cid:
                        continue
                    if b.type == "say" and b.get("speaker") == cid:
                        b.data["speaker"] = ""
                    kept.append(b)
                scene.blocks = kept

    def rename_character(self, cid: str, name: str) -> None:
        with self.edit(key=f"char-name:{cid}"):
            self.project.characters[cid].name = name

    def set_character_color(self, cid: str, color: str) -> None:
        with self.edit():
            self.project.characters[cid].color = color

    def add_sprite(self, cid: str, tag: str, rel: str) -> str:
        with self.edit():
            sprites = self.project.characters[cid].sprites
            tag = unique_id(tag, sprites)
            sprites[tag] = rel
        return tag

    def add_preset(self, cid: str, name: str, sprite: str, layers: dict[str, bool],
                   framing: dict | None = None) -> str:
        """Save a look of a .psd sprite under a name: which layers are on, and optionally its
        framing (pos, lift, scale, flip), which a Show character step takes over when it is picked."""
        char = self.project.characters[cid]
        name = name.strip()
        if not name:
            raise ProjectError("Give the preset a name, for example: sad")
        if name in char.presets:
            raise ProjectError(f"{char.name} already has a preset called {name!r}")
        with self.edit():
            preset = {"sprite": sprite, "layers": {k: bool(v) for k, v in layers.items()}}
            if framing:
                preset.update({k: framing[k] for k in ("pos", "lift", "scale", "flip") if k in framing})
            char.presets[name] = preset
        return name

    def remove_preset(self, cid: str, name: str) -> None:
        with self.edit():
            self.project.characters[cid].presets.pop(name, None)

    def rename_sprite(self, cid: str, old: str, new: str) -> str:
        """Rename an expression and keep every 'show' block that used it working."""
        sprites = self.project.characters[cid].sprites
        new = slug(new, "default")
        if new == old:
            return old
        if new in sprites:
            raise ProjectError(f"{self.project.characters[cid].name} already has a sprite called {new!r}")
        with self.edit():
            self.project.characters[cid].sprites = {
                (new if k == old else k): v for k, v in sprites.items()
            }
            for scene in self.project.scenes.values():
                for b in scene.blocks:
                    if b.type == "show" and b.get("char") == cid and b.get("sprite") == old:
                        b.data["sprite"] = new
        return new

    def remove_sprite(self, cid: str, tag: str) -> None:
        with self.edit():
            self.project.characters[cid].sprites.pop(tag, None)

    # -------------------------------------------------------------- variables
    def set_variable(self, name: str, value: Any) -> None:
        with self.edit(key=f"var:{name}"):
            self.project.variables[name] = value

    def delete_variable(self, name: str) -> None:
        with self.edit():
            self.project.variables.pop(name, None)

    def variable_usage(self, name: str) -> list[tuple[str, int, str, str]]:
        """Every place a variable is used: (scene id, step index, kind, description).

        Kinds: "writes" (a Change variable step), "reads" (an If step or a
        choice option that needs it) and "shows" (its {name} is in some text).
        """
        found: list[tuple[str, int, str, str]] = []
        token = "{%s}" % name
        for sid, scene in self.project.scenes.items():
            label = scene.name or sid
            for i, block in enumerate(scene.blocks):
                here = f"{label}, step {i + 1}"
                if block.type == "set" and block.get("var") == name:
                    found.append((sid, i, "writes", f"{here}: changes it ({block.get('op', '=')} {block.get('value')})"))
                elif block.type == "if" and block.get("var") == name:
                    found.append((sid, i, "reads", f"{here}: checks it ({block.get('cmp', '==')} {block.get('value')})"))
                if block.type == "say" and token in str(block.get("text", "")):
                    found.append((sid, i, "shows", f"{here}: shows it in dialogue"))
                if block.type == "choice":
                    if token in str(block.get("prompt", "")):
                        found.append((sid, i, "shows", f"{here}: shows it in the question"))
                    for option in block.get("options", []) or []:
                        if not isinstance(option, dict):
                            continue
                        cond = option.get("cond")
                        if isinstance(cond, dict) and cond.get("var") == name:
                            found.append((sid, i, "reads", f"{here}: a choice needs it"))
                        if token in str(option.get("text", "")):
                            found.append((sid, i, "shows", f"{here}: shows it in a choice"))
        return found

    def rename_variable(self, old: str, new: str) -> None:
        """Rename a variable everywhere it is used, not just its declaration."""
        with self.edit():
            variables = self.project.variables
            variables[new] = variables.pop(old, 0)
            self.project.variables = {(new if k == old else k): v for k, v in variables.items()}
            for scene in self.project.scenes.values():
                for b in scene.blocks:
                    if b.type in ("set", "if") and b.get("var") == old:
                        b.data["var"] = new
                    if b.type == "say":
                        b.data["text"] = str(b.get("text", "")).replace("{%s}" % old, "{%s}" % new)
                    if b.type == "choice":
                        b.data["prompt"] = str(b.get("prompt", "")).replace("{%s}" % old, "{%s}" % new)
                        for o in b.get("options", []):
                            o["text"] = str(o.get("text", "")).replace("{%s}" % old, "{%s}" % new)
                            if o.get("cond", {}).get("var") == old:
                                o["cond"]["var"] = new
                            if o.get("effect", {}).get("var") == old:
                                o["effect"]["var"] = new

    # ----------------------------------------------------------------- blocks
    def _defaults_for(self, scene_id: str, type_: str) -> dict[str, Any]:
        project = self.project
        scene = project.scenes[scene_id]
        data: dict[str, Any] = {}
        chars = list(project.characters)
        if type_ == "say":
            last = next((b.get("speaker") for b in reversed(scene.blocks) if b.type == "say"), "")
            data["speaker"] = last or ""
        elif type_ in ("show", "hide") and chars:
            data["char"] = chars[0]
            if type_ == "show":
                sprites = list(project.characters[chars[0]].sprites)
                data["sprite"] = sprites[0] if sprites else "default"
        elif type_ == "bg":
            images = self.list_assets("image")
            data["image"] = images[0] if images else ""
        elif type_ in ("jump", "if"):
            data["goto"] = next((s for s in project.scenes if s != scene_id), scene_id)
        if type_ in ("set", "if") and project.variables:
            data["var"] = next(iter(project.variables))
        if type_ == "choice":
            target = next((s for s in project.scenes if s != scene_id), scene_id)
            data["options"] = [{"text": "Option 1", "goto": target}, {"text": "Option 2", "goto": target}]
        return data

    def add_block(self, scene_id: str, type_: str, index: int | None = None, **overrides: Any) -> int:
        """Insert a new block at ``index`` (default: the end) and return its index."""
        scene = self.project.scenes[scene_id]
        position = len(scene.blocks) if index is None else max(0, min(index, len(scene.blocks)))
        data = self._defaults_for(scene_id, type_)
        data.update(overrides)
        with self.edit():
            scene.blocks.insert(position, Block.new(type_, **data))
        return position

    def delete_blocks(self, scene_id: str, indices: list[int]) -> None:
        scene = self.project.scenes[scene_id]
        with self.edit():
            for i in sorted(set(indices), reverse=True):
                if 0 <= i < len(scene.blocks):
                    del scene.blocks[i]

    def move_block(self, scene_id: str, src: int, dst: int) -> None:
        """Move block ``src`` so that it ends up at index ``dst``."""
        blocks = self.project.scenes[scene_id].blocks
        if src == dst or not (0 <= src < len(blocks)) or not (0 <= dst < len(blocks)):
            return
        with self.edit():
            blocks.insert(dst, blocks.pop(src))

    def duplicate_block(self, scene_id: str, index: int) -> int:
        import copy

        blocks = self.project.scenes[scene_id].blocks
        with self.edit():
            blocks.insert(index + 1, Block(blocks[index].type, copy.deepcopy(blocks[index].data)))
        return index + 1

    def update_block(self, scene_id: str, index: int, structural: bool = False, **fields: Any) -> None:
        """Change fields of one block.

        By default this is a quiet content edit (typing, dragging): quick repeats merge
        into one undo step and only the affected row is redrawn. Pass ``structural=True``
        for changes that alter the shape of the form (adding a choice option, switching
        character) so everything rebuilds.
        """
        block = self.project.scenes[scene_id].blocks[index]
        for name in fields:
            if name not in BLOCK_FIELDS[block.type]:
                raise ProjectError(f"{block.type} blocks have no field {name!r}")
        if structural:
            with self.edit():
                block.data.update(fields)
            return
        key = f"block:{scene_id}:{index}:{','.join(sorted(fields))}"
        with self.edit(key=key, structural=False, scene=scene_id, index=index):
            block.data.update(fields)

    # ---------------------------------------------------------------- preview
    def preview(self, scene_id: str, index: int) -> State:
        return StoryEngine(self.project).preview(scene_id, index)


def _rewrite_strings(obj: Any, old: str, new: str) -> None:
    """Replace every string value equal to ``old`` with ``new``, anywhere inside nested dicts and lists."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if value == old and isinstance(value, str):
                obj[key] = new
            else:
                _rewrite_strings(value, old, new)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            if value == old and isinstance(value, str):
                obj[i] = new
            else:
                _rewrite_strings(value, old, new)

