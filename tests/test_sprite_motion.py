"""Precise sprite placement (height, size, mirror), enter/speaker/standalone effects."""
import math

import pytest

from vnmaker.effects import EFFECTS, offset, valid_effect
from vnmaker.engine import StageEntry, StoryEngine
from vnmaker.model import Block, Project, validate
from vnmaker.render import Renderer


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def make_project() -> Project:
    p = Project(title="Motion")
    p.add_character("mira", "Mira", "#ff8899")
    p.add_character("kai", "Kai", "#88aaff")
    s = p.add_scene("start")
    s.blocks = [
        Block.new("show", char="mira", sprite="default", pos=0.3, lift=20, scale=150, flip=True, effect="pop"),
        Block.new("say", speaker="mira", text="Hi.", talk_effect="bounce"),
        Block.new("effect", char="mira", kind="shake", ms=800),
        Block.new("say", speaker="kai", text="Nothing here."),
    ]
    return p


# -- the animation curves ---------------------------------------------------

def test_every_effect_is_known_and_none_is_valid():
    assert set(EFFECTS) == {"shake", "pop", "bounce", "jump"}
    assert valid_effect("none") and valid_effect("pop")
    assert not valid_effect("spin")


@pytest.mark.parametrize("kind", sorted(EFFECTS))
def test_effects_start_and_finish_at_rest(kind):
    assert offset(kind, 0.0) == pytest.approx((0.0, 0.0, 1.0), abs=1e-9)
    ex, ey, es = offset(kind, 1.0)
    assert ex == pytest.approx(0.0, abs=1e-9) and ey == pytest.approx(0.0, abs=1e-9)
    assert es == pytest.approx(1.0, abs=1e-9)


def test_shake_moves_sideways_only_and_dies_away():
    moves = [abs(offset("shake", t / 20)[0]) for t in range(21)]
    assert max(moves) > 0.005
    assert moves[-1] == pytest.approx(0.0, abs=1e-9)
    assert all(offset("shake", t / 20)[1] == 0 for t in range(21))


def test_pop_grows_then_springs_back_and_jump_lifts_up():
    assert offset("pop", 0.5)[2] == pytest.approx(1.12)
    assert offset("jump", 0.5)[1] == pytest.approx(0.09)
    assert all(offset("jump", t / 10)[1] >= 0 for t in range(11))


def test_out_of_range_progress_is_clamped():
    assert offset("pop", -3) == offset("pop", 0)
    assert offset("pop", 9) == offset("pop", 1)


# -- the engine ------------------------------------------------------------

def test_show_stores_height_size_and_mirror_as_fractions():
    eng = StoryEngine(make_project())
    eng.start()
    entry = eng.stage["mira"]
    assert isinstance(entry, StageEntry)
    assert entry.lift == pytest.approx(0.20)
    assert entry.scale == pytest.approx(1.5)
    assert entry.flip is True
    assert entry.pos == pytest.approx(0.3)


def test_show_then_speaker_then_standalone_effects_are_queued_in_order():
    eng = StoryEngine(make_project())
    eng.start()  # show (pop) runs, then say (bounce on the speaker) stops the story
    assert eng.drain_effects() == [("mira", "pop", 500), ("mira", "bounce", 500)]
    eng.advance()  # effect step is silent, the next line is Kai's (no effect)
    assert eng.drain_effects() == [("mira", "shake", 800)]
    assert eng.drain_effects() == []  # drained once


def test_preview_does_not_leak_effects_into_the_live_queue():
    eng = StoryEngine(make_project())
    eng.start()
    eng.drain_effects()
    eng.preview("start", 2)
    assert eng.drain_effects() == []


def test_snapshot_keeps_the_new_stage_fields_and_old_saves_still_load():
    project = make_project()
    eng = StoryEngine(project)
    eng.start()
    snap = eng.snapshot()
    stage = snap["stage"]["mira"]
    assert stage["lift"] == pytest.approx(0.2) and stage["scale"] == pytest.approx(1.5) and stage["flip"] is True

    other = StoryEngine(project)
    other.restore(snap)
    assert other.stage["mira"].flip is True
    assert other.stage["mira"].scale == pytest.approx(1.5)

    # A save written before these fields existed still restores with the default look.
    old = dict(snap)
    old["stage"] = {"mira": {"sprite": "default", "pos": 0.3}}
    third = StoryEngine(project)
    third.restore(old)
    assert third.stage["mira"] == StageEntry("default", 0.3, 0.0, 1.0, False)


def test_restoring_a_save_does_not_replay_effects():
    project = make_project()
    eng = StoryEngine(project)
    eng.start()
    snap = eng.snapshot()
    other = StoryEngine(project)
    other.restore(snap)
    assert other.drain_effects() == []


def test_show_without_new_fields_keeps_the_old_look():
    p = Project(title="Plain")
    p.add_character("mira", "Mira", "#ff8899")
    s = p.add_scene("start")
    s.blocks = [Block.new("show", char="mira", sprite="default", pos="center"), Block.new("say", text="x")]
    eng = StoryEngine(p)
    eng.start()
    assert eng.stage["mira"] == StageEntry("default", "center", 0.0, 1.0, False)
    assert eng.drain_effects() == []


