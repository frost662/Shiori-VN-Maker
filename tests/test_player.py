from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from vnmaker.engine import ChoiceEvent, EndEvent, SayEvent  # noqa: E402
from vnmaker.model import Project  # noqa: E402
from vnmaker.player import VNPlayer  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "rainy_station" / "story.vnproj"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def player(app, tmp_path):
    if not SAMPLE.exists():
        pytest.skip("run tools/make_sample.py first")
    p = VNPlayer(Project.load(SAMPLE), save_dir=tmp_path / "saves")
    p.resize(960, 540)
    p.show()
    yield p
    p.close()


def finish_line(player):
    """Click once to complete the typewriter, once more to move on."""
    player._advance()
    player._advance()


def test_title_then_start(player):
    assert player.mode == "title"
    assert [a for _r, a in player._buttons] == ["start", "load", "extra", "settings", "help", "quit"]
    player._press_button("start")
    assert player.mode == "game"
    assert isinstance(player.story_event, SayEvent)
    assert not player.grab().isNull()


def test_typewriter_click_completes_line_first(player):
    player._press_button("start")
    first = player.story_event
    assert player._shown < len(first.text)
    player._advance()
    assert player.story_event is first and player._shown == len(first.text)
    player._advance()
    assert player.story_event is not first


def test_full_playthrough_reaches_end(player):
    player._press_button("start")
    while isinstance(player.story_event, SayEvent):
        finish_line(player)
    assert isinstance(player.story_event, ChoiceEvent)
    assert len(player._buttons) == 2
    player._choose(0)  # umbrella
    while isinstance(player.story_event, SayEvent):
        finish_line(player)
    assert isinstance(player.story_event, ChoiceEvent)
    player._choose(0)  # honest -> trust high enough for good ending
    while isinstance(player.story_event, SayEvent):
        finish_line(player)
    assert isinstance(player.story_event, EndEvent)
    assert player.engine.variables["trust"] >= 4
    player._advance()
    assert player.mode == "title"


def test_save_and_load_roundtrip(player):
    player._press_button("start")
    finish_line(player)  # now on the second line of dialogue
    expected = player.story_event
    assert isinstance(expected, SayEvent)
    assert player.save_slot("1")
    finish_line(player)  # moves on to the choice
    assert isinstance(player.story_event, ChoiceEvent)
    assert player.load_slot("1")
    assert isinstance(player.story_event, SayEvent)
    assert player.story_event.text == expected.text
    assert player._shown == len(expected.text)


def test_load_empty_slot_is_harmless(player):
    player._press_button("start")
    before = player.story_event
    assert not player.load_slot("7")
    assert player.story_event is before


def test_missing_assets_do_not_crash(app, tmp_path):
    project = Project.load(SAMPLE)
    project.root = tmp_path  # none of the images exist here
    p = VNPlayer(project, save_dir=tmp_path / "saves")
    p.resize(800, 450)
    p.show()
    p._press_button("start")
    for _ in range(3):
        finish_line(p)
    assert not p.grab().isNull()
    p.close()


def test_skip_stops_at_choice(player):
    player._press_button("start")
    player.skip = True
    for _ in range(200):
        player._tick()
        if isinstance(player.story_event, ChoiceEvent):
            break
        import time

        time.sleep(0.01)
    assert isinstance(player.story_event, ChoiceEvent)
    assert player.skip is False


def test_a_sprite_effect_animates_and_then_settles(app, tmp_path):
    import time

    from vnmaker.model import Block

    project = Project(title="Motion")
    project.add_character("mira", "Mira", "#ff8899")
    scene = project.add_scene("start")
    scene.blocks = [
        Block.new("show", char="mira", sprite="default", pos="center", effect="pop"),
        Block.new("say", speaker="mira", text="Hi."),
    ]
    player = VNPlayer(project, save_dir=tmp_path / "saves")
    player.resize(960, 540)
    player.show()
    try:
        player.new_game()
        assert player._motions, "the show step's pop effect should be queued for the player"
        cid, kind, ms, started = player._motions[0]
        assert (cid, kind) == ("mira", "pop")
        dx, dy, scale = player._motion("mira", started + ms / 2000)  # halfway through
        assert scale == pytest.approx(1.12)
        assert player._motion("mira", started + ms / 1000 + 0.05) == (0.0, 0.0, 1.0)
        player.grab()  # paints a frame with the effect in it without error
        player._motions = [(cid, kind, ms, time.monotonic() - 10)]
        player._tick()
        assert player._motions == []  # finished effects are dropped
    finally:
        player.close()
