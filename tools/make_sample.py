"""Builds samples/rainy_station: placeholder art plus a small branching story.

Run:  python tools/make_sample.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPen  # noqa: E402

from vnmaker.model import Block, Project  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "samples" / "rainy_station"


def background(path: Path, top: str, bottom: str, rain: bool, warm: bool) -> None:
    img = QImage(1280, 720, QImage.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(0, 0, 0, 720)
    grad.setColorAt(0, QColor(top))
    grad.setColorAt(1, QColor(bottom))
    p.fillRect(0, 0, 1280, 720, grad)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 90))
    p.drawRect(0, 560, 1280, 160)  # floor / platform
    if warm:
        for x in (200, 640, 1080):  # hanging lamps
            p.setBrush(QColor(255, 214, 140, 70))
            p.drawEllipse(QPointF(x, 150), 120, 120)
            p.setBrush(QColor(255, 226, 170))
            p.drawEllipse(QPointF(x, 150), 26, 26)
            p.setPen(QPen(QColor(40, 30, 20), 3))
            p.drawLine(x, 0, x, 124)
            p.setPen(Qt.NoPen)
    else:
        p.setBrush(QColor(20, 24, 44))
        for x in range(0, 1280, 260):  # pillars
            p.drawRect(x + 80, 120, 40, 460)
        p.setBrush(QColor(255, 240, 180, 200))
        p.drawEllipse(QPointF(940, 210), 22, 22)  # signal light
    if rain:
        p.setPen(QPen(QColor(190, 210, 255, 90), 2))
        for i in range(150):
            x = (i * 97) % 1280
            y = (i * 211) % 700
            p.drawLine(x, y, x - 8, y + 26)
    p.end()
    img.save(str(path))


def character(path: Path, hair: str, outfit: str, expression: str) -> None:
    img = QImage(360, 760, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(outfit))
    p.drawRoundedRect(QRectF(70, 300, 220, 460), 70, 70)  # body
    p.setBrush(QColor("#f1d3b8"))
    p.drawRect(QRectF(158, 250, 44, 70))  # neck
    p.drawEllipse(QRectF(90, 70, 180, 200))  # face
    p.setBrush(QColor(hair))
    p.drawChord(QRectF(80, 50, 200, 190), 0, 180 * 16)  # fringe
    p.drawRoundedRect(QRectF(80, 120, 28, 150), 14, 14)
    p.drawRoundedRect(QRectF(252, 120, 28, 150), 14, 14)
    p.setBrush(QColor("#2a2233"))
    p.drawEllipse(QRectF(132, 160, 22, 30))
    p.drawEllipse(QRectF(206, 160, 22, 30))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#6a3b3b"), 5, Qt.SolidLine, Qt.RoundCap))
    if expression == "smile":
        p.drawArc(QRectF(146, 192, 68, 44), 200 * 16, 140 * 16)
    elif expression == "worried":
        p.drawArc(QRectF(150, 216, 60, 30), 20 * 16, 140 * 16)
        p.drawLine(128, 146, 156, 156)
        p.drawLine(232, 146, 204, 156)
    else:
        p.drawLine(152, 222, 208, 222)
    p.end()
    img.save(str(path))


def build() -> None:
    assets = OUT / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    background(assets / "station.png", "#2b3a67", "#10142b", rain=True, warm=False)
    background(assets / "cafe.png", "#7a4b32", "#2b1a14", rain=False, warm=True)
    character(assets / "mira_neutral.png", "#3b2a4d", "#c0504d", "neutral")
    character(assets / "mira_smile.png", "#3b2a4d", "#c0504d", "smile")
    character(assets / "ken_neutral.png", "#1f3b2e", "#3d6fb0", "neutral")
    character(assets / "ken_worried.png", "#1f3b2e", "#3d6fb0", "worried")

    p = Project(title="Rainy Station")
    p.variables["trust"] = 0
    p.add_character("mira", "Mira", "#ff8fa3").sprites.update(
        neutral="assets/mira_neutral.png", smile="assets/mira_smile.png"
    )
    p.add_character("ken", "Ken", "#7fb2ff").sprites.update(
        neutral="assets/ken_neutral.png", worried="assets/ken_worried.png"
    )

    B = Block.new
    s = p.add_scene("platform", "On the platform")
    s.blocks = [
        B("bg", image="assets/station.png"),
        B("say", text="The last train was delayed again. Rain hammered the roof of the empty platform."),
        B("show", char="mira", sprite="neutral", pos="left"),
        B("say", speaker="mira", text="You're waiting for the 11:40 too? It might not come at all, you know."),
        B("choice", prompt="What do you do?", options=[
            {"text": "Offer her half of your umbrella", "goto": "umbrella"},
            {"text": "Nod politely and stay quiet", "goto": "quiet"},
        ]),
    ]
    s = p.add_scene("umbrella", "Umbrella")
    s.blocks = [
        B("set", var="trust", op="+", value=2),
        B("show", char="mira", sprite="smile", pos="left"),
        B("say", speaker="mira", text="Oh! That's really kind. Honestly, I was starting to feel invisible."),
        B("jump", goto="cafe"),
    ]
    s = p.add_scene("quiet", "Quiet")
    s.blocks = [
        B("say", text="Minutes crawl by. The rain doesn't let up."),
        B("show", char="ken", sprite="worried", pos="right"),
        B("say", speaker="ken", text="Announcement just now: no more trains tonight. There's a cafe across the street, still open."),
        B("jump", goto="cafe"),
    ]
    s = p.add_scene("cafe", "The cafe")
    s.blocks = [
        B("hide", char="ken"),
        B("bg", image="assets/cafe.png"),
        B("show", char="mira", sprite="neutral", pos="center"),
        B("say", speaker="mira", text="Hot chocolate at midnight. Terrible idea. I'm in."),
        B("set", var="trust", op="+", value=1),
        B("choice", prompt="Mira asks about your day.", options=[
            {"text": "Tell her the truth: it was a long one", "goto": "honest"},
            {"text": "Say it was fine", "goto": "fine"},
            {"text": "Ask about her instead (needs trust 3)", "goto": "honest",
             "cond": {"var": "trust", "cmp": ">=", "value": 3}},
        ]),
    ]
    s = p.add_scene("honest", "Honest")
    s.blocks = [
        B("set", var="trust", op="+", value=2),
        B("show", char="mira", sprite="smile", pos="center"),
        B("say", speaker="mira", text="Thank you for saying that. Most people don't."),
        B("if", var="trust", cmp=">=", value=4, goto="good_end"),
        B("jump", goto="plain_end"),
    ]
    s = p.add_scene("fine", "Fine")
    s.blocks = [B("say", speaker="mira", text="Right. Fine. Same here."), B("jump", goto="plain_end")]
    s = p.add_scene("good_end", "Good ending")
    s.blocks = [
        B("say", text="By the time the first morning train arrived, you had each other's numbers. (trust: {trust})"),
        B("end"),
    ]
    s = p.add_scene("plain_end", "Plain ending")
    s.blocks = [
        B("say", text="You caught the first train home, alone with your thoughts. (trust: {trust})"),
        B("end"),
    ]
    p.save(OUT / "story.vnproj")
    print(f"Wrote {OUT / 'story.vnproj'}")


if __name__ == "__main__":
    app = QGuiApplication([])
    build()
