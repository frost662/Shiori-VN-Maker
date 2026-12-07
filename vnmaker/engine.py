"""The story engine: walks a Project and reports what the player must show.

The engine knows nothing about windows or drawing. ``advance()`` runs blocks
until the story needs the reader (a line of dialogue, a choice, or the end)
and returns that event. Everything else (background, who is on stage, music,
variables) lives in plain attributes the view can read at any time.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Union

from .effects import DEFAULT_MS as DEFAULT_EFFECT_MS
from .model import POSITIONS, Project

MAX_STEPS_PER_ADVANCE = 10_000  # guards against jump loops with no dialogue
BACKLOG_LIMIT = 300
SAVE_FORMAT = 1


class StoryError(Exception):
    """The story itself is broken (unknown scene, endless loop, ...)."""


# -- events -----------------------------------------------------------------
@dataclass
class SayEvent:
    speaker_id: str
    speaker: str
    color: str
    text: str
    kind: str = "say"


@dataclass
class ChoiceOption:
    text: str
    goto: str
    # None: start the target scene. An int: continue at that block of the
    # target scene without restarting it (lets one scene hold many choices).
    step: int | None = None
    # Optional variable change applied when this option is picked:
    # {"var": name, "op": "=" | "+" | "-", "value": ...}
    effect: dict | None = None


@dataclass
class ChoiceEvent:
    options: list[ChoiceOption]
    prompt: str = ""
    kind: str = "choice"


@dataclass
class EndEvent:
    kind: str = "end"


Event = Union[SayEvent, ChoiceEvent, EndEvent]


def event_to_dict(ev: Event) -> dict[str, Any]:
    if isinstance(ev, SayEvent):
        return {
            "kind": "say",
            "speaker_id": ev.speaker_id,
            "speaker": ev.speaker,
            "color": ev.color,
            "text": ev.text,
        }
    if isinstance(ev, ChoiceEvent):
        return {
            "kind": "choice",
            "prompt": ev.prompt,
            "options": [
                {"text": o.text, "goto": o.goto, "step": o.step, "effect": o.effect}
                for o in ev.options
            ],
        }
    return {"kind": "end"}


def event_from_dict(raw: dict[str, Any]) -> Event:
    kind = raw.get("kind")
    if kind == "say":
        return SayEvent(raw["speaker_id"], raw["speaker"], raw["color"], raw["text"])
    if kind == "choice":
        return ChoiceEvent(
            [
                ChoiceOption(o["text"], o["goto"], o.get("step"), o.get("effect"))
                for o in raw["options"]
            ],
            raw.get("prompt", ""),
        )
    return EndEvent()


# -- value helpers ------------------------------------------------------------
def coerce(value: Any) -> Any:
    """Turn editor input ("3", "true", "2.5") into a number/bool when it is one."""
    if isinstance(value, (bool, int, float)):
        return value
    text = str(value).strip()
    low = text.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return str(value)


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    return None


def compare(left: Any, op: str, right: Any) -> bool:
    left, right = coerce(left), coerce(right)
    ln, rn = _number(left), _number(right)
    if ln is not None and rn is not None:
        left, right = ln, rn
    else:
        left, right = str(left), str(right)
    if op == "==":
        return left == right
    if op == "!=":
        return left != right
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    if op == ">":
        return left > right
    if op == ">=":
        return left >= right
    raise StoryError(f"Unknown comparison {op!r}")


_VAR_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}")


@dataclass
class StageEntry:
    sprite: str
    pos: str | float
    lift: float = 0.0  # how far up from the bottom, fraction of screen height
    scale: float = 1.0  # picture size, 1.0 = as drawn
    flip: bool = False  # mirror sideways
    layers: dict | None = None  # for layered sprites: layer name -> on or off; None = the defaults


@dataclass
class State:
    scene: str = ""
    index: int = 0
    variables: dict[str, Any] = field(default_factory=dict)
    bg: str = ""
    bg_fade: bool = True
    stage: dict[str, StageEntry] = field(default_factory=dict)
    music: str = ""
    backlog: list[tuple[str, str]] = field(default_factory=list)


class StoryEngine:
    def __init__(self, project: Project):
        self.project = project
        self.state = State()
        self.current: Event | None = None
        self._sfx: list[str] = []
        self._voice: list[str] = []
        self._effects: list[tuple[str, str, int]] = []
        self.reset()

    # -- convenience accessors ------------------------------------------------
    @property
    def variables(self) -> dict[str, Any]:
        return self.state.variables

    @property
    def stage(self) -> dict[str, StageEntry]:
        return self.state.stage

    def drain_sfx(self) -> list[str]:
        out, self._sfx = self._sfx, []
        return out

    def drain_voice(self) -> list[str]:
        """Voice clips reached since the last call, in order. The player plays them."""
        out, self._voice = self._voice, []
        return out

    def drain_effects(self) -> list[tuple[str, str, int]]:
        """Sprite effects (character, effect, milliseconds) since the last call."""
        out, self._effects = self._effects, []
        return out

    # -- control ----------------------------------------------------------------
    def reset(self) -> None:
        self.state = State(
            scene=self.project.start,
            variables={k: coerce(v) for k, v in self.project.variables.items()},
        )
        self.current = None
        self._sfx = []
        self._voice = []
        self._effects = []

    def start(self) -> Event:
        self.reset()
        return self._run()

    def advance(self) -> Event:
        """Continue after a line of dialogue."""
        if isinstance(self.current, ChoiceEvent):
            raise StoryError("A choice is waiting; call choose() instead")
        if isinstance(self.current, EndEvent):
            return self.current
        return self._run()

    def choose(self, option_index: int) -> Event:
        if not isinstance(self.current, ChoiceEvent):
            raise StoryError("There is no choice to answer right now")
        try:
            option = self.current.options[option_index]
        except IndexError:
            raise StoryError(f"No such option: {option_index}") from None
        if option.effect:
            self._apply_effect(option.effect)
        if option.step is None:
            self._goto(option.goto)
        else:
            if option.goto not in self.project.scenes:
                raise StoryError(f"Unknown scene {option.goto!r}")
            if option.goto != self.state.scene:
                self.state.stage = {}  # characters belong to the scene they were shown in
            self.state.scene = option.goto
            self.state.index = option.step
        return self._run()

    def _apply_effect(self, effect: dict) -> None:
        name = effect.get("var", "")
        if name:
            self._apply(name, effect.get("op", "="), coerce(effect.get("value", 0)))

    # -- running ---------------------------------------------------------------
    def _goto(self, scene_id: str) -> None:
        """Start a scene from its first step. Characters on stage are cleared, so a
        character only appears in the scenes that show them. Background and music carry on."""
        if scene_id not in self.project.scenes:
            raise StoryError(f"Unknown scene {scene_id!r}")
        self.state.scene = scene_id
        self.state.index = 0
        self.state.stage = {}

    def _text(self, text: str) -> str:
        def sub(match: re.Match[str]) -> str:
            name = match.group(1).strip()
            if name in self.state.variables:
                return str(self.state.variables[name])
            return match.group(0)

        return _VAR_RE.sub(sub, text)

    def _run(self) -> Event:
        st = self.state
        steps = 0
        while True:
            scene = self.project.scenes.get(st.scene)
            if scene is None:
                raise StoryError(f"Unknown scene {st.scene!r}")
            if st.index >= len(scene.blocks):
                return self._finish(EndEvent())
            block = scene.blocks[st.index]
            st.index += 1
            steps += 1
            if steps > MAX_STEPS_PER_ADVANCE:
                raise StoryError(
                    f"Scene {st.scene!r} loops forever without showing any dialogue"
                )
            event = self._execute(block)
            if event is not None:
                return self._finish(event)

    def _finish(self, event: Event) -> Event:
        self.current = event
        return event

    def _sprite_for(self, block: Block) -> tuple[str, dict | None]:
        """The expression a show step uses, and the layer switches of its preset (if it has one)."""
        char = self.project.characters.get(block.get("char", ""))
        preset = char.presets.get(block.get("preset")) if char and block.get("preset") else None
        if preset is not None:
            return str(preset.get("sprite", "")), dict(preset.get("layers", {}))
        return block.get("sprite", "default"), None

    @staticmethod
    def _layers_for(block: Block, preset_layers: dict | None) -> dict | None:
        """Preset switches, with any layer ticked on the step itself winning over them."""
        layers = dict(preset_layers or {})
        if isinstance(block.get("layers"), dict):
            layers.update(block.get("layers"))
        return layers or None

    def _execute(self, block) -> Event | None:
        st = self.state
        t = block.type
        if t == "say":
            speaker_id = block.get("speaker", "")
            char = self.project.characters.get(speaker_id)
            name = char.name if char else ""
            color = char.color if char else "#ffffff"
            text = self._text(str(block.get("text", "")))
            if speaker_id and block.get("talk_effect", "none") != "none":
                self._effects.append((speaker_id, block.get("talk_effect"), DEFAULT_EFFECT_MS))
            st.backlog.append((name, text))
            del st.backlog[:-BACKLOG_LIMIT]
            return SayEvent(speaker_id, name, color, text)
        if t == "choice":
            options = []
            for opt in block.get("options", []):
                cond = opt.get("cond")
                if cond and not compare(
                    st.variables.get(cond.get("var", ""), 0),
                    cond.get("cmp", "=="),
                    cond.get("value", 0),
                ):
                    continue
                goto = str(opt.get("goto") or st.scene)
                raw_step = opt.get("step")
                if raw_step == "next":
                    # The block right after this choice. Only meaningful in the same scene.
                    step = st.index if goto == st.scene else None
                elif isinstance(raw_step, int) and not isinstance(raw_step, bool):
                    step = raw_step
                else:
                    step = None
                effect = opt.get("effect") or None
                if effect is not None:
                    effect = dict(effect)
                options.append(
                    ChoiceOption(self._text(opt.get("text", "")), goto, step, effect)
                )
            if not options:
                raise StoryError(
                    f"Every option of a choice in scene {st.scene!r} is hidden by its condition"
                )
            return ChoiceEvent(options, self._text(block.get("prompt", "")))
        if t == "bg":
            st.bg = block.get("image", "")
            st.bg_fade = bool(block.get("fade", True))
        elif t == "show":
            pos = block.get("pos", "center")
            if pos not in POSITIONS and not isinstance(pos, (int, float)):
                raise StoryError(f"Unknown position {pos!r}")
            sprite, preset_layers = self._sprite_for(block)
            entry = StageEntry(
                sprite,
                pos,
                float(block.get("lift", 0)) / 100,
                max(0.01, float(block.get("scale", 100)) / 100),
                bool(block.get("flip", False)),
                self._layers_for(block, preset_layers),
            )
            st.stage[block.get("char", "")] = entry
            if block.get("effect", "none") != "none":
                self._effects.append((block.get("char", ""), block.get("effect"), DEFAULT_EFFECT_MS))
        elif t == "hide":
            st.stage.pop(block.get("char", ""), None)
        elif t == "set":
            self._set(block)
        elif t == "if":
            if compare(st.variables.get(block.get("var", ""), 0), block.get("cmp", "=="), block.get("value", 0)):
                self._goto(block.get("goto", ""))
        elif t == "jump":
            self._goto(block.get("goto", ""))
        elif t == "music":
            st.music = block.get("file", "")
        elif t == "sfx":
            if block.get("file"):
                self._sfx.append(block.get("file"))
        elif t == "effect":
            self._effects.append((block.get("char", ""), block.get("kind", "shake"), int(block.get("ms", DEFAULT_EFFECT_MS))))
        elif t == "voice":
            if block.get("file"):
                self._voice.append(block.get("file"))
        elif t == "end":
            return EndEvent()
        return None

    def _set(self, block) -> None:
        self._apply(block.get("var", ""), block.get("op", "="), coerce(block.get("value", 0)))

    def _apply(self, name: str, op: str, value: Any) -> None:
        variables = self.state.variables
        if op == "=":
            variables[name] = value
            return
        current = coerce(variables.get(name, 0))
        cn, vn = _number(current), _number(value)
        if op == "+":
            variables[name] = cn + vn if cn is not None and vn is not None else f"{current}{value}"
        elif op == "-":
            if cn is None or vn is None:
                raise StoryError(f"Cannot subtract from non-number variable {name!r}")
            variables[name] = cn - vn
        else:
            raise StoryError(f"Unknown operation {op!r}")

    def preview(self, scene_id: str, upto: int) -> State:
        """Stage state after blocks 0..upto of one scene, run on their own.

        The editor uses this to draw what the player would see at a block.
        Jumps, choices and the end are skipped, and broken blocks are ignored,
        so half-finished scenes still preview. The engine's real state is untouched.
        """
        scene = self.project.scenes.get(scene_id)
        saved = (self.state, self.current, self._sfx, self._voice, self._effects)
        self.state = State(
            scene=scene_id,
            variables={k: coerce(v) for k, v in self.project.variables.items()},
        )
        self._sfx = []
        self._voice = []
        self._effects = []
        try:
            if scene is not None:
                for block in scene.blocks[: upto + 1]:
                    if block.type in ("jump", "if", "end", "choice"):
                        continue
                    try:
                        self._execute(block)
                    except StoryError:
                        pass
            return self.state
        finally:
            self.state, self.current, self._sfx, self._voice, self._effects = saved

    # -- saving ------------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """Everything needed to resume exactly at the line now on screen."""
        if self.current is None:
            raise StoryError("Nothing to save before the story has started")
        st = self.state
        return {
            "format": SAVE_FORMAT,
            "scene": st.scene,
            "index": st.index,
            "variables": dict(st.variables),
            "bg": st.bg,
            "bg_fade": st.bg_fade,
            "stage": {
                k: {"sprite": v.sprite, "pos": v.pos, "lift": v.lift, "scale": v.scale, "flip": v.flip,
                    "layers": v.layers}
                for k, v in st.stage.items()
            },
            "music": st.music,
            "backlog": [list(item) for item in st.backlog],
            "event": event_to_dict(self.current),
        }

    def restore(self, snap: dict[str, Any]) -> Event:
        if snap.get("format") != SAVE_FORMAT:
            raise StoryError("This save file is from an incompatible version")
        if snap["scene"] not in self.project.scenes:
            raise StoryError(f"Save refers to a scene that no longer exists: {snap['scene']!r}")
        self.state = State(
            scene=snap["scene"],
            index=snap["index"],
            variables=dict(snap["variables"]),
            bg=snap["bg"],
            bg_fade=snap.get("bg_fade", True),
            stage={
                k: StageEntry(
                    v["sprite"], v["pos"], float(v.get("lift", 0.0)), float(v.get("scale", 1.0)),
                    bool(v.get("flip", False)), v.get("layers"),
                )
                for k, v in snap["stage"].items()
            },
            music=snap["music"],
            backlog=[tuple(item) for item in snap["backlog"]],
        )
        self._sfx = []
        self._voice = []
        self._effects = []
        self.current = event_from_dict(snap["event"])
        return self.current
