"""Button bar layout, config options and preferences (no Qt needed)."""
import copy

from vnmaker.ui_config import (
    ALL_ACTIONS,
    APPLIED_SETTINGS,
    DEFAULT_SETTINGS,
    clean_shortcuts,
    default_shortcuts,
    load_prefs,
    resolve_settings,
    save_prefs,
    settings_defs,
    shortcut_layout,
)


def test_defaults_match_the_screenshot_buttons():
    cfg = clean_shortcuts(None)
    enabled = [b["action"] for b in cfg["buttons"] if b["enabled"]]
    assert enabled == ["skip", "log", "save", "load", "title"]


def test_bad_values_fall_back_and_unknown_actions_are_dropped():
    raw = {
        "x": "nonsense",
        "y": 9,
        "scale": 50,
        "orientation": "diagonal",
        "buttons": [
            {"action": "bogus", "label": "X", "enabled": True},
            {"action": "log", "label": "A" * 50, "enabled": True},
            {"action": "log", "label": "dup", "enabled": True},
        ],
    }
    cfg = clean_shortcuts(raw)
    assert cfg["anchor"] == default_shortcuts()["anchor"]
    assert cfg["scale"] == 2.0  # 50 is clamped to the largest allowed scale
    assert cfg["orientation"] == "vertical"
    actions = [b["action"] for b in cfg["buttons"]]
    assert "bogus" not in actions
    assert actions.count("log") == 1
    assert len(cfg["buttons"][0]["label"]) == 20
    assert sorted(actions) == sorted(ALL_ACTIONS)


def test_left_anchor_stacks_down_the_middle_of_the_left_edge():
    cfg = clean_shortcuts({"anchor": "left", "margin": 0})
    rects = shortcut_layout(cfg, 1280, 720)
    assert [a for a, _, _ in rects] == ["skip", "log", "save", "load", "title"]
    (_, _, first), (_, _, second) = rects[0], rects[1]
    assert first == (0.0, 262.0, 150.0, 36.0)  # 196 tall bar centred: (720 - 196) / 2
    assert second[1] == 302.0  # 36 high plus 4 spacing


def test_each_anchor_puts_the_bar_on_its_edge():
    base = {"margin": 10, "orientation": "horizontal", "scale": 1.0}
    top = shortcut_layout(clean_shortcuts({**base, "anchor": "top"}), 1280, 720)[0][2]
    bottom = shortcut_layout(clean_shortcuts({**base, "anchor": "bottom"}), 1280, 720)[0][2]
    right = shortcut_layout(clean_shortcuts({"margin": 10, "anchor": "right"}), 1280, 720)[-1][2]
    assert top[1] == 10.0
    assert bottom[1] == 720 - 10 - 36
    assert right[0] + right[2] == 1280 - 10
    assert clean_shortcuts({"anchor": "middle"})["anchor"] == "left"  # unknown: default


def test_horizontal_scaled_layout():
    cfg = clean_shortcuts({"anchor": "top", "margin": 0, "orientation": "horizontal", "scale": 2.0,
                           "spacing": 10, "buttons": [{"action": "skip", "enabled": True},
                                                      {"action": "log", "enabled": True}]})
    rects = shortcut_layout(cfg, 1280, 720)
    assert rects[0][2] == (330.0, 0.0, 300.0, 72.0)  # 620 wide, centred along the top
    assert rects[1][2][0] == 650.0  # 300 wide plus 20 spacing


def test_bar_is_kept_on_screen():
    cfg = clean_shortcuts({"anchor": "bottom", "margin": 9999})
    rects = shortcut_layout(cfg, 1280, 720)
    first, last = rects[0][2], rects[-1][2]
    assert first[1] >= 0
    assert last[0] + last[2] <= 1280
    assert last[1] + last[3] <= 720


def test_disabled_or_empty_bar_draws_nothing():
    assert shortcut_layout(clean_shortcuts({"enabled": False}), 1280, 720) == []
    none_on = {"buttons": [{"action": a, "enabled": False} for a in ALL_ACTIONS]}
    assert shortcut_layout(clean_shortcuts(none_on), 1280, 720) == []


