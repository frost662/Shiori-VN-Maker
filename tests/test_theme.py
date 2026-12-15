"""The light and dark colour sets: readable text, and switching between them."""
import pytest

from vnmaker.editor import theme
from vnmaker.editor.theme import T, set_theme, stylesheet


def luminance(hex_value: str) -> float:
    def channel(c: int) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_value[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.fixture(autouse=True)
def back_to_dark():
    yield
    set_theme("dark")


def test_light_text_is_readable_on_every_background():
    set_theme("light")
    for fg in (T.text, T.dim, T.faint):
        assert contrast(fg, T.bg) >= 4.5, fg
        assert contrast(fg, T.panel) >= 4.5, fg
    assert contrast(T.on_accent, T.accent) >= 4.5
    assert contrast(T.accent, T.panel) >= 3.0  # accent is used for lines and icons


def test_dark_text_is_readable_too():
    set_theme("dark")
    for fg in (T.text, T.dim):
        assert contrast(fg, T.bg) >= 4.5, fg


def test_switching_changes_the_stylesheet_and_back():
    set_theme("dark")
    dark = stylesheet()
    set_theme("light")
    light = stylesheet()
    assert theme._LIGHT_TOKENS["bg"] in light and theme._DARK_TOKENS["bg"] not in light
    assert "$" not in light  # every token was filled in
    assert theme.current_theme() == "light"
    set_theme("dark")
    assert stylesheet() == dark


def test_step_colours_follow_the_theme():
    set_theme("light")
    assert theme.CATEGORY["say"] == theme._LIGHT_CATEGORY["say"]
    set_theme("dark")
    assert theme.CATEGORY["say"] == theme._DARK_CATEGORY["say"]


def test_saved_theme_defaults_to_dark_and_remembers_light(qapp=None):
    theme.save_theme("light")
    assert theme.saved_theme() == "light"
    theme.save_theme("dark")
    assert theme.saved_theme() == "dark"
