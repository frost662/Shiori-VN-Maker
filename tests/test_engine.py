import pytest

from vnmaker.engine import (
    ChoiceEvent,
    EndEvent,
    SayEvent,
    StoryEngine,
    StoryError,
    compare,
)
from vnmaker.model import Block, Project, ProjectError, validate


def make_project() -> Project:
    p = Project(title="Test")
    p.add_character("ann", "Ann", "#ff0000")
    p.characters["ann"].sprites["happy"] = "assets/ann_happy.png"
    p.variables["trust"] = 0
    s = p.add_scene("start")
    s.blocks = [
        Block.new("bg", image="assets/room.png"),
        Block.new("show", char="ann", sprite="happy", pos="left"),
        Block.new("say", speaker="ann", text="Hello, trust is {trust}."),
        Block.new(
            "choice",
            prompt="What now?",
            options=[
                {"text": "Be kind", "goto": "kind"},
                {"text": "Be rude", "goto": "rude"},
                {
                    "text": "Secret",
                    "goto": "kind",
                    "cond": {"var": "trust", "cmp": ">=", "value": 5},
                },
            ],
        ),
    ]
    k = p.add_scene("kind")
    k.blocks = [
        Block.new("set", var="trust", op="+", value=3),
        Block.new("say", speaker="", text="You were kind. trust={trust}"),
        Block.new("jump", goto="finale"),
    ]
    r = p.add_scene("rude")
    r.blocks = [Block.new("say", speaker="ann", text="Ouch."), Block.new("end")]
    f = p.add_scene("finale")
    f.blocks = [
        Block.new("if", var="trust", cmp=">=", value=3, goto="good"),
        Block.new("say", text="never shown"),
    ]
    g = p.add_scene("good")
    g.blocks = [Block.new("say", text="Good ending.")]
    return p


def test_walkthrough_kind_path():
    eng = StoryEngine(make_project())
    ev = eng.start()
    assert isinstance(ev, SayEvent)
    assert ev.text == "Hello, trust is 0."
    assert ev.speaker == "Ann" and ev.color == "#ff0000"
    assert eng.state.bg == "assets/room.png"
    assert eng.stage["ann"].sprite == "happy"

    ev = eng.advance()
    assert isinstance(ev, ChoiceEvent)
    assert [o.text for o in ev.options] == ["Be kind", "Be rude"]  # secret hidden
    assert ev.prompt == "What now?"

    ev = eng.choose(0)
    assert ev.text == "You were kind. trust=3"
    ev = eng.advance()  # jumps to finale, if-jumps to good
    assert ev.text == "Good ending."
    assert isinstance(eng.advance(), EndEvent)  # fell off the end of the scene


def test_rude_path_ends():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    ev = eng.choose(1)
    assert ev.text == "Ouch."
    assert isinstance(eng.advance(), EndEvent)
    assert isinstance(eng.advance(), EndEvent)  # stays ended


def test_conditional_option_appears():
    p = make_project()
    p.variables["trust"] = 5
    eng = StoryEngine(p)
    eng.start()
    ev = eng.advance()
    assert len(ev.options) == 3


def test_save_and_restore_mid_story():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    eng.choose(0)
    snap = eng.snapshot()

    other = StoryEngine(make_project())
    ev = other.restore(snap)
    assert ev.text == "You were kind. trust=3"
    assert other.variables["trust"] == 3
    assert other.stage == {}  # "kind" is a new scene, so Ann has left the stage
    assert other.advance().text == "Good ending."
    assert other.state.backlog[-1] == ("", "Good ending.")


def test_restore_a_choice():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    snap = eng.snapshot()
    other = StoryEngine(make_project())
    ev = other.restore(snap)
    assert isinstance(ev, ChoiceEvent)
    assert other.choose(1).text == "Ouch."


def test_hide_removes_from_stage():
    p = make_project()
    p.scenes["start"].blocks.insert(2, Block.new("hide", char="ann"))
    eng = StoryEngine(p)
    eng.start()
    assert "ann" not in eng.stage


def test_sfx_queue_drains():
    p = make_project()
    p.scenes["start"].blocks.insert(0, Block.new("sfx", file="assets/ding.wav"))
    eng = StoryEngine(p)
    eng.start()
    assert eng.drain_sfx() == ["assets/ding.wav"]
    assert eng.drain_sfx() == []


def test_infinite_loop_is_caught():
    p = Project()
    s = p.add_scene("a")
    s.blocks = [Block.new("jump", goto="a")]
    with pytest.raises(StoryError, match="loops forever"):
        StoryEngine(p).start()


def test_unknown_scene_is_reported():
    p = Project()
    p.add_scene("a").blocks = [Block.new("jump", goto="nope")]
    with pytest.raises(StoryError, match="nope"):
        StoryEngine(p).start()


def test_variable_math_and_strings():
    p = Project()
    p.variables["name"] = "Sam"
    p.variables["n"] = "2"
    s = p.add_scene("a")
    s.blocks = [
        Block.new("set", var="n", op="+", value=3),
        Block.new("set", var="name", op="+", value="!"),
        Block.new("set", var="flag", op="=", value="true"),
        Block.new("say", text="{name} {n} {flag} {missing}"),
    ]
    ev = StoryEngine(p).start()
    assert ev.text == "Sam! 5 True {missing}"


def test_compare_mixed_types():
    assert compare("3", ">", 2)
    assert compare(True, "==", 1)
    assert compare("abc", "!=", "abd")
    assert not compare(1, ">=", 2)


def test_project_roundtrip(tmp_path):
    p = make_project()
    path = p.save(tmp_path / "story.vnproj")
    loaded = Project.load(path)
    assert loaded.to_dict() == p.to_dict()
    assert loaded.root == tmp_path


def test_load_errors_are_friendly(tmp_path):
    bad = tmp_path / "bad.vnproj"
    bad.write_text("{not json")
    with pytest.raises(ProjectError, match="not valid JSON"):
        Project.load(bad)
    with pytest.raises(ProjectError, match="not found"):
        Project.load(tmp_path / "missing.vnproj")
    newer = tmp_path / "new.vnproj"
    newer.write_text('{"format": 99}')
    with pytest.raises(ProjectError, match="newer version"):
        Project.load(newer)


def test_validate_finds_problems(tmp_path):
    p = make_project()
    p.root = tmp_path
    p.scenes["rude"].blocks.append(Block.new("jump", goto="ghost"))
    p.scenes["orphan"] = p.scenes["good"].__class__("orphan", "orphan", [])
    msgs = [str(x) for x in validate(p)]
    assert any("ghost" in m for m in msgs)
    assert any("orphan" in m and "No other scene" in m for m in msgs)
    assert any("room.png" in m for m in msgs)  # asset missing in tmp dir


def test_validate_clean_project(tmp_path):
    p = make_project()
    p.root = tmp_path
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "room.png").write_bytes(b"x")
    (tmp_path / "assets" / "ann_happy.png").write_bytes(b"x")
    assert [x for x in validate(p) if x.level == "error"] == []
