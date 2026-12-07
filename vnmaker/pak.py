"""The game archives: the story and its files, split into one archive per kind.

An exported game's ``game`` folder holds several archives, each named for what it holds, the way
commercial visual novel engines split their data:

    script.pak   the story (story.vnproj)
    visual.pak   pictures: backgrounds, character sprites, the title screen and gallery pictures
    bgm.pak      music (the story's music steps)
    se.pak       sound effects (the story's sound steps and any other unused audio)
    voice.pak    anything the author put in assets/voice/
    system.pak   fonts and any other file

Each archive has this layout, version 1. Numbers are little-endian 4-byte integers:

    4 bytes   b"VNPK"
    4 bytes   format version (1)
    4 bytes   length of the index
    index     UTF-8 JSON: {"files": [{"path": "story.vnproj", "offset": 0, "size": 123}, ...]}
    data      the files' bytes one after another; offsets count from the start of the data

Nothing is encrypted or compressed. Anyone can unpack the archives with ``python -m vnmaker
unpack``, edit the story file (for example, to translate it), and pack them again with
``python -m vnmaker pack``. The unpacked folder is a normal story folder that opens in the editor.
"""
from __future__ import annotations

import json
import shutil
import struct
import tempfile
from pathlib import Path, PurePosixPath

from .model import PROJECT_EXT, Project, ProjectError

MAGIC = b"VNPK"
VERSION = 1
PROJECT_FILE = f"story{PROJECT_EXT}"
ASSETS = "assets"
VOICE_FOLDER = "assets/voice/"

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
AUDIO_EXTS = {".wav", ".ogg", ".mp3", ".flac", ".m4a"}
FONT_EXTS = {".ttf", ".otf"}

# the archives an export writes, in the order they are listed
ARCHIVE_ORDER = ("script", "visual", "bgm", "se", "voice", "system")


class PakError(Exception):
    """The archive or folder can't be read or written. The message says why."""


def _entries(folder: Path) -> list[str]:
    """The story file and every file under assets/, as '/' separated paths relative to ``folder``."""
    story = folder / PROJECT_FILE
    if not story.is_file():
        raise PakError(f"There is no {PROJECT_FILE} in {folder}, so there is no story to pack.")
    names = [PROJECT_FILE]
    assets = folder / ASSETS
    if assets.is_dir():
        for path in sorted(assets.rglob("*")):
            if path.is_file():
                names.append(path.relative_to(folder).as_posix())
    return names


def split_by_kind(project: Project, names: list[str]) -> dict[str, list[str]]:
    """Which archive each file goes in. A file's kind comes from how the story uses it:
    music, sound and voice steps decide bgm, se and voice, pictures go to visual, fonts to system,
    and anything in assets/voice/ goes to voice."""
    music, sfx, voice = set(), set(), set()
    for scene in project.scenes.values():
        for block in scene.blocks:
            if block.type == "music":
                music.add(block.get("file", ""))
            elif block.type == "sfx":
                sfx.add(block.get("file", ""))
            elif block.type == "voice":
                voice.add(block.get("file", ""))
    groups: dict[str, list[str]] = {kind: [] for kind in ARCHIVE_ORDER}
    for name in names:
        if name == PROJECT_FILE:
            kind = "script"
        elif name.startswith(VOICE_FOLDER) or name in voice:
            kind = "voice"
        elif name in music:
            kind = "bgm"
        elif name in sfx:
            kind = "se"
        else:
            ext = PurePosixPath(name).suffix.lower()
            if ext in IMAGE_EXTS:
                kind = "visual"
            elif ext in AUDIO_EXTS:
                kind = "se"  # audio the story never plays is treated as a sound effect
            else:
                kind = "system"
        groups[kind].append(name)
    return groups


def _write(folder: Path, names: list[str], archive: Path) -> Path:
    index, offset = [], 0
    for name in names:
        size = (folder / name).stat().st_size
        index.append({"path": name, "offset": offset, "size": size})
        offset += size
    header = json.dumps({"files": index}, ensure_ascii=False).encode("utf-8")
    with archive.open("wb") as out:
        out.write(MAGIC + struct.pack("<II", VERSION, len(header)) + header)
        for name in names:
            with (folder / name).open("rb") as src:
                shutil.copyfileobj(src, out)
    return archive


