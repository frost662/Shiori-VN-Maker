"""Export a finished story as a game: a folder, and a zip of that folder.

The layout follows Ren'Py's: one folder, with the program next to a ``game`` folder.

    <Name>/
        <Name>.exe      the whole program in one file: double-click to play (built with PyInstaller)
        game/
            story.vnproj    the dialogue, scenes and settings
            assets/         every picture and sound, sub folders kept

Saves go to a saves folder next to the exe, so they stay with the game.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

from .model import Project
from .pak import PROJECT_FILE, pack_folder

PACKAGE = Path(__file__).resolve().parent  # the vnmaker package itself

# The program's entry point. PyInstaller builds it into the exe; it is not shipped as a file.
LAUNCHER = '''"""Starts the game. The game folder sits next to the exe."""
import sys
from pathlib import Path

from vnmaker.pak import run_packed

HERE = Path(sys.executable).resolve().parent
GAME = HERE / "game"
SAVES = HERE / "saves"  # saves and settings are kept in this folder, next to the exe
raise SystemExit(run_packed(GAME, SAVES))
'''


class ExportError(Exception):
    """The game could not be exported. The message says why, in words the author can act on."""


def safe_name(title: str) -> str:
    """A title as a file or folder name: letters, digits, dashes and underscores only."""
    return re.sub(r"[^\w\-]+", "_", title).strip("_") or "game"


def pyinstaller_available() -> bool:
    return importlib.util.find_spec("PyInstaller") is not None


ICON_SIZES = (16, 32, 48, 256)  # the sizes Windows uses for small icons, lists, large icons and the taskbar


def make_icon(source: Path, target: Path) -> None:
    """Write the game's picture as a classic Windows ``.ico`` with several sizes.

    Each size is an uncompressed 32-bit bitmap (the oldest icon format, which every Windows version reads),
    transparent where the picture has no pixels.
    """
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage, QPainter

    image = QImage(str(source))
    if image.isNull():
        raise ExportError(f"The game icon {source.name} could not be read. Choose a PNG or JPG picture.")
    pictures = []
    for size in ICON_SIZES:
        fitted = image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        canvas = QImage(size, size, QImage.Format_ARGB32)
        canvas.fill(Qt.transparent)
        painter = QPainter(canvas)
        painter.drawImage((size - fitted.width()) // 2, (size - fitted.height()) // 2, fitted)
        painter.end()
        pictures.append(_bitmap_entry(canvas))

    count = len(pictures)
    header = struct.pack("<HHH", 0, 1, count)                    # reserved, type 1 = icon, image count
    directory = b""
    offset = 6 + 16 * count
    for size, (picture) in zip(ICON_SIZES, pictures):
        dim = 0 if size == 256 else size                          # the format writes 256 as 0
        directory += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(picture), offset)
        offset += len(picture)
    target.write_bytes(header + directory + b"".join(pictures))


def _bitmap_entry(canvas) -> bytes:
    """One icon image: a BITMAPINFOHEADER, the pixels bottom row first (BGRA), and an empty mask."""
    from PySide6.QtCore import Qt

    size = canvas.width()
    pixels = bytes(canvas.flipped(Qt.Orientation.Vertical).constBits())   # ARGB32 on Windows is already BGRA in memory
    # the transparency mask is 1 bit per pixel, rows padded to 4 bytes; all zero because alpha does the work
    mask = bytes(((size + 31) // 32) * 4 * size)
    info = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return info + pixels + mask


def export_game(project: Project, zip_path: str | Path,
                log: Callable[[str], None] = lambda _message: None,
                build: Callable[[Path, Path, str, Path], None] | None = None) -> Path:
    """Write the game to ``zip_path``.

    ``build(launcher, folder, name, work, icon)`` puts the program (one ``<name>.exe``) into
    ``folder``. The default builds it with PyInstaller, and export stops before writing anything if
    PyInstaller is not installed, because a game without its program cannot be played.
    """
    if build is None:
        if not pyinstaller_available():
            raise ExportError(
                "The game was not exported, because PyInstaller is not installed. It builds the game's "
                "program (.exe). Run _setup.bat again to install it, then export again.")
        build = build_program
    zip_path = Path(zip_path)
    name = safe_name(project.title)
    with tempfile.TemporaryDirectory(prefix="vnmaker-export-") as tmp:
        work = Path(tmp)
        folder = work / name  # the folder the player receives
        game = folder / "game"
        game.mkdir(parents=True)
        stage = work / "stage"  # the story as the game reads it: its project file and assets
        stage.mkdir()

        log("Writing the story file")
        # from the project's data, so the open story is not moved or changed by the export
        (stage / PROJECT_FILE).write_text(
            json.dumps(project.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

        log("Copying pictures and sounds")
        assets = project.root / "assets"
        if assets.is_dir():
            shutil.copytree(assets, stage / "assets")
        else:
            (stage / "assets").mkdir()

        icon = None
        if project.icon:
            picture = stage / project.icon
            if picture.is_file():
                log("Making the program's icon")
                icon = work / "icon.ico"
                make_icon(picture, icon)
            else:
                log(f"The game icon {project.icon} is missing, so the program uses the default icon.")

        log("Packing the story and its files into archives")
        pack_folder(stage, game)

        launcher = work / "launch.py"
        launcher.write_text(LAUNCHER, encoding="utf-8")
        log("Building the program (this can take a few minutes)")
        build(launcher, folder, name, work / "build", icon)

        log("Making the zip")
        make_zip(folder, zip_path)
    return zip_path


def build_program(launcher: Path, folder: Path, name: str, work: Path, icon: Path | None = None) -> None:
    """Build one self-contained exe with PyInstaller and copy it into ``folder``.

    ``--onefile`` packs Python, the window toolkit and the player into the exe, so no loose
    ``_internal`` folder of library files is left beside the game.
    """
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", name,
        "--distpath", str(work / "dist"), "--workpath", str(work / "work"), "--specpath", str(work),
        "--paths", str(PACKAGE.parent),
        *(["--icon", str(icon)] if icon else []),
        str(launcher),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    exe_name = name + (".exe" if sys.platform == "win32" else "")
    built = work / "dist" / exe_name
    if result.returncode != 0 or not built.is_file():
        tail = (result.stderr or result.stdout).strip().splitlines()[-12:]
        raise ExportError("The program could not be built:\n" + "\n".join(tail))
    shutil.copy2(built, folder / exe_name)


def make_zip(folder: Path, zip_path: Path) -> None:
    """Zip the game folder, so the zip opens to one folder with the game in it."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder.parent).as_posix())
