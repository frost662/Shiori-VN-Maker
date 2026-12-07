"""Game archives: one per kind, packing, unpacking, safety, damage checks, and cleaning up after a play."""
import json
import struct

import pytest

from vnmaker.__main__ import main
from vnmaker.model import Block, Project
from vnmaker.pak import MAGIC, Pak, PakError, _safe_name, pack_folder, run_packed, split_by_kind, unpack


@pytest.fixture
def story_folder(tmp_path):
    folder = tmp_path / "story"
    (folder / "assets" / "backgrounds").mkdir(parents=True)
    (folder / "assets" / "voice").mkdir()
    (folder / "assets" / "fonts").mkdir()
    p = Project(title="Pak")
    scene = p.add_scene("start")
    scene.blocks = [
        Block.new("bg", image="assets/backgrounds/night.png"),
        Block.new("music", file="assets/theme.ogg"),
        Block.new("sfx", file="assets/door.wav"),
        Block.new("say", text="Hello there."),
    ]
    (folder / "story.vnproj").write_text(json.dumps(p.to_dict(), ensure_ascii=False), encoding="utf-8")
    (folder / "assets" / "backgrounds" / "night.png").write_bytes(b"\x89PNG-night")
    (folder / "assets" / "theme.ogg").write_bytes(b"OggS-music")
    (folder / "assets" / "door.wav").write_bytes(b"RIFF-door")
    (folder / "assets" / "fonts" / "fancy.ttf").write_bytes(b"\x00\x01font")
    (folder / "assets" / "voice" / "mira_01.ogg").write_bytes(b"OggS-voice")
    return folder


def test_each_kind_gets_its_own_archive(story_folder, tmp_path):
    written = pack_folder(story_folder, tmp_path / "game")
    names = sorted(p.name for p in written)
    assert names == ["bgm.pak", "script.pak", "se.pak", "system.pak", "visual.pak", "voice.pak"]


def test_files_go_to_the_archive_for_their_kind(story_folder, tmp_path):
    pack_folder(story_folder, tmp_path / "game")
    contents = {p.name: set(Pak(p).files) for p in (tmp_path / "game").glob("*.pak")}
    assert contents["script.pak"] == {"story.vnproj"}
    assert contents["visual.pak"] == {"assets/backgrounds/night.png"}
    assert contents["bgm.pak"] == {"assets/theme.ogg"}
    assert contents["se.pak"] == {"assets/door.wav"}
    assert contents["voice.pak"] == {"assets/voice/mira_01.ogg"}
    assert contents["system.pak"] == {"assets/fonts/fancy.ttf"}


def test_unused_audio_is_a_sound_effect_and_empty_kinds_are_not_written(tmp_path):
    folder = tmp_path / "story"
    folder.mkdir()
    p = Project(title="Quiet")
    p.add_scene("start").blocks = [Block.new("say", text="Hi.")]
    (folder / "story.vnproj").write_text(json.dumps(p.to_dict()), encoding="utf-8")
    (folder / "assets").mkdir()
    (folder / "assets" / "spare.mp3").write_bytes(b"ID3")
    written = pack_folder(folder, tmp_path / "game")
    assert sorted(w.name for w in written) == ["script.pak", "se.pak"]


def test_unpacking_the_game_folder_gives_back_the_whole_story(story_folder, tmp_path):
    pack_folder(story_folder, tmp_path / "game")
    back = unpack(tmp_path / "game", tmp_path / "back")
    for rel in ("story.vnproj", "assets/backgrounds/night.png", "assets/theme.ogg", "assets/door.wav",
                "assets/fonts/fancy.ttf", "assets/voice/mira_01.ogg"):
        assert (back / rel).read_bytes() == (story_folder / rel).read_bytes(), rel


def test_packing_again_replaces_old_archives(story_folder, tmp_path):
    game = tmp_path / "game"
    pack_folder(story_folder, game)
    (game / "old_extra.pak").write_bytes(b"left over")
    (story_folder / "assets" / "voice" / "mira_01.ogg").unlink()
    pack_folder(story_folder, game)
    assert not (game / "old_extra.pak").exists()
    assert not (game / "voice.pak").exists()  # no voice files now, so no voice archive


def test_the_archives_are_readable_text_inside(story_folder, tmp_path):
    pack_folder(story_folder, tmp_path / "game")
    assert b"Hello there." in (tmp_path / "game" / "script.pak").read_bytes()


def test_a_folder_without_a_story_cannot_be_packed(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(PakError, match="no story.vnproj"):
        pack_folder(tmp_path / "empty", tmp_path / "out")


def test_split_by_kind_is_the_same_for_the_same_story(story_folder):
    project = Project.load(story_folder / "story.vnproj")
    names = ["story.vnproj", "assets/theme.ogg", "assets/door.wav"]
    groups = split_by_kind(project, names)
    assert groups["bgm"] == ["assets/theme.ogg"] and groups["se"] == ["assets/door.wav"]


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
    pack_folder(story_folder, tmp_path / "game")
    data = (tmp_path / "game" / "script.pak").read_bytes()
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
    empty = tmp_path / "empty-dir"
    empty.mkdir()
    with pytest.raises(PakError, match="no game archives"):
        unpack(empty, tmp_path / "x")


def test_run_packed_plays_from_a_temporary_folder_then_removes_it(story_folder, tmp_path, monkeypatch):
    pack_folder(story_folder, tmp_path / "game")
    seen = {}

    def fake_run(project_path, save_dir=None):
        seen["path"] = project_path
        seen["exists_during"] = project_path.is_file()
        seen["art_during"] = (project_path.parent / "assets" / "backgrounds" / "night.png").is_file()
        return 0

    monkeypatch.setattr("vnmaker.player.run", fake_run)
    assert run_packed(tmp_path / "game") == 0
    assert seen["exists_during"] and seen["art_during"]
    assert not seen["path"].exists() and not seen["path"].parent.exists()


def test_run_packed_removes_the_folder_even_when_the_game_crashes(story_folder, tmp_path, monkeypatch):
    pack_folder(story_folder, tmp_path / "game")
    seen = {}

    def crashing(project_path, save_dir=None):
        seen["path"] = project_path
        raise RuntimeError("boom")

    monkeypatch.setattr("vnmaker.player.run", crashing)
    with pytest.raises(RuntimeError):
        run_packed(tmp_path / "game")
    assert not seen["path"].parent.exists()


def test_command_line_pack_and_unpack(story_folder, tmp_path, capsys):
    game = tmp_path / "cli-game"
    assert main(["pack", str(story_folder), str(game)]) == 0
    assert "script.pak" in capsys.readouterr().out
    dest = tmp_path / "cli-out"
    assert main(["unpack", str(game), str(dest)]) == 0
    assert (dest / "story.vnproj").is_file()
    assert (dest / "assets" / "theme.ogg").is_file()
    assert main(["unpack", str(tmp_path / "missing.pak"), str(tmp_path / "x")]) == 1
    assert "error:" in capsys.readouterr().err
