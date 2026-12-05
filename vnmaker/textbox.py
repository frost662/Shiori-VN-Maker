"""Settings for the dialogue box: where it sits, its colours, border, corners and text sizes.

Stored in the story as ``ui["dialogue_box"]``. Stories saved before this existed get the
defaults, which draw the same box as before, so nothing changes until someone edits it.
"""
from __future__ import annotations

from typing import Any

DEFAULT_BOX: dict[str, Any] = {
    "fill": "#0c0c1c",          # box colour
    "fill_opacity": 0.80,       # 0 (see-through) to 1 (solid)
    "border": "#ffffff",
    "border_opacity": 0.47,
    "border_width": 2,          # px, 0 for no border
    "radius": 22,               # corner rounding, px
    "height": 200,              # box height, px
    "bottom": 36,               # distance from the bottom of the screen, px
    "side": 48,                 # distance from the left and right edges, px
    "inset": 40,                # space between the box edge and the text, px
    "text_color": "#ffffff",
    "text_size": 30,            # px
    "name_size": 28,            # px, for the speaker's name tag
}

# (low, high) limits for the numbers; the editor and the player both use them.
LIMITS: dict[str, tuple[float, float]] = {
    "fill_opacity": (0.0, 1.0),
    "border_opacity": (0.0, 1.0),
    "border_width": (0, 12),
    "radius": (0, 80),
    "height": (80, 600),
    "bottom": (0, 600),
    "side": (0, 600),
    "inset": (0, 200),
    "text_size": (8, 90),
    "name_size": (8, 90),
}
COLOURS = ("fill", "border", "text_color")


def clean_textbox(raw: Any) -> dict[str, Any]:
    """The dialogue box settings with every value kept to something that can be drawn."""
    out = dict(DEFAULT_BOX)
    if not isinstance(raw, dict):
        return out
    for key in COLOURS:
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
    for key, (low, high) in LIMITS.items():
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        value = min(max(float(value), low), high)
        out[key] = float(value) if isinstance(DEFAULT_BOX[key], float) else int(round(value))
    return out
