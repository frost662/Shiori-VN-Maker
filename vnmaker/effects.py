"""Sprite effects: short animations played on a character's picture.

An effect is a name plus a length in milliseconds. The player runs it with a
timer; the engine only queues it, so saved games and previews never animate.
"""

from __future__ import annotations

import math

# Effect name -> label shown to the writer. "none" means no effect.
EFFECTS: dict[str, str] = {
    "shake": "Shake",
    "pop": "Pop",
    "bounce": "Bounce",
    "jump": "Jump",
}
NO_EFFECT = "none"
DEFAULT_MS = 500
MS_LIMITS = (100, 3000)


def valid_effect(name: str) -> bool:
    """True for "none" and every known effect name."""
    return name == NO_EFFECT or name in EFFECTS


def offset(kind: str, t: float) -> tuple[float, float, float]:
    """Motion for an effect at progress ``t`` (0 = start, 1 = finished).

    Returns (dx, dy, scale): dx and dy are fractions of the screen width and
    height (dy is upwards), scale multiplies the picture size.
    """
    t = min(1.0, max(0.0, t))
    if kind == "shake":
        return (math.sin(t * math.pi * 10) * 0.018 * (1 - t), 0.0, 1.0)
    if kind == "pop":
        return (0.0, 0.0, 1.0 + 0.12 * math.sin(math.pi * t))
    if kind == "bounce":
        return (0.0, 0.07 * abs(math.sin(math.pi * 2 * t)) * (1 - t), 1.0)
    if kind == "jump":
        return (0.0, 0.09 * math.sin(math.pi * t), 1.0)
    return (0.0, 0.0, 1.0)
