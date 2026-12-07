"""The Voice step: a voice clip played when the step is reached, packed into voice.pak."""
import json

import pytest

from vnmaker.engine import SayEvent, StoryEngine
from vnmaker.model import Block, Project, validate
from vnmaker.pak import pack_folder, split_by_kind, Pak
from vnmaker.editor.blocks import describe


def make_project() -> Project:
    p = Project(title="Voice")
    p.add_character("mira", "Mira", "#ff8899")
    s = p.add_scene("start")
    s.blocks = [
        Block.new("voice", file="assets/voice/mira_01.ogg"),
        Block.new("say", speaker="mira", text="Hello."),
        Block.new("voice", file="assets/voice/mira_02.ogg"),
        Block.new("say", speaker="mira", text="Goodbye."),
        Block.new("voice", file=""),
        Block.new("say", text="No clip here."),
    ]
    return p


def test_a_voice_step_queues_its_clip_when_reached():
    eng = StoryEngine(make_project())
    ev = eng.start()
    assert isinstance(ev, SayEvent) and ev.text == "Hello."
    assert eng.drain_voice() == ["assets/voice/mira_01.ogg"]
    assert eng.drain_voice() == []  # drained once


def test_each_clip_is_queued_in_order_as_the_story_goes():
    eng = StoryEngine(make_project())
    eng.start()
    eng.drain_voice()
    eng.advance()
    assert eng.drain_voice() == ["assets/voice/mira_02.ogg"]


def test_a_voice_step_with_no_clip_queues_nothing():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    eng.advance()
    eng.drain_voice()
    eng.advance()  # the empty voice step, then "No clip here."
    assert eng.drain_voice() == []


def test_the_preview_does_not_play_voice():
    eng = StoryEngine(make_project())
    eng.start()
    eng.drain_voice()
    eng.preview("start", 2)
    assert eng.drain_voice() == []


def test_a_restored_game_does_not_replay_the_clip_it_was_on():
    eng = StoryEngine(make_project())
    eng.start()
    snap = eng.snapshot()
    other = StoryEngine(make_project())
    other.restore(snap)
    assert other.drain_voice() == []


def test_a_missing_voice_file_is_reported(tmp_path):
    project = make_project()
    project.root = tmp_path
    problems = [pr.message for pr in validate(project, check_assets=True)]
    assert any("Voice" in m and "mira_01.ogg" in m for m in problems)


def test_the_step_reads_naturally_in_the_editor():
    assert describe(make_project(), Block.new("voice", file="assets/voice/mira_01.ogg")) == "Voice: mira_01.ogg"
    assert describe(make_project(), Block.new("voice", file="")) == "Voice clip (none chosen)"


def test_voice_clips_go_to_voice_pak_wherever_they_are():
    project = make_project()
    names = ["story.vnproj", "assets/voice/mira_01.ogg", "assets/voice/mira_02.ogg"]
    groups = split_by_kind(project, names)
    assert groups["voice"] == ["assets/voice/mira_01.ogg", "assets/voice/mira_02.ogg"]


def test_a_voice_clip_outside_the_voice_folder_still_goes_to_voice_pak():
    project = Project(title="Odd")
    project.add_scene("start").blocks = [Block.new("voice", file="assets/lines/hello.wav")]
    groups = split_by_kind(project, ["story.vnproj", "assets/lines/hello.wav"])
    assert groups["voice"] == ["assets/lines/hello.wav"]
    assert groups["se"] == []


def test_packing_puts_voice_in_voice_pak(tmp_path):
    folder = tmp_path / "story"
    (folder / "assets" / "voice").mkdir(parents=True)
    project = make_project()
    (folder / "story.vnproj").write_text(json.dumps(project.to_dict()), encoding="utf-8")
    (folder / "assets" / "voice" / "mira_01.ogg").write_bytes(b"OggS-1")
    (folder / "assets" / "voice" / "mira_02.ogg").write_bytes(b"OggS-2")
    pack_folder(folder, tmp_path / "game")
    assert set(Pak(tmp_path / "game" / "voice.pak").files) == {
        "assets/voice/mira_01.ogg", "assets/voice/mira_02.ogg"}


def test_the_audio_player_is_silent_and_safe_without_sound(tmp_path):
    from vnmaker.player import Audio

    audio = Audio(make_project())
    audio.enabled = False
    audio.play_voice("assets/voice/mira_01.ogg")  # does nothing, does not raise
    assert audio._voice_fx is None


def test_the_inspector_shows_the_voice_clip_row(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QLabel

    from vnmaker.editor.document import Document
    from vnmaker.editor.inspector import BlockInspector

    QApplication.instance() or QApplication([])
    work = tmp_path / "story"
    work.mkdir()
    project = make_project()
    project.root = work
    doc = Document(project, work / "story.vnproj")
    ins = BlockInspector(doc)
    ins.set_block("start", 0)
    labels = [label.text() for label in ins.findChildren(QLabel)]
    assert "Voice clip" in labels