def pack_folder(folder: str | Path, game_dir: str | Path) -> list[Path]:
    """Write a story folder into archives inside ``game_dir``: script.pak, visual.pak and so on.

    Old ``.pak`` files in ``game_dir`` are removed first, so the folder holds only this story.
    Returns the archives written.
    """
    folder, game_dir = Path(folder), Path(game_dir)
    names = _entries(folder)
    try:
        project = Project.load(folder / PROJECT_FILE)
    except ProjectError as exc:
        raise PakError(str(exc)) from exc
    groups = split_by_kind(project, names)
    game_dir.mkdir(parents=True, exist_ok=True)
    for old in game_dir.glob("*.pak"):
        old.unlink()
    return [_write(folder, groups[kind], game_dir / f"{kind}.pak")
            for kind in ARCHIVE_ORDER if groups[kind]]


class Pak:
    """One game archive opened for reading."""

    def __init__(self, archive: str | Path):
        self.path = Path(archive)
        try:
            with self.path.open("rb") as fh:
                head = fh.read(12)
                if len(head) < 12 or head[:4] != MAGIC:
                    raise PakError(f"{self.path.name} is not a game archive.")
                version, length = struct.unpack("<II", head[4:12])
                if version != VERSION:
                    raise PakError(f"{self.path.name} was made by a different version of Shiori VN Maker "
                                   f"(archive version {version}). Export the game again.")
                index = json.loads(fh.read(length).decode("utf-8"))
                self._data_start = 12 + length
                self.files: dict[str, tuple[int, int]] = {
                    item["path"]: (int(item["offset"]), int(item["size"])) for item in index["files"]
                }
                self._size = self.path.stat().st_size
        except FileNotFoundError as exc:
            raise PakError(f"The game archive {self.path} is missing.") from exc
        except (ValueError, KeyError, TypeError, struct.error) as exc:
            raise PakError(f"The game archive {self.path.name} is damaged.") from exc
        for name, (offset, size) in self.files.items():
            if self._data_start + offset + size > self._size:
                raise PakError(f"The game archive {self.path.name} is damaged: {name} is cut short.")

    def read(self, name: str) -> bytes:
        offset, size = self.files[name]
        with self.path.open("rb") as fh:
            fh.seek(self._data_start + offset)
            return fh.read(size)


def _safe_name(name: str) -> bool:
    """Only the story file and files under assets/, with no way out of the folder."""
    if not isinstance(name, str) or "\\" in name or name.startswith("/"):
        return False
    parts = PurePosixPath(name).parts
    if any(part in ("..", "") or ":" in part for part in parts):
        return False
    return name == PROJECT_FILE or (len(parts) > 1 and parts[0] == ASSETS)


def unpack(source: str | Path, folder: str | Path) -> Path:
    """Unpack one archive, or every ``.pak`` in a game folder, into ``folder`` (created if missing).

    The archives are merged, so the result is the whole story as a normal story folder.
    """
    source, folder = Path(source), Path(folder)
    archives = sorted(source.glob("*.pak")) if source.is_dir() else [source]
    if not archives:
        raise PakError(f"There are no game archives (.pak files) in {source}.")
    paks = [Pak(archive) for archive in archives]
    for pak in paks:
        for name in pak.files:
            if not _safe_name(name):
                raise PakError(f"A game archive has an unexpected file, {name!r}. Nothing was unpacked.")
    folder.mkdir(parents=True, exist_ok=True)
    for pak in paks:
        for name in pak.files:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(pak.read(name))
    return folder


def run_packed(game_dir: str | Path, save_dir: str | Path | None = None) -> int:
    """Start the game from its archives: unpack to a temporary folder, play, then remove it.

    Saves go to ``save_dir`` when it is given, so they can sit next to the exe."""
    from .player import run

    temp = Path(tempfile.mkdtemp(prefix="vnmaker-game-"))
    try:
        unpack(game_dir, temp)
        return run(temp / PROJECT_FILE, save_dir)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