# -- validation -------------------------------------------------------------

def _problems(project):
    return [(pr.level, pr.message) for pr in validate(project)]


def test_bad_size_effect_and_target_are_reported():
    p = make_project()
    p.scenes["start"].blocks.append(Block.new("show", char="mira", sprite="default", pos="center", scale=0))
    p.scenes["start"].blocks.append(Block.new("show", char="mira", sprite="default", pos="center", effect="spin"))
    p.scenes["start"].blocks.append(Block.new("effect", char="nobody", kind="shake", ms=500))
    p.scenes["start"].blocks.append(Block.new("effect", char="mira", kind="wobble", ms=500))
    messages = [m for _, m in _problems(p)]
    assert any("Size must be more than 0%" in m for m in messages)
    assert any("Unknown effect 'spin'" in m for m in messages)
    assert any("Effect on unknown character 'nobody'" in m for m in messages)
    assert any("Unknown effect 'wobble'" in m for m in messages)


def test_the_good_story_has_no_effect_problems():
    assert not [m for _, m in _problems(make_project()) if "ffect" in m or "Size" in m]


# -- placement ----------------------------------------------------------------

def test_negative_height_moves_the_character_down(qapp):
    p = Project(title="Down", width=1000, height=500)
    p.add_character("mira", "Mira", "#ff8899")
    r = Renderer(p)
    down = r.sprite_rect("mira", StageEntry("none", 0.5, lift=-0.5))
    assert down.bottom() == pytest.approx(750)  # half a screen below the bottom edge


def test_placeholder_sprite_moves_up_and_shrinks_with_height_and_size(qapp):
    p = Project(title="Place", width=1000, height=500)
    p.add_character("mira", "Mira", "#ff8899")
    r = Renderer(p)
    base = r.sprite_rect("mira", StageEntry("none", 0.5))
    lifted = r.sprite_rect("mira", StageEntry("none", 0.5, lift=0.2))
    small = r.sprite_rect("mira", StageEntry("none", 0.5, scale=0.5))
    assert base.bottom() == pytest.approx(500)
    assert lifted.bottom() == pytest.approx(400)
    assert small.width() == pytest.approx(base.width() / 2)
    assert small.bottom() == pytest.approx(500)  # grows and shrinks from the feet


def test_effect_motion_moves_the_sprite_for_one_frame(qapp):
    p = Project(title="Move", width=1000, height=500)
    p.add_character("mira", "Mira", "#ff8899")
    r = Renderer(p)
    entry = StageEntry("none", 0.5)
    still = r.sprite_rect("mira", entry)
    jumped = r.sprite_rect("mira", entry, motion=(0.0, 0.09, 1.0))
    assert jumped.bottom() == pytest.approx(still.bottom() - 0.09 * 500)
    sideways = r.sprite_rect("mira", entry, motion=(0.02, 0.0, 1.0))
    assert sideways.center().x() == pytest.approx(still.center().x() + 0.02 * 1000)
    assert math.isclose(r.sprite_rect("mira", entry, motion=(0, 0, 1.12)).width(), still.width() * 1.12)


def test_inspector_edits_size_height_mirror_and_effects(qapp, tmp_path):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QSpinBox

    from vnmaker.editor.document import Document
    from vnmaker.editor.inspector import BlockInspector

    project = make_project()
    project.root = tmp_path
    doc = Document(project, tmp_path / "story.vnproj")
    ins = BlockInspector(doc)

    ins.set_block("start", 0)  # the show step: Across 30, Height 20, Size 150
    boxes = {box.value(): box for box in ins.findChildren(QSpinBox)}
    boxes[150].setValue(200)
    boxes[20].setValue(35)
    mirror = [c for c in ins.findChildren(QCheckBox) if c.text() == "Mirror sideways"][0]
    mirror.setChecked(False)
    effect = [c for c in ins.findChildren(QComboBox) if c.findText("Shake") >= 0][-1]
    effect.setCurrentIndex(effect.findData("bounce"))
    show = project.scenes["start"].blocks[0]
    assert show.get("scale") == 200
    assert show.get("lift") == 35
    assert show.get("flip") is False
    assert show.get("effect") == "bounce"

    ins.set_block("start", 2)  # the standalone effect step
    ms = [b for b in ins.findChildren(QSpinBox) if b.suffix() == " ms"][0]
    ms.setValue(1200)
    assert project.scenes["start"].blocks[2].get("ms") == 1200
    assert project.scenes["start"].blocks[2].get("kind") == "shake"

    ins.set_block("start", 1)  # the speaker's line
    talk = [c for c in ins.findChildren(QComboBox) if c.findText("Pop") >= 0][0]
    talk.setCurrentIndex(talk.findData("pop"))
    assert project.scenes["start"].blocks[1].get("talk_effect") == "pop"
