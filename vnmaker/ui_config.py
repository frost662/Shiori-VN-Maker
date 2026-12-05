"""Settings for the in-game button bar and the config screen.

Pure data and arithmetic, no Qt, so it can be tested headless. The author's
choices live in ``project.ui`` (in story.vnproj); the player's own choices
(text speed, window opacity...) are saved next to the saves as ``config.json``.
"""
from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path
from typing import Any

# Every action the bar can trigger. The player maps each one to existing code.
ALL_ACTIONS: dict[str, str] = {
    "skip": "Skip",
    "auto": "Auto",
    "log": "Log",
    "save": "Save",
    "load": "Load",
    "settings": "Config",
    "title": "Title",
}

ANCHORS = ("left", "right", "top", "bottom")
SIZE_PRESETS = {"small": 0.75, "medium": 1.0, "large": 1.5}

DEFAULT_SHORTCUTS: dict[str, Any] = {
    "enabled": True,
    "anchor": "left",  # which screen edge the bar sits against: left, right, top or bottom
    "margin": 12,  # distance from that edge, in logical pixels
    "scale": 1.0,  # multiplies size and spacing (0.5 to 2.0)
    "orientation": "vertical",  # "vertical" (stacked) or "horizontal" (a row)
    "button_width": 150,  # logical pixels at scale 1.0
    "button_height": 36,
    "spacing": 4,
    "opacity": 0.85,  # 0 to 1
    "buttons": [
        {"action": "skip", "label": "Skip", "enabled": True},
        {"action": "auto", "label": "Auto", "enabled": False},
        {"action": "log", "label": "Log", "enabled": True},
        {"action": "save", "label": "Save", "enabled": True},
        {"action": "load", "label": "Load", "enabled": True},
        {"action": "settings", "label": "Config", "enabled": False},
        {"action": "title", "label": "Title", "enabled": True},
    ],
}

# Options shown on the config screen. Each has an id (the key it is saved
# under), a label, a kind and a default:
#   "choice" - pick one of ``options`` (shown as buttons)
#   "toggle" - on or off (shown as Enabled / Disabled)
#   "slider" - a number from ``min`` to ``max`` in steps of ``step``
DEFAULT_SETTINGS: list[dict[str, Any]] = [
    {
        "id": "display",
        "label": "Display mode",
        "kind": "choice",
        "default": "windowed",
        "options": [
            {"value": "windowed", "label": "Windowed"},
            {"value": "fullscreen", "label": "Full screen"},
        ],
    },
    {
        "id": "window_size",
        "label": "Window size",
        "kind": "choice",
        "default": "1280x720",
        "options": [
            {"value": "1280x720", "label": "1280 x 720"},
            {"value": "1600x900", "label": "1600 x 900"},
            {"value": "1920x1080", "label": "1920 x 1080"},
        ],
    },
    {"id": "screen_effects", "label": "Screen effects", "kind": "toggle", "default": True},
    {"id": "resume_skip", "label": "Resume skipping after choices", "kind": "toggle", "default": True},
    {
        "id": "text_speed",
        "label": "Text speed",
        "kind": "slider",
        "min": 10,
        "max": 100,
        "step": 5,
        "default": 45,
        "left": "Slow",
        "right": "Fast",
    },
    {
        "id": "auto_pause",
        "label": "Auto mode extra pause",
        "kind": "slider",
        "min": 0,
        "max": 10,
        "step": 1,
        "default": 0,
        "left": "Short",
        "right": "Long",
    },
    {
        "id": "window_opacity",
        "label": "Window opacity",
        "kind": "slider",
        "min": 30,
        "max": 100,
        "step": 5,
        "default": 100,
        "left": "Min",
        "right": "Max",
    },
    {
        "id": "music_volume",
        "label": "Music volume",
        "kind": "slider",
        "min": 0,
        "max": 100,
        "step": 5,
        "default": 60,
        "left": "Off",
        "right": "Max",
    },
    {
        "id": "sound_volume",
        "label": "Sound effects volume",
        "kind": "slider",
        "min": 0,
        "max": 100,
        "step": 5,
        "default": 80,
        "left": "Off",
        "right": "Max",
    },
]

