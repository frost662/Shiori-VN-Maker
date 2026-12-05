"""The Dialogue box tab of the Game buttons and config screen dialog.

The preview is drawn by the same renderer the player uses, so it matches the game.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QSizePolicy, QSpinBox, QVBoxLayout, QWidget

from ..engine import SayEvent
from ..render import Renderer
from ..textbox import LIMITS, clean_textbox
from .style_widgets import ColourButton

SAMPLE_TEXT = ("This is how your dialogue will look. When a line is long it wraps onto more lines, "
               "so you can check the box fits your story.")


class TextboxPreview(QWidget):
    """A stand-in picture of the game screen with the dialogue box drawn where the player sees it."""

    def __init__(self, renderer: Renderer, speaker: tuple[str, str]):
        super().__init__()
        self.renderer = renderer
        self.speaker_name, self.speaker_color = speaker
        self.cfg = clean_textbox({})
        self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_config(self, cfg: dict) -> None:
        self.cfg = cfg
        self.update()

    def paintEvent(self, _event) -> None:
        r = self.renderer
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale = min(self.width() / r.W, self.height() / r.H)
        p.translate((self.width() - r.W * scale) / 2, (self.height() - r.H * scale) / 2)
        p.scale(scale, scale)
        # a stand-in for the story: sky and ground
        p.fillRect(0, 0, r.W, r.H, QColor("#2c3a4a"))
        p.fillRect(0, int(r.H * 0.6), r.W, int(r.H * 0.4), QColor("#3d4f3a"))
        event = SayEvent("preview", self.speaker_name, self.speaker_color, SAMPLE_TEXT)
        r.paint_textbox(p, event, float(len(SAMPLE_TEXT)), blink=False, box_settings=self.cfg)
        p.end()


class TextboxTab(QWidget):
    """Colours, border, size and position of the box the dialogue appears in."""

    def __init__(self, doc, current):
        super().__init__()
        self.cfg = clean_textbox(current)
        self.renderer = Renderer(doc.project)
        names = [c.name for c in doc.project.characters.values()]
        speaker = (names[0] if names else "Name", next((c.color for c in doc.project.characters.values()), "#e8799b"))
        self.preview = TextboxPreview(self.renderer, speaker)

        self.colours: dict[str, ColourButton] = {}
        self.spins: dict[str, QSpinBox | QDoubleSpinBox] = {}
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        for key, label in (("fill", "Box colour"), ("border", "Border colour"), ("text_color", "Text colour")):
            self.colours[key] = ColourButton(self.cfg[key])
            self.colours[key].changed.connect(self._changed)
            form.addRow(label, self.colours[key])
        for key, label, suffix, percent in (
            ("fill_opacity", "Box opacity", " %", True),
            ("border_opacity", "Border opacity", " %", True),
            ("border_width", "Border width", " px", False),
            ("radius", "Corner rounding", " px", False),
            ("height", "Box height", " px", False),
            ("bottom", "Distance from the bottom", " px", False),
            ("side", "Distance from the sides", " px", False),
            ("inset", "Space around the text", " px", False),
            ("text_size", "Text size", " px", False),
            ("name_size", "Speaker name size", " px", False),
        ):
            low, high = LIMITS[key]
            spin = QSpinBox()
            if percent:
                spin.setRange(0, 100)
                spin.setValue(round(float(self.cfg[key]) * 100))
            else:
                spin.setRange(int(low), int(high))
                spin.setValue(int(self.cfg[key]))
            spin.setSuffix(suffix)
            spin.valueChanged.connect(self._changed)
            self.spins[key] = spin
            form.addRow(label, spin)
        note = QLabel("Changes show in the preview as you make them. Pictures, the name tag colour and the "
                      "choice buttons are set elsewhere.")
        note.setObjectName("dim")
        note.setWordWrap(True)

        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.addLayout(form)
        left_lay.addWidget(note)
        left_lay.addStretch(1)
        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.addWidget(QLabel("Preview (updates as you change things)"))
        right_lay.addWidget(self.preview, 1)
        row = QHBoxLayout(self)
        row.addWidget(left, 1)
        row.addWidget(right, 1)
        self._changed()

    def _collect(self) -> dict:
        raw = {key: button.value() for key, button in self.colours.items()}
        for key, spin in self.spins.items():
            raw[key] = spin.value() / 100 if key.endswith("_opacity") else spin.value()
        return clean_textbox(raw)

    def _changed(self, *_args) -> None:
        self.cfg = self._collect()
        self.preview.set_config(self.cfg)

    def result(self) -> dict:
        return self._collect()
