"""Story map data: links between scenes and the automatic layout (no Qt needed)."""
from vnmaker.model import Block, Project, auto_layout, scene_links


def _story():
    p = Project(title="t")
    for sid in ("intro", "park", "cafe", "lonely"):
        p.add_scene(sid, sid.title())
    p.scenes["intro"].blocks.append(Block.new(
        "choice", prompt="Where?", options=[
            {"text": "Go to the park", "goto": "park"},
            {"text": "Visit the cafe", "goto": "cafe"},
        ]))
    p.scenes["park"].blocks.append(Block.new("if", var="trust", cmp=">", value=3, goto="cafe"))
    p.scenes["park"].blocks.append(Block.new("jump", goto="missing"))
    p.scenes["cafe"].blocks.append(Block.new("end"))
    return p


def test_links_come_from_choices_ifs_and_jumps():
    links = {(l.source, l.target, l.kind) for l in scene_links(_story())}
    assert links == {
        ("intro", "park", "choice"),
        ("intro", "cafe", "choice"),
        ("park", "cafe", "if"),
    }


def test_link_labels_are_readable():
    labels = {l.label for l in scene_links(_story())}
    assert "Go to the park" in labels
    assert "if trust > 3" in labels


def test_duplicate_links_are_collapsed():
    p = _story()
    p.scenes["intro"].blocks.append(Block.new("jump", goto="park"))
    p.scenes["intro"].blocks.append(Block.new("jump", goto="park"))
    jumps = [l for l in scene_links(p) if l.kind == "jump" and l.source == "intro"]
    assert len(jumps) == 1


def test_layout_puts_the_start_first_and_follows_the_links():
    pos = auto_layout(_story())
    assert pos["intro"][0] < pos["park"][0]
    # the cafe is one jump from the start too (a choice), so it shares park's column
    assert pos["cafe"][0] == pos["park"][0]


def test_unreachable_scenes_get_their_own_column():
    pos = auto_layout(_story())
    assert pos["lonely"][0] > pos["cafe"][0]


def test_saved_positions_win_and_bad_ones_are_ignored():
    p = _story()
    p.ui = {"graph": {"positions": {"park": [500, 40], "cafe": "bad", "ghost": [1, 1]}}}
    pos = auto_layout(p)
    assert pos["park"] == (500.0, 40.0)
    assert pos["cafe"] != (0, 0)
    assert "ghost" not in pos


def test_ui_survives_save_and_load():
    p = _story()
    p.ui = {"graph": {"positions": {"park": [1, 2]}}, "shortcuts": {"x": 0.5}}
    again = Project.from_dict(p.to_dict())
    assert again.ui == p.ui
