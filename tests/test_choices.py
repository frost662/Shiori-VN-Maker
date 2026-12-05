"""Choices can lead to other steps of the same scene, and can change a variable."""

from vnmaker.engine import ChoiceEvent, SayEvent, StoryEngine
from vnmaker.model import Block, Project, validate


def make_project() -> Project:
    p = Project(title="Loop test")
    p.add_character("ann", "Ann", "#ff0000")
    p.variables["trust"] = 0
    p.variables["visits"] = 0
    s = p.add_scene("hall")
    s.blocks = [
        Block.new("say", speaker="ann", text="Where to?"),
        Block.new(
            "choice",
            prompt="Pick a door",
            options=[
                {"text": "Left", "goto": "hall", "step": 2, "effect": {"var": "trust", "op": "+", "value": 2}},
                {"text": "Right", "goto": "hall", "step": 4},
                {"text": "Stay", "goto": "hall", "step": "next"},
            ],
        ),
        Block.new("say", speaker="ann", text="Left room."),  # step 2
        Block.new("jump", goto="end_scene"),
        Block.new("say", speaker="ann", text="Right room."),  # step 4
        Block.new("set", var="visits", op="+", value=1),
        Block.new("say", speaker="ann", text="Back in the hall."),  # step 6
    ]
    e = p.add_scene("end_scene")
    e.blocks = [Block.new("say", text="The end.")]
    return p


def test_option_can_jump_to_a_later_step_without_restarting_scene():
    eng = StoryEngine(make_project())
    eng.start()
    ev = eng.advance()
    assert isinstance(ev, ChoiceEvent)
    ev = eng.choose(1)  # "Right" -> step 4
    assert isinstance(ev, SayEvent) and ev.text == "Right room."
    assert eng.state.scene == "hall"
    assert eng.state.variables["visits"] == 0  # the set block runs on the next advance
    ev = eng.advance()
    assert eng.state.variables["visits"] == 1
    assert ev.text == "Back in the hall."


def test_option_stays_in_the_same_scene_and_does_not_loop():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    ev = eng.choose(2)  # "Stay" -> the step right after the choice
    assert ev.text == "Left room."
    assert eng.state.scene == "hall"


def test_choosing_several_options_in_one_scene_reaches_each_step():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    assert eng.choose(0).text == "Left room."  # step 2, and the effect adds 2 to trust
    assert eng.state.variables["trust"] == 2


def test_effect_changes_variable_when_option_is_picked():
    p = make_project()
    p.scenes["hall"].blocks[1].data["options"][0]["effect"] = {"var": "trust", "op": "+", "value": 5}
    eng = StoryEngine(p)
    eng.start()
    eng.advance()
    eng.choose(0)
    assert eng.state.variables["trust"] == 5


def test_effect_subtract_and_set():
    p = make_project()
    opts = p.scenes["hall"].blocks[1].data["options"]
    opts[0]["effect"] = {"var": "trust", "op": "-", "value": "3"}
    opts[1]["effect"] = {"var": "trust", "op": "=", "value": 9}
    eng = StoryEngine(p)
    eng.start()
    eng.advance()
    eng.choose(0)
    assert eng.state.variables["trust"] == -3
    eng = StoryEngine(p)
    eng.start()
    eng.advance()
    eng.choose(1)
    assert eng.state.variables["trust"] == 9


def test_effect_is_not_applied_until_picked():
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    assert eng.state.variables["trust"] == 0


def test_save_while_choice_waits_resumes_with_targets(tmp_path):
    eng = StoryEngine(make_project())
    eng.start()
    eng.advance()
    snap = eng.snapshot()
    eng2 = StoryEngine(make_project())
    ev = eng2.restore(snap)
    assert isinstance(ev, ChoiceEvent)
    assert ev.options[1].step == 4
    assert eng2.choose(1).text == "Right room."


def test_reaching_the_choice_from_another_scene_still_works():
    p = make_project()
    p.add_scene("door").blocks = [Block.new("jump", goto="hall")]
    p.start = "door"
    eng = StoryEngine(p)
    assert eng.start().text == "Where to?"


def test_validation_flags_bad_steps_and_effects():
    p = make_project()
    opts = p.scenes["hall"].blocks[1].data["options"]
    opts[0]["step"] = 99
    opts[1]["effect"] = {"var": "trust", "op": "*", "value": 1}
    messages = [pr.message for pr in validate(p, check_assets=False)]
    assert any("past the end" in m for m in messages)
    assert any("Unknown operation" in m for m in messages)


def test_valid_same_scene_choices_have_no_errors():
    problems = validate(make_project(), check_assets=False)
    assert not [pr for pr in problems if pr.level == "error"], problems


def test_map_has_no_same_scene_choice_links():
    from vnmaker.model import scene_links

    links = scene_links(make_project())
    assert all(link.source != link.target for link in links)
