"""The game icon: chosen in the editor, saved in the story, shown on the player window and the exe."""
import shutil
import struct
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from vnmaker import export  # noqa: E402
from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.export import export_game, make_icon  # noqa: E402
from vnmaker.model import Project  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"


@pytest.fixture
def doc(tmp_path):
    work = tmp_path / "story"
    shutil.copytree(SAMPLE, work)
    return Document.open(work / "story.vnproj")


def test_the_icon_is_saved_in_the_story_and_loaded_back(doc, tmp_path):
    assert "icon" not in doc.project.to_dict()          # no icon: nothing stored
    rel = doc.import_asset(SAMPLE / "assets" / "station.png")  # a copy: the sample already has station.png
    assert rel.startswith("assets/") and (doc.project.root / rel).is_file()
    doc.set_icon(rel)
    doc.save()
    reloaded = Project.load(doc.path)
    assert reloaded.icon == rel


def test_a_bad_icon_value_in_the_file_is_ignored(tmp_path):
    raw = {"format": 1, "title": "x", "icon": 42}
    assert Project.from_dict(raw).icon == ""


def test_setting_the_icon_can_be_undone(doc):
    doc.set_icon("assets/station.png")
    doc.undo()
    assert doc.project.icon == ""


def test_make_icon_writes_a_windows_icon_with_the_standard_sizes(tmp_path):
    pytest.importorskip("PIL")  # an independent reader, to check the file is a real icon
    from PIL import Image
    target = tmp_path / "icon.ico"
    make_icon(SAMPLE / "assets" / "station.png", target)
    data = target.read_bytes()
    assert struct.unpack("<HHH", data[:6]) == (0, 1, 4)          # a classic icon with four sizes
    sizes = set(Image.open(target).info.get("sizes", set()))
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= sizes
    assert Image.open(target).size == (256, 256)


def test_make_icon_refuses_a_file_that_is_not_a_picture(tmp_path):
    bad = tmp_path / "notes.png"
    bad.write_text("not a picture", encoding="utf-8")
    with pytest.raises(export.ExportError, match="could not be read"):
        make_icon(bad, tmp_path / "icon.ico")


def test_export_passes_the_icon_to_the_program_build(doc, tmp_path):
    doc.set_icon(doc.import_asset(SAMPLE / "assets" / "station.png"))
    seen = {}

    def build(launcher, folder, name, work, icon=None):
        seen["icon"] = icon
        seen["bytes"] = icon.read_bytes()    # the icon file is removed after the export, so read it now
        (folder / f"{name}.exe").write_bytes(b"MZ")

    zip_path = export_game(doc.project, tmp_path / "Rainy.zip", build=build)
    assert seen["icon"].suffix == ".ico"
    assert seen["bytes"][:4] == b"\x00\x00\x01\x00"     # Windows icon header
    import zipfile
    from vnmaker.pak import unpack
    names = zipfile.ZipFile(zip_path).namelist()
    assert "Rainy_Station/game/game.pak" in names
    # the player window uses this copy, which is packed inside the archive
    archive = tmp_path / "zipped" / "Rainy_Station" / "game" / "game.pak"
    zipfile.ZipFile(zip_path).extract("Rainy_Station/game/game.pak", tmp_path / "zipped")
    unpacked = unpack(archive, tmp_path / "unpacked")
    assert (unpacked / doc.project.icon).is_file()


def test_export_without_an_icon_builds_with_the_default(doc, tmp_path):
    fake = _recording_build()
    export_game(doc.project, tmp_path / "Rainy.zip", build=fake)
    assert fake.icons[-1] is None


def test_a_missing_icon_file_falls_back_to_the_default(doc, tmp_path):
    doc.set_icon("assets/gone.png")
    fake = _recording_build()
    logs = []
    export_game(doc.project, tmp_path / "Rainy.zip", log=logs.append, build=fake)
    assert fake.icons[-1] is None
    assert any("missing" in line for line in logs)


def test_the_editor_has_the_game_icon_entries(doc):
    from PySide6.QtWidgets import QApplication
    from vnmaker.editor.window import MainWindow
    QApplication.instance() or QApplication([])
    window = MainWindow(doc)
    story_menu = next(a.menu() for a in window.menuBar().actions() if a.text().replace("&", "") == "Story")
    texts = [a.text() for a in story_menu.actions()]
    assert "Game icon…" in texts and "Remove game icon" in texts


def _recording_build():
    def build(launcher, folder, name, work, icon=None):
        build.icons.append(icon)
        (folder / f"{name}.exe").write_bytes(b"MZ")
    build.icons = []
    return build
