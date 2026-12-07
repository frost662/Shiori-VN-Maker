"""The visual novel player (PySide6, no browser involved).

Everything is painted in the project's logical resolution (1280x720 by
default) and scaled to fit the window, so a story looks the same at any size.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QPointF,
    QRectF,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

try:  # audio is optional: the story must still play without it
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect

    HAVE_AUDIO = True
except Exception:  # pragma: no cover - depends on the machine
    HAVE_AUDIO = False

from .config_screen import ConfigScreen
from .extras import GalleryPanel, HelpPanel, is_unlocked
from .overlay import BacklogPanel
from .saveload import SaveLoadPanel, decode_shot, encode_shot, load_backdrop
from .styling import family_for, paint_title_screen, register_fonts
from .engine import (
    ChoiceEvent,
    EndEvent,
    SayEvent,
    StoryEngine,
    StoryError,
)
from .effects import offset as effect_offset
from .model import Project
from .render import Renderer
from .ui_config import (
    window_size_of,
    clean_shortcuts,
    clean_style,
    clean_title,
    load_prefs,
    resolve_settings,
    save_prefs,
    settings_defs,
    shortcut_layout,
    title_layout,
)

SLOT_COUNT = 8
WINDOW_TITLE_ALLOWANCE = 40  # room for the window's title bar when the window is made to fit the screen
TEXT_SPEEDS ={"Slow": 25, "Normal": 45, "Fast": 90, "Instant": 100000}


def default_save_dir(project: Project) -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)
    safe = re.sub(r"[^\w\-]+", "_", project.title).strip("_") or "story"
    return Path(base) / "VNMaker" / safe / "saves"


class Audio:
    """Music loop plus one-shot sound effects; silently does nothing on failure."""

    def __init__(self, project: Project):
        self.project = project
        self.music = ""
        self.enabled = HAVE_AUDIO
        self.sound = 0.8  # sound effects volume, 0 to 1 (set from the config screen)
        self._sfx: list = []
        self._voice_fx = None  # the voice clip playing now, if any
        if self.enabled:
            try:
                self._out = QAudioOutput()
                self._out.setVolume(0.6)
                self._player = QMediaPlayer()
                self._player.setAudioOutput(self._out)
                self._player.setLoops(QMediaPlayer.Loops.Infinite)
            except Exception:
                self.enabled = False

    def set_volume(self, music: float, sound: float) -> None:
        self.sound = max(0.0, min(1.0, sound))
        if self.enabled and hasattr(self, "_out"):
            try:
                self._out.setVolume(max(0.0, min(1.0, music)))
            except Exception:
                pass

    def set_music(self, rel: str) -> None:
        if not self.enabled or rel == self.music:
            return
        self.music = rel
        try:
            if not rel:
                self._player.stop()
                return
            path = self.project.asset_path(rel)
            if path.is_file():
                self._player.setSource(QUrl.fromLocalFile(str(path)))
                self._player.play()
        except Exception:
            self.enabled = False

    def play_voice(self, rel: str) -> None:
        """Play one voice clip. A new clip cuts off the one playing before it."""
        if not self.enabled:
            return
        try:
            if self._voice_fx is not None:
                self._voice_fx.stop()
            path = self.project.asset_path(rel)
            if not path.is_file():
                return
            clip = QSoundEffect()
            clip.setSource(QUrl.fromLocalFile(str(path)))
            clip.setVolume(self.sound)
            clip.play()
            self._voice_fx = clip
        except Exception:
            pass

    def play_sfx(self, rel: str) -> None:
        if not self.enabled:
            return
        try:
            path = self.project.asset_path(rel)
            if not path.is_file():
                return
            effect = QSoundEffect()
            effect.setSource(QUrl.fromLocalFile(str(path)))
            effect.setVolume(self.sound)
            effect.play()
            self._sfx.append(effect)
            del self._sfx[:-8]
        except Exception:
            pass

    def stop(self) -> None:
        if self.enabled:
            try:
                self._player.stop()
            except Exception:
                pass
            self.music = ""


def _anchor(start: int, old_len: int, new_len: int, start_moved: bool, end_moved: bool, centre: bool) -> int:
    """Where a side of the window starts once its length changes to ``new_len``."""
    if start_moved and not end_moved:  # the start edge was dragged, so the far edge stays put
        return start + old_len - new_len
    if centre and not start_moved and not end_moved:
        return start + (old_len - new_len) // 2
    return start


def stage_fit(W: float, H: float, w: float, h: float) -> tuple[float, QPointF]:
    """How the story's picture (W x H) is drawn in a window of w x h: its scale, and where its corner goes.

    The picture keeps its shape and is centred; any spare space is left black. Every button and
    picture is placed in the story's own coordinates, so it keeps its place on the picture at any size.
    """
    scale = min(w / W, h / H)
    return scale, QPointF((w - W * scale) / 2, (h - H * scale) / 2)


class VNPlayer(QWidget):
    FADE_MS = 380

    def __init__(self, project: Project, save_dir: Path | None = None, parent=None):
        super().__init__(parent)
        if project.icon and project.asset_path(project.icon).is_file():
            from PySide6.QtGui import QIcon
            self.setWindowIcon(QIcon(str(project.asset_path(project.icon))))
        self.project = project
        self.W, self.H = project.width, project.height
        self.engine = StoryEngine(project)
        self.audio = Audio(project)
        self.save_dir = Path(save_dir) if save_dir else default_save_dir(project)

        self.mode = "title"
        self.story_event = None
        self.cps = TEXT_SPEEDS["Normal"]
        self.auto = False
        self.skip = False
        self._skip_hold = False
        self._shown = 0.0
        self._idle = 0.0
        self._last = time.monotonic()
        self._hover = -1
        self._buttons: list[tuple[QRectF, str]] = []
        self._toast = ("", 0.0)
        self._scale = 1.0
        self._offset = QPointF(0, 0)

        self.r = Renderer(project)
        self._fade = 1.0
        self._fade_prev_bg = ""
        self._fade_chars: set[str] = set()
        self._motions: list[tuple[str, str, int, float]] = []  # (character, effect, ms, started)
        self._fade_t0 = 0.0

        # The author's button bar and config screen, and the player's own choices.
        self.config_path = self.save_dir / "config.json"
        self.shortcuts = clean_shortcuts(project.ui.get("shortcuts"))
        self.style = clean_style(project.ui.get("config_style"))
        self.setting_defs = settings_defs(project.ui.get("settings"))
        self.prefs = resolve_settings(self.setting_defs, load_prefs(self.config_path))
        self._bar: list[tuple[QRectF, str, str]] = []  # (rect, action, label)
        self._bar_hover = -1
        self._skip_at_choice = False  # resume skipping after the choice, if the player wants that
        self._paused = False  # True while a dialog is open, so the story waits
        self._overlay = None  # the panel open over the story (settings, gallery...), if any
        self._applied_display: str | None = None
        self._applied_size: str | None = None
        self.fonts = register_fonts(project)  # custom font files in assets/
        self.title_cfg = clean_title(project.ui.get("title_screen"))
        self._title_rect: QRectF | None = None
        self._title_labels: list[str] = []
        self.unlock_path = self.save_dir / "unlocked.json"
        self.unlocked: set[str] = self._load_unlocks()
        self._layout_bar()

        self.setWindowTitle(project.title)
        self.setMinimumSize(640, 360)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._layout_buttons()
        self.apply_settings()
        if self.mode == "title":
            self._play_title_music()

    # ------------------------------------------------------------------ setup
    def _available_size(self) -> QSize:
        """The space on the screen the window may take up."""
        screen = self.screen() or QApplication.primaryScreen()
        avail = screen.availableGeometry()
        return QSize(avail.width(), avail.height() - WINDOW_TITLE_ALLOWANCE)

    def apply_window_size(self) -> None:
        """Set the window to the size chosen on the config screen.

        Only a windowed game has its own size; a full-screen one takes the screen's. A size bigger
        than the screen is made smaller to fit it, and keeps its 16:9 shape.
        """
        if self.isFullScreen():
            return
        width, height = window_size_of(self.prefs.get("window_size"))
        room = self._available_size()
        fit = min(1.0, room.width() / width, room.height() / height)
        self.resize(round(width * fit), round(height * fit))

    def apply_settings(self) -> None:
        """Make the screen and the sound match the current settings."""
        p = self.prefs
        self.cps = float(p.get("text_speed", TEXT_SPEEDS["Normal"]))
        self.textbox_opacity = max(0.0, min(1.0, float(p.get("window_opacity", 100)) / 100))
        self.audio.set_volume(float(p.get("music_volume", 60)) / 100, float(p.get("sound_volume", 80)) / 100)
        display = p.get("display")
        if self.isWindow() and display != self._applied_display:
            # only when the setting itself changes, so F11 or F still works in between
            if display == "fullscreen":
                self.setWindowState(self.windowState() | Qt.WindowFullScreen)
            elif self.isFullScreen():
                self.showNormal()
            self._applied_display = display
        size = p.get("window_size")
        if self.isWindow() and not self.isFullScreen() and size != self._applied_size:
            self._applied_size = size
            self.apply_window_size()
        self.update()

    def _set_pref(self, key: str, value) -> None:
        self.prefs[key] = value
        self.apply_settings()
        self._save_prefs()

    def _save_prefs(self) -> None:
        try:
            save_prefs(self.config_path, self.prefs)
        except OSError as exc:
            self._notify(f"Could not save settings: {exc}")

    def _open_config(self) -> None:
        if not self.setting_defs:
            self._notify("This story has no settings to change")
            return

        def live(values: dict) -> None:
            self.prefs = dict(values)
            self.apply_settings()

        look = dict(self.style, font_family=family_for(self.fonts, self.style["font"]))
        panel = ConfigScreen(self, self.setting_defs, self.prefs, look, on_change=live)
        # saved when the panel is left; connected before _present, so it runs first
        panel.closed.connect(lambda: self._finish_config(panel))
        self._present(panel)

    def _finish_config(self, panel: ConfigScreen) -> None:
        self.prefs = panel.values()
        self.apply_settings()
        self._save_prefs()
    def _layout_bar(self) -> None:
        self._bar = [
            (QRectF(*rect), action, label)
            for action, label, rect in shortcut_layout(self.shortcuts, self.W, self.H)
        ]

    # ------------------------------------------------------------- game flow
    def new_game(self) -> None:
        self.mode = "game"
        self.auto = False
        self.skip = False
        self._fade_chars = set()
        self._motions = []
        self.audio.stop()
        self._run(self.engine.start)

    def to_title(self) -> None:
        self.mode = "title"
        self.story_event = None
        self.audio.stop()
        self._play_title_music()
        self.skip = self.auto = False
        self._layout_buttons()
        self.update()

    def _run(self, fn) -> None:
        state = self.engine.state
        prev_bg = state.bg
        prev_stage = {k: v.sprite for k, v in state.stage.items()}
        try:
            event = fn()
        except StoryError as exc:
            QMessageBox.critical(self, "The story has a problem", str(exc))
            self.to_title()
            return
        self._show_event(event, prev_bg, prev_stage)

    def _show_event(self, event, prev_bg: str | None, prev_stage: dict[str, str] | None) -> None:
        self.story_event = event
        self._note_unlock(self.engine.state.bg)
        self._shown = 0.0
        self._idle = 0.0
        state = self.engine.state
        if prev_bg is not None and not (self.skip or self._skip_hold) and self.prefs.get("screen_effects", True):
            changed_bg = state.bg != prev_bg and state.bg_fade
            self._fade_chars = {
                k for k, v in state.stage.items() if (prev_stage or {}).get(k) != v.sprite
            }
            if changed_bg or self._fade_chars:
                self._fade_prev_bg = prev_bg if changed_bg else state.bg
                self._fade = 0.0
                self._fade_t0 = time.monotonic()
        else:
            self._fade = 1.0
        self.audio.set_music(state.music)
        for sfx in self.engine.drain_sfx():
            self.audio.play_sfx(sfx)
        for clip in self.engine.drain_voice():
            if not (self.skip or self._skip_hold):  # voice is not heard while skipping
                self.audio.play_voice(clip)
        for cid, kind, ms in self.engine.drain_effects():
            if not (self.skip or self._skip_hold):  # effects are not shown while skipping
                self._motions.append((cid, kind, ms, time.monotonic()))
        if isinstance(event, ChoiceEvent):
            self._skip_at_choice = (self.skip or self._skip_hold) and bool(self.prefs.get("resume_skip", True))
            self.skip = False
            self._skip_hold = False
        self._layout_buttons()
        self.update()

    def _advance(self) -> None:
        if self.mode != "game":
            return
        ev = self.story_event
        if isinstance(ev, SayEvent):
            if self._shown < len(ev.text):
                self._shown = float(len(ev.text))
                self.update()
                return
            self._run(self.engine.advance)
        elif isinstance(ev, EndEvent):
            self.to_title()

    def _choose(self, index: int) -> None:
        if self._skip_at_choice:
            self.skip = True
            self._skip_at_choice = False
        self._run(lambda: self.engine.choose(index))

    # --------------------------------------------------------- title extras
    def _play_title_music(self) -> None:
        self.audio.set_music(self.title_cfg["music"])

    def _load_unlocks(self) -> set[str]:
        try:
            data = json.loads(self.unlock_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        return {item for item in data if isinstance(item, str)} if isinstance(data, list) else set()

    def _note_unlock(self, rel: str) -> None:
        """A picture shown as a background joins the gallery (once, kept on disk)."""
        if not rel or rel in self.unlocked:
            return
        self.unlocked.add(rel)
        try:
            self.save_dir.mkdir(parents=True, exist_ok=True)
            self.unlock_path.write_text(json.dumps(sorted(self.unlocked), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass  # the picture stays unlocked for this session

    def _open_gallery(self) -> None:
        entries = self.title_cfg["gallery"]
        if not entries:
            self._notify("The gallery is empty")
            return
        self._present(GalleryPanel(
            self.project, entries, self.unlocked, self.title_cfg["gallery_options"], self.style["accent"]))
    def _show_help(self) -> None:
        self._present(HelpPanel(self.title_cfg["help_text"]))

    def _present(self, panel) -> None:
        """Show a panel (settings, gallery, saves, backlog, help) inside this window, over the story."""
        self._close_overlay()
        self._overlay = panel
        panel.setParent(self)
        panel.setGeometry(self.rect())
        panel.closed.connect(self._close_overlay)
        self._paused = True
        panel.show()
        panel.raise_()
        panel.setFocus()
        self.update()

    def _close_overlay(self) -> None:
        panel = self._overlay
        if panel is None:
            return
        self._overlay = None
        self._paused = False
        panel.hide()
        panel.deleteLater()
        self.setFocus()
        self.update()
    # ------------------------------------------------------------------ saves
    def _slot_path(self, slot: str) -> Path:
        return self.save_dir / f"slot_{slot}.json"

    def _read_slot(self, slot: str) -> dict | None:
        try:
            return json.loads(self._slot_path(slot).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def save_slot(self, slot: str) -> bool:
        if self.mode != "game" or self.story_event is None or isinstance(self.story_event, EndEvent):
            self._notify("Nothing to save here")
            return False
        preview = ""
        if isinstance(self.story_event, SayEvent):
            preview = self.story_event.text
        elif isinstance(self.story_event, ChoiceEvent):
            preview = self.story_event.prompt or "(a choice)"
        data = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "preview": preview[:60],
            "snapshot": self.engine.snapshot(),
            "shot": encode_shot(self.grab()),  # the picture shown on the save screen
        }
        try:
            self.save_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.save_dir, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False)
            os.replace(tmp, self._slot_path(slot))
        except OSError as exc:
            QMessageBox.warning(self, "Could not save", str(exc))
            return False
        self._notify("Game saved")
        return True

    def load_slot(self, slot: str) -> bool:
        data = self._read_slot(slot)
        if not data:
            self._notify("No save in that slot")
            return False
        try:
            event = self.engine.restore(data["snapshot"])
        except (StoryError, KeyError, TypeError) as exc:
            QMessageBox.warning(self, "Could not load", f"That save can't be used: {exc}")
            return False
        self.mode = "game"
        self.auto = self.skip = False
        self._fade = 1.0
        self._show_event(event, None, None)
        if isinstance(event, SayEvent):
            self._shown = float(len(event.text))
        self._notify("Game loaded")
        return True

    def _slot_dialog(self, saving: bool) -> None:
        options = self.title_cfg["save_options"]
        slots = []
        for i in range(options["columns"] * options["rows"] * options["pages"]):
            data = self._read_slot(str(i + 1)) or {}
            slots.append({
                "index": i,
                "number": i + 1,
                "enabled": saving or bool(data),
                "time": data.get("time", ""),
                "preview": data.get("preview", ""),
                "shot": decode_shot(data.get("shot")),
            })
        nav = ["save", "load", "config", "help", "title"] if self.mode == "game" else ["load", "config", "help"]
        panel = SaveLoadPanel(
            "save" if saving else "load", slots, options, accent=self.style["accent"], nav=nav,
            backdrop=load_backdrop(self.project, options["background_image"]))

        def chosen(index: int) -> None:
            self._close_overlay()
            slot = str(index + 1)
            self.save_slot(slot) if saving else self.load_slot(slot)

        panel.chosen.connect(chosen)
        panel.navigate.connect(self._save_nav)
        self._present(panel)

    def _save_nav(self, action: str) -> None:
        """A link along the bottom of the save or load screen."""
        self._close_overlay()
        if action == "save":
            self._slot_dialog(saving=True)
        elif action == "load":
            self._slot_dialog(saving=False)
        elif action == "config":
            self._open_config()
        elif action == "help":
            self._show_help()
        elif action == "title":
            self.to_title()

    def _show_backlog(self) -> None:
        self._present(BacklogPanel(self.engine.state.backlog))

    def _notify(self, text: str) -> None:
        self._toast = (text, time.monotonic() + 1.6)
        self.update()

    # ------------------------------------------------------------------ timing
    def _motion(self, cid: str, now: float) -> tuple[float, float, float]:
        """Summed effect motion for one character right now (see vnmaker/effects.py)."""
        dx = dy = 0.0
        k = 1.0
        for who, kind, ms, started in self._motions:
            t = (now - started) * 1000 / max(1, ms)
            if who == cid and 0 <= t < 1:
                a, b, scale = effect_offset(kind, t)
                dx += a
                dy += b
                k *= scale
        return dx, dy, k

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(now - self._last, 0.25)
        self._last = now
        self._motions = [m for m in self._motions if (now - m[3]) * 1000 < max(1, m[2])]
        if self._fade < 1.0:
            t = min(1.0, (now - self._fade_t0) * 1000 / self.FADE_MS)
            self._fade = t * t * (3 - 2 * t)  # smoothstep ease; exactly 1.0 at the end
        if self.mode != "game" or self._paused:
            return
        ev = self.story_event
        skipping = self.skip or self._skip_hold
        if isinstance(ev, SayEvent):
            total = len(ev.text)
            if self._shown < total:
                self._shown = float(total) if skipping else min(total, self._shown + self.cps * dt)
                self._idle = 0.0
            else:
                self._idle += dt
                if skipping and self._idle > 0.06:
                    self._advance()
                    return
                extra_pause = 0.5 * float(self.prefs.get("auto_pause", 0))
                if self.auto and self._idle > 0.9 + 0.035 * total + extra_pause:
                    self._advance()
                    return
        elif isinstance(ev, EndEvent):
            self.skip = False
        self.update()

    # ----------------------------------------------------------------- layout
    def _layout_buttons(self) -> None:
        W, H = self.W, self.H
        self._buttons = []
        self._hover = -1
        self._title_rect = None
        self._title_labels = []
        if self.mode == "title":
            layout = title_layout(self.title_cfg, W, H)
            if layout["title"] is not None:
                self._title_rect = QRectF(*layout["title"])
            for action, label, rect in layout["buttons"]:
                self._buttons.append((QRectF(*rect), action))
                self._title_labels.append(label)
        elif isinstance(self.story_event, ChoiceEvent):
            rects = self.r.choice_rects(len(self.story_event.options), bool(self.story_event.prompt))
            self._buttons = [(rect, f"opt:{i}") for i, rect in enumerate(rects)]

    def _rects(self) -> list[QRectF]:
        return [rect for rect, _action in self._buttons]

    # ----------------------------------------------------------------- paint
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        self._scale, self._offset = stage_fit(self.W, self.H, self.width(), self.height())
        p.translate(self._offset)
        p.scale(self._scale, self._scale)
        p.setClipRect(0, 0, self.W, self.H)
        if self.mode == "title":
            self._paint_title(p)
        else:
            self._paint_game(p)
        self._paint_toast(p)
        p.end()

    def _paint_title(self, p: QPainter) -> None:
        buttons = list(zip(self._rects(), self._title_labels))
        paint_title_screen(
            p, self.r, self.title_cfg, self.fonts, self._title_rect, self.project.title, buttons, self._hover
        )

    def _paint_game(self, p: QPainter) -> None:
        state = self.engine.state
        ev = self.story_event
        if self._fade < 1.0 and self._fade_prev_bg != state.bg:
            self.r.paint_background(p, self._fade_prev_bg)
            self.r.paint_background(p, state.bg, self._fade)
        else:
            self.r.paint_background(p, state.bg)

        speaker = ev.speaker_id if isinstance(ev, SayEvent) else ""
        now = time.monotonic()
        for cid, entry in state.stage.items():
            alpha = self._fade if cid in self._fade_chars and self._fade < 1.0 else 1.0
            if speaker and speaker in state.stage and cid != speaker:
                alpha *= 0.62
            self.r.paint_sprite(p, cid, entry, alpha, self._motion(cid, now))

        if isinstance(ev, SayEvent):
            p.setOpacity(self.textbox_opacity)
            self.r.paint_textbox(p, ev, self._shown)
            p.setOpacity(1.0)
        elif isinstance(ev, ChoiceEvent):
            self.r.paint_choice(p, ev, self._rects(), self._hover)
        elif isinstance(ev, EndEvent):
            p.fillRect(0, 0, self.W, self.H, QColor(0, 0, 0, 150))
            p.setPen(QColor(255, 255, 255))
            p.setFont(self.r.title_font)
            p.drawText(QRectF(0, 0, self.W, self.H), Qt.AlignCenter, "The End")
            p.setFont(self.r.small_font)
            p.setPen(QColor(255, 255, 255, 170))
            p.drawText(QRectF(0, self.H * 0.62, self.W, 40), Qt.AlignCenter, "Click to return to the title screen")

        self._paint_bar(p)
        flags = [name for name, on in (("AUTO", self.auto), ("SKIP", self.skip or self._skip_hold)) if on]
        if flags:
            p.setFont(self.r.small_font)
            p.setPen(QColor(255, 235, 140))
            p.drawText(QRectF(self.W - 220, 14, 200, 34), Qt.AlignRight | Qt.AlignVCenter, "  ".join(flags))

    def _paint_bar(self, p: QPainter) -> None:
        """The author's button bar: dark boxes with a diamond marker, as in the reference screen."""
        if not self._bar:
            return
        accent = QColor(self.style["accent"])
        base = QColor(20, 22, 30, int(255 * float(self.shortcuts["opacity"])))
        font = QFont(self.r.small_font)
        for i, (rect, _action, label) in enumerate(self._bar):
            hovered = i == self._bar_hover
            path = QPainterPath()
            path.addRoundedRect(rect, 6, 6)
            p.fillPath(path, accent if hovered else base)
            marker = rect.height() * 0.2
            cx, cy = rect.left() + rect.height() * 0.5, rect.center().y()
            diamond = QPolygonF([
                QPointF(cx, cy - marker), QPointF(cx + marker, cy),
                QPointF(cx, cy + marker), QPointF(cx - marker, cy),
            ])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255) if hovered else accent)
            p.drawPolygon(diamond)
            font.setPixelSize(max(8, int(rect.height() * 0.42)))
            p.setFont(font)
            p.setPen(QColor(255, 255, 255))
            p.drawText(
                rect.adjusted(rect.height() * 0.85, 0, -6, 0),
                Qt.AlignVCenter | Qt.AlignLeft,
                label,
            )

    def _paint_toast(self, p: QPainter) -> None:
        text, until = self._toast
        if not text or time.monotonic() > until:
            return
        p.setFont(self.r.small_font)
        width = QFontMetrics(self.r.small_font).horizontalAdvance(text) + 40
        rect = QRectF(20, 16, width, 40)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        p.fillPath(path, QColor(0, 0, 0, 190))
        p.setPen(QColor(255, 255, 255))
        p.drawText(rect, Qt.AlignCenter, text)

    # ------------------------------------------------------------------ input
    def _logical(self, pos: QPointF) -> QPointF:
        return QPointF((pos.x() - self._offset.x()) / self._scale, (pos.y() - self._offset.y()) / self._scale)

    def _button_at(self, pos: QPointF) -> int:
        point = self._logical(pos)
        for i, (rect, _action) in enumerate(self._buttons):
            if rect.contains(point):
                return i
        return -1

    def _bar_at(self, pos: QPointF) -> int:
        if self.mode != "game":
            return -1
        point = self._logical(pos)
        for i, (rect, _action, _label) in enumerate(self._bar):
            if rect.contains(point):
                return i
        return -1

    def mouseMoveEvent(self, e) -> None:
        hover = self._button_at(e.position())
        bar = self._bar_at(e.position())
        if hover != self._hover or bar != self._bar_hover:
            self._hover, self._bar_hover = hover, bar
            self.setCursor(Qt.PointingHandCursor if (hover >= 0 or bar >= 0) else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.RightButton:
            self._context_menu(e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton:
            return
        bar = self._bar_at(e.position())
        if bar >= 0:
            self._press_bar(self._bar[bar][1])
            return
        index = self._button_at(e.position())
        if index >= 0:
            self._press_button(self._buttons[index][1])
        elif self.mode == "game" and not isinstance(self.story_event, ChoiceEvent):
            self._advance()

    def _press_bar(self, action: str) -> None:
        """The buttons on the in-game bar, as set up by the author."""
        if action == "skip":
            self.skip = not self.skip
        elif action == "auto":
            self.auto = not self.auto
        elif action == "log":
            self._show_backlog()
        elif action == "save":
            self._slot_dialog(saving=True)
        elif action == "load":
            self._slot_dialog(saving=False)
        elif action == "settings":
            self._open_config()
        elif action == "title":
            self.to_title()
        self.update()

    def _press_button(self, action: str) -> None:
        if action == "start":
            self.new_game()
        elif action == "load":
            self._slot_dialog(saving=False)
        elif action == "extra":
            self._open_gallery()
        elif action == "settings":
            self._open_config()
        elif action == "help":
            self._show_help()
        elif action == "quit":
            self.close()
        elif action.startswith("opt:"):
            self._choose(int(action[4:]))

    def resizeEvent(self, e) -> None:
        if self._overlay is not None:
            self._overlay.setGeometry(self.rect())
        super().resizeEvent(e)

    def wheelEvent(self, e) -> None:
        if self.mode == "game" and e.angleDelta().y() > 0:
            self._show_backlog()

    def keyPressEvent(self, e) -> None:
        key = e.key()
        if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if self.mode == "game" and not isinstance(self.story_event, ChoiceEvent):
                self._advance()
            elif self.mode == "title":
                self.new_game()
        elif key == Qt.Key_Control:
            self._skip_hold = True
        elif key == Qt.Key_S and self.mode == "game":
            self.skip = not self.skip
        elif key == Qt.Key_A and self.mode == "game":
            self.auto = not self.auto
        elif key == Qt.Key_L and self.mode == "game":
            self._show_backlog()
        elif key == Qt.Key_F5 and self.mode == "game":
            self.save_slot("quick")
        elif key == Qt.Key_F9:
            self.load_slot("quick")
        elif key in (Qt.Key_F, Qt.Key_F11):
            self.setWindowState(self.windowState() ^ Qt.WindowFullScreen)
        elif key == Qt.Key_Escape:
            if self.isFullScreen():
                self.showNormal()
            else:
                self._context_menu(self.mapToGlobal(self.rect().center()))
        elif Qt.Key_1 <= key <= Qt.Key_9 and isinstance(self.story_event, ChoiceEvent):
            index = key - Qt.Key_1
            if index < len(self.story_event.options):
                self._choose(index)
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e) -> None:
        if e.key() == Qt.Key_Control:
            self._skip_hold = False
        super().keyReleaseEvent(e)

    def _context_menu(self, global_pos) -> None:
        menu = QMenu(self)
        menu.addAction("Resume")
        menu.addSeparator()
        in_game = self.mode == "game"
        save = menu.addAction("Save…")
        save.setEnabled(in_game)
        save.triggered.connect(lambda: self._slot_dialog(saving=True))
        menu.addAction("Load…").triggered.connect(lambda: self._slot_dialog(saving=False))
        backlog = menu.addAction("Backlog")
        backlog.setEnabled(in_game)
        backlog.triggered.connect(self._show_backlog)
        menu.addSeparator()
        auto = QAction("Auto mode", menu, checkable=True, checked=self.auto)
        auto.toggled.connect(lambda on: setattr(self, "auto", on))
        menu.addAction(auto)
        skip = QAction("Skip mode", menu, checkable=True, checked=self.skip)
        skip.toggled.connect(lambda on: setattr(self, "skip", on))
        menu.addAction(skip)
        speed_menu = menu.addMenu("Text speed")
        for label, value in TEXT_SPEEDS.items():
            action = QAction(label, speed_menu, checkable=True, checked=self.cps == value)
            action.triggered.connect(lambda _checked=False, v=value: self._set_pref("text_speed", min(v, 100)))
            speed_menu.addAction(action)
        menu.addAction("Config…").triggered.connect(self._open_config)
        menu.addAction("Fullscreen (F)").triggered.connect(
            lambda: self.setWindowState(self.windowState() ^ Qt.WindowFullScreen)
        )
        menu.addSeparator()
        title = menu.addAction("Return to title")
        title.setEnabled(in_game)
        title.triggered.connect(self.to_title)
        menu.addAction("Quit").triggered.connect(self.close)
        menu.exec(global_pos)

    def closeEvent(self, e) -> None:
        self.audio.stop()
        super().closeEvent(e)


def run(project_path: str | Path, save_dir: str | Path | None = None) -> int:
    """Play a story. ``save_dir`` is where saves and settings go (default: the user's data folder)."""
    from .model import ProjectError

    app = QApplication.instance() or QApplication(sys.argv)
    try:
        project = Project.load(project_path)
    except ProjectError as exc:
        QMessageBox.critical(None, "Cannot open story", str(exc))
        return 1
    player = VNPlayer(project, save_dir=save_dir)
    player.show()
    return app.exec()