def test_settings_defaults_and_invalid_entries():
    assert settings_defs(None) == settings_defs(copy.deepcopy(DEFAULT_SETTINGS))
    raw = [
        {"id": "a", "kind": "choice", "options": []},          # no options: dropped
        {"id": "b", "kind": "slider", "min": 5, "max": 5},     # empty range: dropped
        {"id": "c", "kind": "weird"},                          # unknown kind: dropped
        {"id": "d", "kind": "slider", "min": 0, "max": 10, "step": 0, "default": 99},
    ]
    defs = settings_defs(raw)
    # the built-in window size option is added to a story's own list, so the story's list is kept too
    assert [d["id"] for d in defs] == ["window_size", "d"]
    assert defs[1]["step"] == 1 and defs[1]["default"] == 10


def test_empty_settings_list_means_no_config_screen():
    assert settings_defs([]) == []


def test_resolve_uses_valid_prefs_and_snaps_sliders():
    defs = settings_defs(None)
    values = resolve_settings(defs, {"display": "fullscreen", "text_speed": 47, "window_opacity": 999})
    assert values["display"] == "fullscreen"
    assert values["text_speed"] == 45          # snapped to the 5-step grid
    assert values["window_opacity"] == 100    # clamped to the maximum


def test_resolve_ignores_unknown_choice():
    values = resolve_settings(settings_defs(None), {"display": "hologram"})
    assert values["display"] == "windowed"


def test_prefs_round_trip_and_bad_files(tmp_path):
    path = tmp_path / "sub" / "config.json"
    assert load_prefs(path) == {}              # missing file
    save_prefs(path, {"text_speed": 60})
    assert load_prefs(path) == {"text_speed": 60}
    path.write_text("not json", encoding="utf-8")
    assert load_prefs(path) == {}


def test_toggles_accept_only_true_or_false():
    raw = [{"id": "fx", "kind": "toggle", "default": False}]
    defs = settings_defs(raw)
    fx = next(d for d in defs if d["id"] == "fx")
    assert fx["kind"] == "toggle" and fx["default"] is False
    assert resolve_settings(defs, {"fx": True})["fx"] is True
    assert resolve_settings(defs, {"fx": "yes"})["fx"] is False  # not a bool: default


def test_default_settings_include_the_reference_options():
    ids = [d["id"] for d in settings_defs(None)]
    for needed in ("display", "screen_effects", "resume_skip", "text_speed", "window_opacity"):
        assert needed in ids
    # everything offered on the screen has to be something the player applies
    assert set(ids) <= APPLIED_SETTINGS


def test_style_keeps_valid_colours_only():
    from vnmaker.ui_config import DEFAULT_STYLE, clean_style

    style = clean_style({"title": "  Options  ", "accent": "#AABBCC", "background": "red"})
    assert style["title"] == "Options"
    assert style["accent"] == "#aabbcc"
    assert style["background"] == DEFAULT_STYLE["background"]
    assert clean_style(None) == DEFAULT_STYLE


def test_title_screen_has_the_six_buttons_in_order():
    from vnmaker.ui_config import clean_title, title_layout

    cfg = clean_title(None)
    assert [b["action"] for b in cfg["buttons"]] == ["start", "load", "extra", "settings", "help", "quit"]
    layout = title_layout(cfg, 1280, 720)
    assert [a for a, _l, _r in layout["buttons"]] == ["start", "load", "extra", "settings", "help", "quit"]
    # the buttons sit below the title and stay on screen
    title_bottom = layout["title"][1] + layout["title"][3]
    assert layout["buttons"][0][2][1] >= title_bottom
    assert layout["buttons"][-1][2][1] + layout["buttons"][-1][2][3] <= 720


def test_title_labels_can_be_renamed_and_reordered():
    from vnmaker.ui_config import clean_title

    raw = {"buttons": [{"action": "quit", "label": "Leave"}, {"action": "start", "label": "Begin"}]}
    cfg = clean_title(raw)
    assert [b["action"] for b in cfg["buttons"][:2]] == ["quit", "start"]
    assert cfg["buttons"][0]["label"] == "Leave"
    assert cfg["buttons"][1]["label"] == "Begin"
    assert sorted(b["action"] for b in cfg["buttons"]) == sorted(
        ["start", "load", "extra", "settings", "help", "quit"])


