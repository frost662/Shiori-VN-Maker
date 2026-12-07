"""The game archive: one file (``game.pak``) holding a story's project file and its assets.

Layout, version 1. Numbers are little-endian 4-byte integers:

    4 bytes   b"VNPK"
    4 bytes   format version (1)
    4 bytes   length of the index
    index     UTF-8 JSON: {"files": [{"path": "story.vnproj", "offset": 0, "size": 123}, ...]}
    data      the files' bytes one after another; offsets count from the start of the data

Nothing is encrypted or compressed. Anyone can unpack the archive with ``python -m vnmaker
unpack``, edit the story file (for example, to translate it), and pack it again with
``python -m vnmaker pack``. The unpacked folder is a normal story folder that opens in the editor.
"""
from __future__ import annotations

import json
import shutil
import struct
import tempfile
from pathlib import Path, PurePosixPath

from .model import PROJECT_EXT

MAGIC = b"VNPK"
VERSION = 1
PROJECT_FILE = f"story{PROJECT_EXT}"
ASSETS = "assets"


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


def pack(folder: str | Path, archive: str | Path) -> Path:
    """Write the story folder into one archive file."""
    folder, archive = Path(folder), Path(archive)
    names = _entries(folder)
    index, offset = [], 0
    for name in names:
        size = (folder / name).stat().st_size
        index.append({"path": name, "offset": offset, "size": size})
        offset += size
    header = json.dumps({"files": index}, ensure_ascii=False).encode("utf-8")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with archive.open("wb") as out:
        out.write(MAGIC + struct.pack("<II", VERSION, len(header)) + header)
        for name in names:
            with (folder / name).open("rb") as src:
                shutil.copyfileobj(src, out)
    return archive


class Pak:
    """A game archive opened for reading."""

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


def unpack(archive: str | Path, folder: str | Path) -> Path:
    """Write the archive's files into ``folder``, which is created if it is missing."""
    pak = Pak(archive)
    folder = Path(folder)
    for name in pak.files:
        if not _safe_name(name):
            raise PakError(f"The game archive has an unexpected file, {name!r}. It was not unpacked.")
    folder.mkdir(parents=True, exist_ok=True)
    for name in pak.files:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(pak.read(name))
    return folder


def run_packed(archive: str | Path) -> int:
    """Start the game from its archive: unpack to a temporary folder, play, then remove it."""
    from .player import run

    temp = Path(tempfile.mkdtemp(prefix="vnmaker-game-"))
    try:
        unpack(archive, temp)
        return run(temp / PROJECT_FILE)
    finally:
        shutil.rmtree(temp, ignore_errors=True)
