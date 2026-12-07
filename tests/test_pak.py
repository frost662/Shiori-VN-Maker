"""The game archive: packing, unpacking, safety, damage checks, and cleaning up after a play."""
import json
import struct

import pytest

from vnmaker.__main__ import main
from vnmaker.model import Block, Project
from vnmaker.pak import MAGIC, Pak, PakError, _safe_name, pack, run_packed, unpack


@pytest.fixture
def story_folder(tmp_path):
    folder = tmp_path / "story"
    (folder / "assets" / "backgrounds").mkdir(parents=True)
    p = Project(title="Pak")
    p.add_scene("start").blocks = [Block.new("say", text="Hello there.")]
    (folder / "story.vnproj").write_text(json.dumps(p.to_dict(), ensure_ascii=False), encoding="utf-8")
    (folder / "assets" / "backgrounds" / "night.png").write_bytes(b"\x89PNG-night")
    (folder / "assets" / "sound.ogg").write_bytes(b"OggS" * 50)
    return folder


def test_pack_then_unpack_gives_back_the_same_bytes(story_folder, tmp_path):
    archive = pack(story_folder, tmp_path / "out" / "game.pak")
    assert archive.read_bytes()[:4] == MAGIC
    back = unpack(archive, tmp_path / "back")
    assert (back / "story.vnproj").read_bytes() == (story_folder / "story.vnproj").read_bytes()
    assert (back / "assets" / "backgrounds" / "night.png").read_bytes() == b"\x89PNG-night"
    assert (back / "assets" / "sound.ogg").read_bytes() == b"OggS" * 50


def test_the_archive_is_readable_text_inside(story_folder, tmp_path):
    archive = pack(story_folder, tmp_path / "game.pak")
    assert b"Hello there." in archive.read_bytes()  # plain text, so it can be found and translated


def test_a_folder_without_a_story_cannot_be_packed(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(PakError, match="no story.vnproj"):
        pack(tmp_path / "empty", tmp_path / "x.pak")


@pytest.mark.parametrize("name", ["../evil.txt", "/abs.txt", "assets/../../evil", "C:x", "other.txt",
                                  "assets\\..\\x", "", "assets/"])
def test_unsafe_or_unknown_names_are_refused(name):
    assert not _safe_name(name)


def test_good_names_are_allowed():
    assert _safe_name("story.vnproj")
    assert _safe_name("assets/backgrounds/night.png")


def test_an_archive_with_a_bad_name_is_not_unpacked(tmp_path):
    index = json.dumps({"files": [{"path": "../escape.txt", "offset": 0, "size": 2}]}).encode()
    archive = tmp_path / "bad.pak"
    archive.write_bytes(MAGIC + struct.pack("<II", 1, len(index)) + index + b"hi")
    with pytest.raises(PakError, match="unexpected file"):
        unpack(archive, tmp_path / "dest")
    assert not (tmp_path / "escape.txt").exists()


def test_damaged_or_wrong_archives_are_reported(story_folder, tmp_path):
    archive = pack(story_folder, tmp_path / "game.pak")
    data = archive.read_bytes()
    cut = tmp_path / "cut.pak"
    cut.write_bytes(data[:-10])
    with pytest.raises(PakError, match="cut short"):
        Pak(cut)
    other = tmp_path / "other.pak"
    other.write_bytes(b"ZIPX" + data[4:])
    with pytest.raises(PakError, match="not a game archive"):
        Pak(other)
    newer = tmp_path / "newer.pak"
    newer.write_bytes(data[:4] + struct.pack("<I", 9) + data[8:])
    with pytest.raises(PakError, match="different version"):
        Pak(newer)
    with pytest.raises(PakError, match="missing"):
        Pak(tmp_path / "nope.pak")


def test_run_packed_plays_from_a_temporary_folder_then_removes_it(story_folder, tmp_path, monkeypatch):
    archive = pack(story_folder, tmp_path / "game.pak")
    seen = {}

    def fake_run(project_path):
        seen["path"] = project_path
        seen["exists_during"] = project_path.is_file()
        return 0

    monkeypatch.setattr("vnmaker.player.run", fake_run)
    assert run_packed(archive) == 0
    assert seen["exists_during"]
    assert not seen["path"].exists() and not seen["path"].parent.exists()


def test_run_packed_removes_the_folder_even_when_the_game_crashes(story_folder, tmp_path, monkeypatch):
    archive = pack(story_folder, tmp_path / "game.pak")
    seen = {}

    def crashing(project_path):
        seen["path"] = project_path
        raise RuntimeError("boom")

    monkeypatch.setattr("vnmaker.player.run", crashing)
    with pytest.raises(RuntimeError):
        run_packed(archive)
    assert not seen["path"].parent.exists()


def test_command_line_pack_and_unpack(story_folder, tmp_path, capsys):
    archive = tmp_path / "cli.pak"
    assert main(["pack", str(story_folder), str(archive)]) == 0
    assert archive.is_file()
    dest = tmp_path / "cli-out"
    assert main(["unpack", str(archive), str(dest)]) == 0
    assert (dest / "story.vnproj").is_file()
    assert (dest / "assets" / "sound.ogg").is_file()
    assert main(["unpack", str(tmp_path / "missing.pak"), str(tmp_path / "x")]) == 1
    assert "error:" in capsys.readouterr().err