def test_title_drops_bad_values_and_keeps_good_gallery_entries():
    from vnmaker.ui_config import clean_title

    cfg = clean_title({
        "background": "  assets/hall.png ",
        "menu": {"anchor": "sideways", "scale": 99, "orientation": "diagonal"},
        "title": {"show": False, "anchor": "bottom"},
        "gallery": [{"image": "assets/cg1.png", "title": "Rain", "unlocked": True}, {"title": "no picture"}],
        "help_text": "x" * 9000,
    })
    assert cfg["background"] == "assets/hall.png"
    assert cfg["menu"]["anchor"] == "bottom"  # default kept
    assert cfg["menu"]["scale"] == 2.0 and cfg["menu"]["orientation"] == "vertical"
    assert cfg["title"]["show"] is False
    assert cfg["gallery"] == [{"image": "assets/cg1.png", "title": "Rain", "caption": "", "unlocked": True}]
    assert len(cfg["help_text"]) == 4000


def test_hidden_title_has_no_title_box():
    from vnmaker.ui_config import clean_title, title_layout

    assert title_layout(clean_title({"title": {"show": False}}), 1280, 720)["title"] is None


def test_title_text_style_keeps_valid_values_and_font_files_only():
    from vnmaker.ui_config import TITLE_STYLE_DEFAULT, clean_title

    cfg = clean_title({"style": {"title": {
        "font": "assets/Fancy.TTF", "size": 999, "align": "sideways", "color": "#AABBCC",
        "stroke_width": 40, "opacity": 3, "bold": False,
    }}})
    title = cfg["style"]["title"]
    assert title["font"] == "assets/Fancy.TTF"
    assert title["size"] == 300 and title["stroke_width"] == 12 and title["opacity"] == 1.0
    assert title["align"] == "center"  # bad value: default
    assert title["color"] == "#aabbcc" and title["bold"] is False
    assert cfg["style"]["button_text"]["size"] == TITLE_STYLE_DEFAULT["button_text"]["size"]


def test_a_font_setting_that_is_not_a_font_file_is_ignored():
    from vnmaker.ui_config import clean_title, clean_style

    assert clean_title({"style": {"title": {"font": "assets/song.wav"}}})["style"]["title"]["font"] == ""
    assert clean_style({"font": "notes.txt"})["font"] == ""


def test_button_box_opacity_is_kept():
    from vnmaker.ui_config import clean_title

    box = clean_title({"style": {"button_box": {"fill_opacity": 0.3, "border_width": 4, "radius": 500}}})[
        "style"]["button_box"]
    assert box["fill_opacity"] == 0.3 and box["border_width"] == 4 and box["radius"] == 80


def test_config_look_has_fonts_and_colours():
    from vnmaker.ui_config import clean_style

    look = clean_style({"font": "assets/a.otf", "text_color": "#112233", "card_opacity": 0.4,
                        "title_size": 500, "border_width": -2})
    assert look["font"] == "assets/a.otf"
    assert look["text_color"] == "#112233"
    assert look["card_opacity"] == 0.4 and look["title_size"] == 120 and look["border_width"] == 0


def test_gallery_options_are_cleaned():
    from vnmaker.ui_config import DEFAULT_GALLERY_OPTIONS, clean_gallery_options

    opts = clean_gallery_options({"title": "  Scenes  ", "columns": 99, "show_locked": False,
                                  "locked_label": ""})
    assert opts["title"] == "Scenes"
    assert opts["columns"] == 6
    assert opts["show_locked"] is False
    assert opts["locked_label"] == DEFAULT_GALLERY_OPTIONS["locked_label"]
    assert clean_gallery_options(None) == DEFAULT_GALLERY_OPTIONS


def test_gallery_pictures_keep_their_caption():
    from vnmaker.ui_config import clean_title

    cfg = clean_title({"gallery": [{"image": "assets/a.png", "caption": "Night rain", "title": "A"}]})
    assert cfg["gallery"][0]["caption"] == "Night rain"
    assert clean_title({"gallery": [{"image": "assets/a.png", "caption": "x" * 500}]})["gallery"][0]["caption"] == "x" * 200


def test_story_without_a_saved_title_screen_gets_full_defaults():
    # A story that has never opened the title screen editor has no saved config.
    # Its title screen must still have the text styles and gallery heading,
    # otherwise the player draws nothing and the editor dialog crashes.
    from vnmaker.ui_config import clean_title, clean_title_style

    for raw in (None, "junk", 42):
        cfg = clean_title(raw)
        assert cfg["style"] == clean_title_style(None)
        assert set(cfg["style"]) == {"title", "button_text", "button_box"}
        assert cfg["gallery_options"]["title"] == "Gallery"
        assert cfg["gallery_options"]["columns"] == 3