# Settings the player knows how to apply. Anything else in the list is shown
# and saved, but has no effect until the player is taught about it.
APPLIED_SETTINGS = {
    "display",
    "window_size",
    "screen_effects",
    "resume_skip",
    "text_speed",
    "auto_pause",
    "window_opacity",
    "music_volume",
    "sound_volume",
}

FONT_EXTS = (".ttf", ".otf")  # font files the author can add to assets/

# How the config screen looks. The author can change all of these in the editor.
DEFAULT_STYLE: dict[str, Any] = {
    "title": "Config",
    "accent": "#e8799b",  # buttons, headings and the bar's markers
    "background": "#fde9ef",  # the screen behind the cards
    "font": "",  # a font file in assets/, or empty for the default font
    "title_color": "#e8799b",
    "title_size": 26,
    "heading_color": "#e8799b",
    "text_color": "#6b4a57",
    "text_size": 14,
    "card_color": "#ffffff",
    "card_opacity": 1.0,
    "border_color": "#e8799b",
    "border_width": 2,
    "radius": 6,
    "pill_color": "#ffffff",  # unselected choice buttons
    "selected_color": "#e8799b",  # the chosen button
}


# ---------------------------------------------------------------- helpers
def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _num(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _tidy(value: float) -> int | float:
    """Whole numbers are stored as ints so the JSON stays readable."""
    return int(value) if float(value).is_integer() else value


# ---------------------------------------------------------------- placement
PLACE_ANCHORS = ("left", "right", "top", "bottom", "center")


def place_block(anchor: str, margin: float, width: float, height: float, W: float, H: float) -> tuple[float, float]:
    """Top-left corner of a block of ``width`` x ``height`` placed on the screen.

    ``anchor`` says which edge it sits against (``margin`` pixels away) or
    ``center``. The block is always kept fully on screen.
    """
    if anchor == "left":
        x, y = margin, (H - height) / 2
    elif anchor == "right":
        x, y = W - width - margin, (H - height) / 2
    elif anchor == "top":
        x, y = (W - width) / 2, margin
    elif anchor == "bottom":
        x, y = (W - width) / 2, H - height - margin
    else:  # center
        x, y = (W - width) / 2, (H - height) / 2
    return _clamp(x, 0.0, max(0.0, W - width)), _clamp(y, 0.0, max(0.0, H - height))


# ---------------------------------------------------------------- button bar
def default_shortcuts() -> dict[str, Any]:
    return copy.deepcopy(DEFAULT_SHORTCUTS)


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _color(value: Any, default: str) -> str:
    return value.lower() if isinstance(value, str) and _HEX.match(value) else default


def _ranged(value: Any, default: float, low: float, high: float) -> float:
    return _clamp(_num(value, default), low, high)


def _font_file(value: Any) -> str:
    """A font file inside assets/ (its path), or empty for the default font."""
    if isinstance(value, str) and value.strip().lower().endswith(FONT_EXTS):
        return value.strip()
    return ""


def clean_style(raw: Any) -> dict[str, Any]:
    """The config screen's look, with bad values replaced by the defaults."""
    style = copy.deepcopy(DEFAULT_STYLE)
    if not isinstance(raw, dict):
        return style
    if isinstance(raw.get("title"), str) and raw["title"].strip():
        style["title"] = raw["title"].strip()[:24]
    style["font"] = _font_file(raw.get("font"))
    for key in ("accent", "background", "title_color", "heading_color", "text_color",
                "card_color", "border_color", "pill_color", "selected_color"):
        style[key] = _color(raw.get(key), DEFAULT_STYLE[key])
    style["title_size"] = int(_ranged(raw.get("title_size"), DEFAULT_STYLE["title_size"], 8, 120))
    style["text_size"] = int(_ranged(raw.get("text_size"), DEFAULT_STYLE["text_size"], 8, 60))
    style["border_width"] = int(_ranged(raw.get("border_width"), DEFAULT_STYLE["border_width"], 0, 12))
    style["radius"] = int(_ranged(raw.get("radius"), DEFAULT_STYLE["radius"], 0, 40))
    style["card_opacity"] = _ranged(raw.get("card_opacity"), DEFAULT_STYLE["card_opacity"], 0.0, 1.0)
    return style
    title = raw.get("title")
    if isinstance(title, str) and title.strip():
        style["title"] = title.strip()[:24]
    for key in ("accent", "background"):
        value = raw.get(key)
        if isinstance(value, str) and _HEX.match(value):
            style[key] = value.lower()
    return style


def clean_shortcuts(raw: Any) -> dict[str, Any]:
    """Return a complete, valid bar config built from whatever was saved.

    Bad values fall back to the defaults, unknown actions are dropped, and
    actions that are missing are added at the end, switched off.
    """
    cfg = default_shortcuts()
    if not isinstance(raw, dict):
        return cfg

    cfg["enabled"] = bool(raw.get("enabled", cfg["enabled"]))
    if raw.get("anchor") in ANCHORS:
        cfg["anchor"] = raw["anchor"]
    cfg["margin"] = _clamp(_num(raw.get("margin"), cfg["margin"]), 0, 300)
    cfg["scale"] = _clamp(_num(raw.get("scale"), cfg["scale"]), 0.5, 2.0)
    cfg["button_width"] = _clamp(_num(raw.get("button_width"), cfg["button_width"]), 40, 800)
    cfg["button_height"] = _clamp(_num(raw.get("button_height"), cfg["button_height"]), 16, 300)
    cfg["spacing"] = _clamp(_num(raw.get("spacing"), cfg["spacing"]), 0, 80)
    cfg["opacity"] = _clamp(_num(raw.get("opacity"), cfg["opacity"]), 0.0, 1.0)
    if raw.get("orientation") in ("vertical", "horizontal"):
        cfg["orientation"] = raw["orientation"]

    buttons: list[dict[str, Any]] = []
    seen: set[str] = set()
    source = raw.get("buttons")
    for item in source if isinstance(source, list) else cfg["buttons"]:
        if not isinstance(item, dict):
            continue
        action = item.get("action")
        if action not in ALL_ACTIONS or action in seen:
            continue
        seen.add(action)
        label = str(item.get("label") or ALL_ACTIONS[action])[:20]
        buttons.append({"action": action, "label": label, "enabled": bool(item.get("enabled", True))})
    for action, label in ALL_ACTIONS.items():
        if action not in seen:
            buttons.append({"action": action, "label": label, "enabled": False})
    cfg["buttons"] = buttons
    return cfg


def shortcut_layout(cfg: dict[str, Any], width: float, height: float) -> list[tuple[str, str, tuple[float, float, float, float]]]:
    """Where each enabled button goes, in logical pixels.

    The bar sits against the chosen screen edge (``anchor``), centred along it,
    with ``margin`` pixels between the bar and that edge. Returns
    ``(action, label, (x, y, w, h))`` tuples and keeps the bar fully on screen.
    """
    if not cfg.get("enabled"):
        return []
    shown = [b for b in cfg["buttons"] if b["enabled"]]
    if not shown:
        return []
    scale = cfg["scale"]
    bw = cfg["button_width"] * scale
    bh = cfg["button_height"] * scale
    gap = cfg["spacing"] * scale
    count = len(shown)
    vertical = cfg["orientation"] == "vertical"

    total_w = bw if vertical else count * bw + (count - 1) * gap
    total_h = count * bh + (count - 1) * gap if vertical else bh
    x0, y0 = place_block(cfg["anchor"], cfg["margin"], total_w, total_h, width, height)

    layout = []
    for i, button in enumerate(shown):
        if vertical:
            rect = (x0, y0 + i * (bh + gap), bw, bh)
        else:
            rect = (x0 + i * (bw + gap), y0, bw, bh)
        layout.append((button["action"], button["label"], rect))
    return layout


# ---------------------------------------------------------------- settings
def settings_defs(raw: Any) -> list[dict[str, Any]]:
    """The config-screen options a story asks for, cleaned up.

    ``raw`` is ``project.ui["settings"]``. When it is missing, the defaults are used.
    An empty list is kept on purpose: it means "no config screen".
    """
    source = raw if isinstance(raw, list) else DEFAULT_SETTINGS
    defs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in source:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id", ""))
        if not sid or sid in seen:
            continue
        label = str(item.get("label") or sid)[:40]
        if item.get("kind") == "choice":
            options = [
                {"value": o["value"], "label": str(o.get("label", o["value"]))}
                for o in item.get("options", [])
                if isinstance(o, dict) and "value" in o
            ]
            if not options:
                continue
            values = [o["value"] for o in options]
            default = item.get("default", values[0])
            if default not in values:
                default = values[0]
            d = {"id": sid, "label": label, "kind": "choice", "options": options, "default": default}
        elif item.get("kind") == "toggle":
            d = {"id": sid, "label": label, "kind": "toggle", "default": bool(item.get("default", True))}
        elif item.get("kind") == "slider":
            low = _num(item.get("min"), 0)
            high = _num(item.get("max"), 100)
            if high <= low:
                continue
            step = _num(item.get("step"), 1)
            if step <= 0:
                step = 1
            default = _clamp(_num(item.get("default"), low), low, high)
            d = {
                "id": sid,
                "label": label,
                "kind": "slider",
                "min": _tidy(low),
                "max": _tidy(high),
                "step": _tidy(step),
                "default": _tidy(default),
                "left": str(item.get("left", ""))[:12],
                "right": str(item.get("right", ""))[:12],
            }
        else:
            continue
        seen.add(sid)
        defs.append(d)
    if defs and "window_size" not in seen:  # added to stories saved before this option existed
        defs.insert(1 if defs[0]["id"] == "display" else 0, window_size_option())
    return defs


def window_size_option() -> dict[str, Any]:
    """The built-in window size option, cleaned like any other choice."""
    builtin = next(d for d in DEFAULT_SETTINGS if d["id"] == "window_size")
    return settings_defs([builtin])[0]


WINDOW_SIZE_DEFAULT = (1280, 720)


def window_size_of(value: Any) -> tuple[int, int]:
    """The width and height chosen on the config screen, e.g. "1920x1080" -> (1920, 1080)."""
    match = re.match(r"^(\d{3,4})x(\d{3,4})$", value) if isinstance(value, str) else None
    if match is None:
        return WINDOW_SIZE_DEFAULT
    width, height = int(match.group(1)), int(match.group(2))
    return (width, height) if 16 * height == 9 * width else WINDOW_SIZE_DEFAULT


def _valid_value(d: dict[str, Any], raw: Any) -> Any:
    if d["kind"] == "toggle":
        return raw if isinstance(raw, bool) else d["default"]
    if d["kind"] == "choice":
        values = [o["value"] for o in d["options"]]
        return raw if raw in values else d["default"]
    value = _clamp(_num(raw, d["default"]), d["min"], d["max"])
    value = d["min"] + round((value - d["min"]) / d["step"]) * d["step"]
    return _tidy(_clamp(value, d["min"], d["max"]))


def resolve_settings(defs: list[dict[str, Any]], prefs: Any) -> dict[str, Any]:
    """The value of every option: the player's saved choice if it is valid, else the default."""
    saved = prefs if isinstance(prefs, dict) else {}
    return {d["id"]: _valid_value(d, saved.get(d["id"], d["default"])) for d in defs}


def load_prefs(path: str | Path) -> dict[str, Any]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save_prefs(path: str | Path, values: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(values, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- title screen
# Every button the title screen can have. The author sets the label, the
# order and whether each one shows.
TITLE_ACTIONS: dict[str, str] = {
    "start": "Start",
    "load": "Load",
    "extra": "Extra",  # the CG gallery
    "settings": "Config",
    "help": "Help",
    "quit": "Quit",
}

DEFAULT_HELP = (
    "Click or press Space to continue.\n"
    "Hold Ctrl or press S to skip read text. Press A for auto mode.\n"
    "L or scroll up opens the log of what was said.\n"
    "F5 quick saves and F9 quick loads.\n"
    "Right-click or Esc opens the menu with saves, settings and the title screen."
)

DEFAULT_TITLE: dict[str, Any] = {
    "background": "",  # an image in assets/, or empty for the plain colour
    "music": "",  # a sound in assets/, or empty for silence
    "title": {"show": True, "anchor": "top", "margin": 50},
    "menu": {
        "anchor": "bottom",
        "margin": 40,
        "orientation": "vertical",
        "button_width": 320,
        "button_height": 60,
        "spacing": 16,
        "scale": 1.0,
    },
    "buttons": [{"action": a, "label": label, "enabled": True} for a, label in TITLE_ACTIONS.items()],
    "help_text": DEFAULT_HELP,
    "gallery": [],  # {"image": "assets/...", "title": "...", "caption": "...", "unlocked": false}
    "gallery_options": {},  # filled in below from DEFAULT_GALLERY_OPTIONS
    "style": {},  # filled in below from TITLE_STYLE_DEFAULT
}

TITLE_TITLE_SIZE = (1000, 160)  # the box the story title is drawn in, logical pixels

# Text style: used for the story title, the button labels and the config screen text.
# Sizes are in pixels on the story's logical screen.
TEXT_STYLE_DEFAULT: dict[str, Any] = {
    "font": "",  # a font file in assets/, or empty for the default font
    "size": 28,
    "bold": True,
    "italic": False,
    "align": "center",  # left, center or right
    "color": "#ffffff",
    "hover_color": "#14142c",  # buttons only: colour when the mouse is over them
    "stroke_color": "#000000",  # the outline around the letters
    "stroke_width": 0,  # 0 for no outline
    "shadow_color": "#000000",
    "shadow_offset": 0,  # 0 for no shadow, otherwise the distance in pixels
    "opacity": 1.0,  # 0 to 1
}

# Box style: the rounded box behind each title button.
BOX_STYLE_DEFAULT: dict[str, Any] = {
    "fill": "#14142c",
    "fill_opacity": 0.84,  # 0 to 1: how see-through the box is
    "hover_fill": "#ffffff",
    "border": "#ffffff",
    "border_width": 2,  # 0 for no border
    "border_opacity": 0.75,
    "radius": 16,  # corner rounding in pixels
}

TITLE_STYLE_DEFAULT: dict[str, Any] = {
    "title": {**TEXT_STYLE_DEFAULT, "size": 76, "color": "#ffffff"},
    "button_text": {**TEXT_STYLE_DEFAULT, "size": 28, "color": "#ffffff"},
    "button_box": dict(BOX_STYLE_DEFAULT),
}


def clean_text_style(raw: Any, default: dict[str, Any]) -> dict[str, Any]:
    style = dict(default)
    if not isinstance(raw, dict):
        return style
    style["font"] = _font_file(raw.get("font"))
    style["size"] = int(_ranged(raw.get("size"), default["size"], 8, 300))
    style["bold"] = bool(raw.get("bold", default["bold"]))
    style["italic"] = bool(raw.get("italic", default["italic"]))
    style["align"] = _pick(raw.get("align"), ("left", "center", "right"), default["align"])
    for key in ("color", "hover_color", "stroke_color", "shadow_color"):
        style[key] = _color(raw.get(key), default[key])
    style["stroke_width"] = int(_ranged(raw.get("stroke_width"), default["stroke_width"], 0, 12))
    style["shadow_offset"] = int(_ranged(raw.get("shadow_offset"), default["shadow_offset"], 0, 16))
    style["opacity"] = _ranged(raw.get("opacity"), default["opacity"], 0.0, 1.0)
    return style


def clean_box_style(raw: Any, default: dict[str, Any]) -> dict[str, Any]:
    style = dict(default)
    if not isinstance(raw, dict):
        return style
    for key in ("fill", "hover_fill", "border"):
        style[key] = _color(raw.get(key), default[key])
    style["fill_opacity"] = _ranged(raw.get("fill_opacity"), default["fill_opacity"], 0.0, 1.0)
    style["border_opacity"] = _ranged(raw.get("border_opacity"), default["border_opacity"], 0.0, 1.0)
    style["border_width"] = int(_ranged(raw.get("border_width"), default["border_width"], 0, 12))
    style["radius"] = int(_ranged(raw.get("radius"), default["radius"], 0, 80))
    return style


# The save and load screen: a grid of slots with pictures, pages, and a bar of links.
DEFAULT_SAVE_OPTIONS: dict[str, Any] = {
    "save_heading": "Save game",
    "load_heading": "Load game",
    "columns": 2,  # slots across a page
    "rows": 4,  # slots down a page
    "pages": 2,  # pages of slots (page buttons down the left)
    "gap": 14,  # space between slots, pixels
    "show_nav": True,  # the bar of links along the bottom (Save, Load, Config, Help, Title)
    "card_scale": 100,  # size of each slot: 50 to 100 percent of its share of the page
    "card_radius": 12,  # corner rounding of a slot, pixels
    "card_color": "#1e1c2c",  # the slot's background
    "card_border_color": "#ffffff",  # the slot's border
    "border_width": 1,  # the slot's border, pixels (0 for none)
    "show_thumbnail": True,  # the picture saved with the game
    "show_number": True,  # the slot number
    "show_date": True,  # when it was saved
    "show_text": True,  # the line of story it was saved at
    "empty_text": "NO DATA",  # shown on an empty slot
    "text_size": 18,  # pixels
    "heading_size": 36,  # pixels
    "heading_color": "",  # empty: the story's accent colour
    "text_color": "#f2f2f8",
    "accent_color": "#e8799b",  # the border of a slot under the pointer, and the links
    "page_color": "#2a2d40",  # page buttons
    "page_active_color": "#e8799b",  # the page being shown
    "page_text_color": "#ffffff",
    "page_radius": 8,  # corner rounding of page buttons, pixels
    "background_color": "#0a0a14",  # the colour behind the screen
    "background_image": "",  # a picture in assets/ drawn behind the screen, or empty for the colour
}
SAVE_INT_RANGES = {
    "columns": (1, 4), "rows": (1, 6), "pages": (1, 10), "gap": (0, 40), "card_scale": (50, 100),
    "card_radius": (0, 40), "border_width": (0, 6), "text_size": (10, 32), "heading_size": (20, 72),
    "page_radius": (0, 30),
}
SAVE_BOOL_KEYS = ("show_nav", "show_thumbnail", "show_number", "show_date", "show_text")
SAVE_TEXT_KEYS = ("save_heading", "load_heading", "empty_text")
SAVE_COLOR_KEYS = ("card_color", "card_border_color", "accent_color", "text_color", "heading_color",
                   "page_color", "page_active_color", "page_text_color", "background_color")


def clean_save_options(raw: Any) -> dict[str, Any]:
    options = copy.deepcopy(DEFAULT_SAVE_OPTIONS)
    if not isinstance(raw, dict):
        return options
    for key, (low, high) in SAVE_INT_RANGES.items():
        options[key] = int(_ranged(raw.get(key), options[key], low, high))
    for key in SAVE_BOOL_KEYS:
        options[key] = bool(raw.get(key, options[key]))
    for key in SAVE_TEXT_KEYS:
        if isinstance(raw.get(key), str) and raw[key].strip():
            options[key] = raw[key].strip()[:40 if key != "empty_text" else 24]
    if isinstance(raw.get("background_image"), str):
        options["background_image"] = raw["background_image"].strip()[:200]
    for key in SAVE_COLOR_KEYS:
        options[key] = _color(raw.get(key), DEFAULT_SAVE_OPTIONS[key])
    return options


def clean_title_style(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {}
    d = TITLE_STYLE_DEFAULT
    return {
        "title": clean_text_style(raw.get("title"), d["title"]),
        "button_text": clean_text_style(raw.get("button_text"), d["button_text"]),
        "button_box": clean_box_style(raw.get("button_box"), d["button_box"]),
    }


def _pick(value: Any, allowed: tuple[str, ...], default: str) -> str:
    return value if value in allowed else default


def _clean_title_buttons(raw: Any) -> list[dict[str, Any]]:
    buttons: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        action = item.get("action")
        if action not in TITLE_ACTIONS or action in seen:
            continue
        seen.add(action)
        label = str(item.get("label") or TITLE_ACTIONS[action])[:20]
        buttons.append({"action": action, "label": label, "enabled": bool(item.get("enabled", True))})
    for action, label in TITLE_ACTIONS.items():  # anything missing is added, switched off
        if action not in seen:
            buttons.append({"action": action, "label": label, "enabled": False})
    return buttons


DEFAULT_GALLERY_OPTIONS: dict[str, Any] = {
    "title": "Gallery",  # heading of the gallery screen
    "columns": 3,  # pictures per row (2 to 6)
    "show_locked": True,  # show locked pictures as blank slots; False hides them until unlocked
    "locked_label": "Locked",  # text under a locked picture
    "card_scale": 100,  # size of each card: 50 to 100 percent of its share of the row
    "card_radius": 8,  # corner rounding of a card, 0 to 40 pixels
    "card_color": "#1e1c2c",  # the frame behind a picture
    "background_color": "#0a0a14",  # the colour behind the gallery
    "background_image": "",  # a picture in assets/ drawn behind the gallery, or empty for the colour
    "heading_color": "",  # empty: the story's accent colour
    "text_color": "#e6e6f0",  # captions and the status line
    "accent_color": "#ffffff",  # the border and text of the buttons
}
GALLERY_COLOUR_KEYS = ("card_color", "background_color", "heading_color", "text_color", "accent_color")


def clean_gallery_options(raw: Any) -> dict[str, Any]:
    options = copy.deepcopy(DEFAULT_GALLERY_OPTIONS)
    if not isinstance(raw, dict):
        return options
    if isinstance(raw.get("title"), str) and raw["title"].strip():
        options["title"] = raw["title"].strip()[:40]
    options["columns"] = int(_ranged(raw.get("columns"), options["columns"], 2, 6))
    options["show_locked"] = bool(raw.get("show_locked", options["show_locked"]))
    if isinstance(raw.get("locked_label"), str) and raw["locked_label"].strip():
        options["locked_label"] = raw["locked_label"].strip()[:24]
    options["card_scale"] = int(_ranged(raw.get("card_scale"), options["card_scale"], 50, 100))
    options["card_radius"] = int(_ranged(raw.get("card_radius"), options["card_radius"], 0, 40))
    for key in GALLERY_COLOUR_KEYS:
        options[key] = _color(raw.get(key), DEFAULT_GALLERY_OPTIONS[key])
    if isinstance(raw.get("background_image"), str):
        options["background_image"] = raw["background_image"].strip()[:200]
    return options


def clean_title(raw: Any) -> dict[str, Any]:
    """A complete, valid title screen built from whatever was saved."""
    # A story with no saved title screen yet gets the same full defaults (style,
    # gallery options) as one with a partial saved copy, so nothing is left empty.
    if not isinstance(raw, dict):
        raw = {}
    cfg = copy.deepcopy(DEFAULT_TITLE)
    for key in ("background", "music"):
        if isinstance(raw.get(key), str):
            cfg[key] = raw[key].strip()

    cfg["style"] = clean_title_style(raw.get("style"))
    cfg["gallery_options"] = clean_gallery_options(raw.get("gallery_options"))
    cfg["save_options"] = clean_save_options(raw.get("save_options"))

    t = raw.get("title")
    if isinstance(t, dict):
        cfg["title"]["show"] = bool(t.get("show", cfg["title"]["show"]))
        cfg["title"]["anchor"] = _pick(t.get("anchor"), PLACE_ANCHORS, cfg["title"]["anchor"])
        cfg["title"]["margin"] = _clamp(_num(t.get("margin"), cfg["title"]["margin"]), 0, 600)

    m = raw.get("menu")
    if isinstance(m, dict):
        menu = cfg["menu"]
        menu["anchor"] = _pick(m.get("anchor"), PLACE_ANCHORS, menu["anchor"])
        menu["orientation"] = _pick(m.get("orientation"), ("vertical", "horizontal"), menu["orientation"])
        menu["margin"] = _clamp(_num(m.get("margin"), menu["margin"]), 0, 600)
        menu["button_width"] = _clamp(_num(m.get("button_width"), menu["button_width"]), 80, 800)
        menu["button_height"] = _clamp(_num(m.get("button_height"), menu["button_height"]), 16, 300)
        menu["spacing"] = _clamp(_num(m.get("spacing"), menu["spacing"]), 0, 80)
        menu["scale"] = _clamp(_num(m.get("scale"), menu["scale"]), 0.5, 2.0)

    if "buttons" in raw:
        cfg["buttons"] = _clean_title_buttons(raw.get("buttons"))
    if isinstance(raw.get("help_text"), str):
        cfg["help_text"] = raw["help_text"][:4000]

    gallery: list[dict[str, Any]] = []
    for item in raw.get("gallery", []) if isinstance(raw.get("gallery"), list) else []:
        if isinstance(item, dict) and isinstance(item.get("image"), str) and item["image"].strip():
            gallery.append({
                "image": item["image"].strip(),
                "title": str(item.get("title") or "")[:60],
                "caption": str(item.get("caption") or "")[:200],
                "unlocked": bool(item.get("unlocked", False)),
            })
    cfg["gallery"] = gallery
    return cfg


def title_layout(cfg: dict[str, Any], W: float, H: float) -> dict[str, Any]:
    """Where the title text and each shown button go, in logical pixels.

    Returns ``{"title": (x, y, w, h) or None, "buttons": [(action, label, (x, y, w, h)), ...]}``.
    """
    out: dict[str, Any] = {"title": None, "buttons": []}
    t = cfg["title"]
    if t["show"]:
        tw, th = min(W * 0.8, TITLE_TITLE_SIZE[0]), TITLE_TITLE_SIZE[1]
        x, y = place_block(t["anchor"], t["margin"], tw, th, W, H)
        out["title"] = (x, y, tw, th)

    m = cfg["menu"]
    shown = [b for b in cfg["buttons"] if b["enabled"]]
    if not shown:
        return out
    scale = m["scale"]
    bw, bh = m["button_width"] * scale, m["button_height"] * scale
    gap = m["spacing"] * scale
    count = len(shown)
    vertical = m["orientation"] == "vertical"
    total_w = bw if vertical else count * bw + (count - 1) * gap
    total_h = count * bh + (count - 1) * gap if vertical else bh
    x0, y0 = place_block(m["anchor"], m["margin"], total_w, total_h, W, H)
    for i, button in enumerate(shown):
        if vertical:
            rect = (x0, y0 + i * (bh + gap), bw, bh)
        else:
            rect = (x0 + i * (bw + gap), y0, bw, bh)
        out["buttons"].append((button["action"], button["label"], rect))
    return out
