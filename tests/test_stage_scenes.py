"""Characters on stage belong to the scene that shows them."""

from vnmaker.engine import SayEvent, StoryEngine
from vnmaker.model import Block, Project


def make_project() -> Project:
    p = Project(title="Stage")
    p.add_character("ema", "Ema", "#ffffff")
    p.characters["ema"].sprites["a"] = "assets/a.png"
    one = p.add_scene("one")
    one.blocks = [
        Block.new("bg", image="assets/room.png"),
        Block.new("show", char="ema", sprite="a", pos="left"),
        Block.new("say", speaker="ema", text="Hi."),
        Block.new("jump", goto="two"),
    ]
    two = p.add_scene("two")
    two.blocks = [Block.new("say", text="Alone now."), Block.new("jump", goto="three")]
    three = p.add_scene("three")
    three.blocks = [
        Block.new("show", char="ema", sprite="a", pos="right"),
        Block.new("say", text="Back again."),
        Block.new("hide", char="ema"),
        Block.new("say", text="Gone."),
        Block.new("end"),
    ]
    return p


def test_character_does_not_carry_into_the_next_scene():
    eng = StoryEngine(make_project())
    eng.start()  # "Hi." in scene one
    ev = eng.advance()  # the jump, then "Alone now." in scene two
    assert isinstance(ev, SayEvent) and ev.text == "Alone now."
    assert eng.state.stage == {}


def test_background_still_carries_into_the_next_scene():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    eng.advance()  # scene three
    assert eng.state.bg == "assets/room.png"


def test_show_in_a_later_scene_works_and_hide_removes_it():
    eng = StoryEngine(make_project())
    eng.start()  # "Hi."
    eng.advance()  # "Alone now." in scene two
    eng.advance()  # jump to scene three: show, then "Back again."
    assert list(eng.state.stage) == ["ema"]
    assert eng.state.stage["ema"].pos == "right"
    eng.advance()  # hide, then "Gone."
    assert eng.state.stage == {}


def test_choice_into_another_scene_clears_the_stage():
    p = make_project()
    p.scenes["one"].blocks = [
        Block.new("show", char="ema", sprite="a", pos="left"),
        Block.new("choice", prompt="Where?", options=[{"text": "Go", "goto": "two"}]),
    ]
    eng = StoryEngine(p)
    eng.start()
    assert list(eng.state.stage) == ["ema"]
    eng.choose(0)
    assert eng.state.scene == "two"
    assert eng.state.stage == {}


def test_choice_to_a_step_of_the_same_scene_keeps_the_stage():
    p = make_project()
    p.scenes["one"].blocks = [
        Block.new("show", char="ema", sprite="a", pos="left"),
        Block.new("choice", prompt="Q", options=[{"text": "Next", "goto": "one", "step": "next"}]),
        Block.new("say", speaker="ema", text="Same scene."),
    ]
    eng = StoryEngine(p)
    eng.start()
    ev = eng.choose(0)
    assert ev.text == "Same scene."
    assert list(eng.state.stage) == ["ema"]
