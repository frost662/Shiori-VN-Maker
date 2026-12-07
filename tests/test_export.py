"""Exporting a story as a game zip: the Ren'Py-style folder, and that it works without the editor."""
import os
import shutil
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from vnmaker import export  # noqa: E402
from vnmaker.editor.document import Document  # noqa: E402
from vnmaker.export import ExportError, export_game, make_zip, safe_name  # noqa: E402
from vnmaker.pak import unpack
from vnmaker.model import Project  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "rainy_station"
GAME = "Rainy_Station/"


@pytest.fixture
def story(tmp_path):
    work = tmp_path / "story"
    shutil.copytree(SAMPLE, work)
    (work / "assets" / "backgrounds").mkdir()  # a sub folder, as authors make them
    shutil.copy(work / "assets" / "station.png", work / "assets" / "backgrounds" / "night.png")
    return Document.open(work / "story.vnproj")


def fake_build(launcher, folder, name, work, icon=None):
    """Stands in for PyInstaller: puts the one exe where the real build would."""
    fake_build.launchers.append(Path(launcher).read_text(encoding="utf-8"))
    fake_build.icons.append(icon)
    (folder / f"{name}.exe").write_bytes(b"MZ")


fake_build.launchers = []
fake_build.icons = []


def unzip(zip_path, into):
    zipfile.ZipFile(zip_path).extractall(into)
    return into / "Rainy_Station"


def test_titles_become_safe_names():
    assert safe_name("Rainy Station") == "Rainy_Station"
    assert safe_name("  Ön: a/b?  ") == "Ön_a_b"  # letters of any language are kept
    assert safe_name("!!!") == "game"


def test_the_zip_opens_to_the_renpy_style_folder(story, tmp_path):
    zip_path = export_game(story.project, tmp_path / "out" / "Rainy.zip", build=fake_build)
    names = set(zipfile.ZipFile(zip_path).namelist())
    assert GAME + "Rainy_Station.exe" in names        # the program, next to the game folder
    assert not any("_internal" in n for n in names), "no loose library folder beside the exe"
    assert GAME + "game/script.pak" in names          # the story, in its own archive
    assert GAME + "game/visual.pak" in names          # pictures in another
    assert not any(n.startswith(GAME + "game/assets") for n in names), "no loose pictures or sounds"
    assert not any(n.endswith("story.vnproj") for n in names), "the story is inside the archive"
    assert not any(n.startswith(GAME + "code/") for n in names), "no loose code folder"
    assert GAME + "Play.bat" not in names
    assert not any("__pycache__" in n for n in names)


def test_the_launcher_is_only_the_player_not_the_editor(story, tmp_path):
    fake_build.launchers.clear()
    export_game(story.project, tmp_path / "Rainy.zip", build=fake_build)
    text = fake_build.launchers[-1]
    compile(text, "launch.py", "exec")                 # valid Python
    assert "from vnmaker.pak import run_packed" in text
    assert "run_packed(GAME, SAVES)" in text
    assert "SAVES = HERE / \"saves\"" in text
    assert "vnmaker.editor" not in text
    assert 'Path(sys.executable).resolve().parent' in text  # the game folder beside the exe
    assert 'HERE / "game"' in text


def test_export_does_not_move_or_change_the_open_story(story, tmp_path):
    root_before = story.project.root
    export_game(story.project, tmp_path / "Rainy.zip", build=fake_build)
    assert story.project.root == root_before


def test_the_exported_story_loads_and_matches_the_editor(story, tmp_path):
    zip_path = export_game(story.project, tmp_path / "Rainy.zip", build=fake_build)
    game = unzip(zip_path, tmp_path / "unzipped") / "game"
    unpacked = unpack(game, tmp_path / "unpacked")
    loaded = Project.load(unpacked / "story.vnproj")
    assert loaded.title == story.project.title
    assert sorted(loaded.scenes) == sorted(story.project.scenes)
    assert loaded.start == story.project.start
    assert (unpacked / "assets" / "backgrounds" / "night.png").exists()


def test_export_stops_without_pyinstaller_and_writes_nothing(story, tmp_path, monkeypatch):
    monkeypatch.setattr(export, "pyinstaller_available", lambda: False)
    zip_path = tmp_path / "Rainy.zip"
    with pytest.raises(ExportError, match="PyInstaller is not installed"):
        export_game(story.project, zip_path)
    assert not zip_path.exists()


def test_make_zip_keeps_the_game_folder_as_the_top_level(tmp_path):
    folder = tmp_path / "Game"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "a.txt").write_text("hi", encoding="utf-8")
    zip_path = tmp_path / "Game.zip"
    make_zip(folder, zip_path)
    assert zipfile.ZipFile(zip_path).namelist() == ["Game/sub/a.txt"]


@pytest.mark.skipif(os.environ.get("VNMAKER_SLOW_TESTS") != "1",
                    reason="builds a real program with PyInstaller; set VNMAKER_SLOW_TESTS=1 to run")
def test_a_program_is_built_into_the_game_folder(story, tmp_path):
    zip_path = export_game(story.project, tmp_path / "Rainy.zip")
    names = zipfile.ZipFile(zip_path).namelist()
    exe = GAME + ("Rainy_Station.exe" if os.name == "nt" else "Rainy_Station")
    assert exe in names
    assert not any(n.startswith(GAME + "_internal/") for n in names)
    assert GAME + "game/script.pak" in names


def test_the_editor_has_the_export_entry(story):
    from PySide6.QtWidgets import QApplication
    from vnmaker.editor.window import MainWindow
    QApplication.instance() or QApplication([])
    window = MainWindow(story)
    texts = [a.text() for a in window.menuBar().actions()[0].menu().actions()]
    assert "&Export game…" in texts


def test_the_export_reports_back_on_the_editor_thread(story, tmp_path, monkeypatch):
    """Regression: the result used to be shown from the worker thread, which froze the editor."""
    import time
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
    from vnmaker.editor import export_ui
    from vnmaker.editor.window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(story)
    out = tmp_path / "Rainy.zip"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(out), "")))

    def quick_export(project, zip_path, log=lambda _m: None, build=None):  # no PyInstaller needed
        log("Making the zip")
        Path(zip_path).write_bytes(b"zip")
        return zip_path
    monkeypatch.setattr(export_ui, "export_game", quick_export)

    shown = []

    def record(*args, **kwargs):
        shown.append(QThread.currentThread() == app.thread())
    monkeypatch.setattr(QMessageBox, "information", staticmethod(record))
    failures = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: failures.append(a[2])))
    export_ui.export_story(window, story.project)
    deadline = time.time() + 15
    while not shown and time.time() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert not failures, failures
    assert shown == [True], "the result was shown from a background thread"
    assert out.exists()
