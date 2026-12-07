"""The tutorial content (no Qt): every section is complete and the export works."""
from vnmaker.tutorial import SECTIONS, to_html, to_markdown
from vnmaker.model import BLOCK_FIELDS


def test_every_section_has_an_id_title_and_content():
    ids = [s["id"] for s in SECTIONS]
    assert len(ids) == len(set(ids))
    for section in SECTIONS:
        assert section["title"].strip()
        assert section["blocks"], section["id"]


def test_every_step_type_is_explained():
    text = " ".join(
        str(item) for section in SECTIONS for block in section["blocks"] if block[0] == "list"
        for item in (name for name, _ in block[1])
    ) + " ".join(
        str(block[1]) for section in SECTIONS for block in section["blocks"] if block[0] == "h"
    )
    for step_type in ("Dialogue", "Background", "Show character", "Hide character", "Choice",
                      "Change variable", "If", "Jump to scene", "Music", "Sound effect", "Voice", "Effect", "The End"):
        assert step_type in text, step_type
    assert set(BLOCK_FIELDS) <= {"bg", "show", "hide", "effect", "say", "choice", "set", "if", "jump", "music", "sfx", "voice", "end"}


def test_markdown_has_every_section_and_no_broken_tables():
    md = to_markdown()
    for section in SECTIONS:
        assert f"## {section['title']}" in md
    for line in md.splitlines():
        if line.startswith("|"):
            assert line.endswith("|")


def test_html_escapes_angle_brackets():
    section = {"id": "x", "title": "T", "blocks": [("p", "use <b> & more")]}
    html = to_html(section)
    assert "&lt;b&gt;" in html and "&amp;" in html
