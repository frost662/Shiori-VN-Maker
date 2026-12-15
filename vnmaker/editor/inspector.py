"""The form for editing whichever step is selected.

Each step type gets plain-language fields (drop-downs of things that exist,
never free-text identifiers). Fields write through Document.update_block, so
typing is undoable and cannot create an invalid story.
"""
from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..engine import coerce
from ..effects import EFFECTS
from ..model import COMPARATORS, POSITIONS, SET_OPS, ProjectError
from .blocks import CMP_LABELS, SET_VERBS, STEP_HINTS, TYPE_LABELS, describe, position_label
from .document import AUDIO_EXTS, IMAGE_EXTS, Document
from .icons import badge
from .widgets import fit_combo

CUSTOM = "__custom__"


class BlockInspector(QScrollArea):
    def __init__(self, doc: Document):
        super().__init__()
        self.doc = doc
        self.scene_id = ""
        self.index = -1
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        # a row wider than the panel scrolls sideways instead of being cut off at the edge
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.rebuild()

    def set_block(self, scene_id: str, index: int) -> None:
        self.scene_id, self.index = scene_id, index
        self.rebuild()

    # ----------------------------------------------------------------- helpers
    def _block(self):
        scene = self.doc.project.scenes.get(self.scene_id)
        if scene and 0 <= self.index < len(scene.blocks):
            return scene.blocks[self.index]
        return None

    def _set(self, **fields) -> None:
        self.doc.update_block(self.scene_id, self.index, **fields)

    def _set_structural(self, **fields) -> None:
        self.doc.update_block(self.scene_id, self.index, structural=True, **fields)

    def _combo(self, items: list[tuple[str, object]], current, on_change) -> QComboBox:
        box = fit_combo(QComboBox())
        for label, data in items:
            box.addItem(label, data)
        i = box.findData(current)
        if i < 0:
            box.addItem(f"(missing: {current})" if current else "(nothing chosen)", current)
            i = box.count() - 1
        box.setCurrentIndex(i)
        box.currentIndexChanged.connect(lambda _i: on_change(box.currentData()))
        return box

    def _scene_items(self) -> list[tuple[str, object]]:
        return [(s.name, sid) for sid, s in self.doc.project.scenes.items()]

    def _char_items(self, narrator: bool = False) -> list[tuple[str, object]]:
        items: list[tuple[str, object]] = [("Narrator (no name)", "")] if narrator else []
        return items + [(c.name, cid) for cid, c in self.doc.project.characters.items()]

    def _var_combo(self, current: str, on_change) -> QWidget:
        names = list(self.doc.project.variables)
        if not names:
            note = QLabel("No variables yet. Add one in the Variables tab first.")
            note.setWordWrap(True)
            return note
        return self._combo([(n, n) for n in names], current, on_change)

    def _asset_row(self, kind: str, current: str, on_change, allow_none: bool = False) -> QWidget:
        items: list[tuple[str, object]] = [("(none)", "")] if allow_none else []
        items += [(Path(rel).name, rel) for rel in self.doc.list_assets(kind)]
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._combo(items, current, on_change), 1)
        browse = QPushButton("Browse…")
        browse.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        def pick() -> None:
            exts = IMAGE_EXTS if kind == "image" else AUDIO_EXTS
            file, _ = QFileDialog.getOpenFileName(
                self, "Choose a file", "", f"Files ({' '.join('*' + e for e in sorted(exts))})"
            )
            if file:
                try:
                    on_change(self.doc.import_asset(Path(file)))
                except (ProjectError, OSError) as exc:
                    from PySide6.QtWidgets import QMessageBox

                    QMessageBox.warning(self, "Can't use that file", str(exc))
                else:
                    self.rebuild()

        browse.clicked.connect(pick)
        layout.addWidget(browse)
        return row

    def _note(self, text: str) -> QLabel:
        """A hint line that wraps instead of stretching the panel."""
        label = QLabel(text)
        label.setWordWrap(True)
        return label

    def _text_field(self, value: str, on_edit) -> QLineEdit:
        edit = QLineEdit(str(value))
        edit.textEdited.connect(on_edit)
        return edit

    # ------------------------------------------------------------------ build
    def rebuild(self) -> None:
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(10, 10, 10, 10)
        block = self._block()
        if block is None:
            note = QLabel("Select a step to edit it here,\nor add one with the buttons under the stage.")
            note.setObjectName("faint")
            note.setAlignment(Qt.AlignCenter)
            layout.addStretch(1)
            layout.addWidget(note)
            layout.addStretch(1)
            self.setWidget(body)
            return
        head = QHBoxLayout()
        head.setSpacing(10)
        glyph = QLabel()
        glyph.setPixmap(badge(block.type, 32))
        head.addWidget(glyph)
        title = QLabel(TYPE_LABELS[block.type])
        title.setObjectName("h2")
        head.addWidget(title, 1)
        layout.addLayout(head)
        scene = self.doc.project.scenes.get(self.scene_id)
        where = QLabel(f"Step {self.index + 1} of {len(scene.blocks)} in {scene.name or self.scene_id}")
        where.setObjectName("faint")
        layout.addWidget(where)
        hint = QLabel(STEP_HINTS.get(block.type, ""))
        hint.setWordWrap(True)
        hint.setObjectName("faint")
        layout.addWidget(hint)
        layout.addSpacing(6)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setVerticalSpacing(4)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        layout.addLayout(form)
        getattr(self, f"_build_{block.type}")(block, form, layout)
        layout.addStretch(1)
        self.setWidget(body)

    def _build_say(self, block, form, layout) -> None:
        form.addRow("Who speaks", self._combo(self._char_items(narrator=True), block.get("speaker", ""),
                                              lambda v: self._set(speaker=v)))
        form.addRow("Speaker effect", self._combo(
            [("None", "none")] + [(label, key) for key, label in EFFECTS.items()],
            block.get("talk_effect", "none"), lambda v: self._set(talk_effect=v)))
        text = QPlainTextEdit(str(block.get("text", "")))
        text.setMinimumHeight(110)
        text.setPlaceholderText("What do they say? Use {name} to show a variable's value.")
        text.textChanged.connect(lambda: self._set(text=text.toPlainText()))
        layout.addWidget(self._note("Text"))
        layout.addWidget(text, 1)

    def _build_bg(self, block, form, layout) -> None:
        form.addRow("Picture", self._asset_row("image", block.get("image", ""), lambda v: self._set_structural(image=v)))
        fade = QCheckBox("Fade in smoothly")
        fade.setChecked(bool(block.get("fade", True)))
        fade.toggled.connect(lambda on: self._set(fade=on))
        form.addRow("", fade)
        pix = QPixmap(str(self.doc.project.asset_path(block.get("image", "")))) if block.get("image") else QPixmap()
        if not pix.isNull():
            preview = QLabel()
            preview.setPixmap(pix.scaled(220, 124, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            layout.addWidget(preview)

    def _build_show(self, block, form, layout) -> None:
        cid = block.get("char", "")
        char = self.doc.project.characters.get(cid)

        def change_char(value: str) -> None:
            sprites = list(self.doc.project.characters[value].sprites) if value in self.doc.project.characters else []
            self._set_structural(char=value, sprite=sprites[0] if sprites else "default", preset="", layers={})

        def change_expression(value: str) -> None:
            if value.startswith("preset:"):  # a saved look of a .psd picture
                name = value[len("preset:"):]
                preset = char.presets.get(name, {}) if char else {}
                framing = {"pos": 0.5, "lift": 0, "scale": 100, "flip": False}  # the look's own framing, if saved
                framing.update({k: preset[k] for k in ("pos", "lift", "scale", "flip") if k in preset})
                self._set_structural(preset=name, sprite=preset.get("sprite", ""), layers={}, **framing)
            else:
                self._set_structural(preset="", sprite=value, layers={})

        form.addRow("Character", self._combo(self._char_items(), cid, change_char))
        items = [(tag, tag) for tag in (char.sprites if char else {})]
        items += [(f"{name}  (preset)", f"preset:{name}") for name in (char.presets if char else {})]
        current = f"preset:{block.get('preset')}" if block.get("preset") else block.get("sprite", "")
        form.addRow("Expression", self._combo(items, current, change_expression))
        preset = char.presets.get(block.get("preset")) if char and block.get("preset") else None
        base = dict(preset.get("layers", {})) if preset else {}
        sprite_tag = preset.get("sprite", "") if preset else block.get("sprite", "")
        sprite_rel = char.sprites.get(sprite_tag, "") if char else ""
        sheet = self.doc.sprite_sheet(sprite_rel)
        if sheet is not None:  # a .psd expression: its layers as a tree to tick
            form.addRow(self._layer_panel(sheet, block, base))

        pos = block.get("pos", "center")
        named = [(position_label(n).capitalize(), n) for n in POSITIONS]
        items = named + ([(f"Custom ({position_label(pos)})", pos)] if not isinstance(pos, str) else [])
        form.addRow("Where", self._combo(items, pos, lambda v: self._set_structural(pos=v)))
        across = POSITIONS.get(pos, 0.5) if isinstance(pos, str) else pos
        form.addRow("Across (%)", self._number_box(across * 100, 0, 100,
                                                  lambda v: self._set(pos=v / 100)))
        form.addRow("Height (%)", self._number_box(block.get("lift", 0), -300, 100,
                                                  lambda v: self._set(lift=v)))
        form.addRow("Size (%)", self._number_box(block.get("scale", 100), 20, 350,
                                                lambda v: self._set(scale=v)))
        mirror = QCheckBox("Mirror sideways")
        mirror.setChecked(bool(block.get("flip", False)))
        mirror.toggled.connect(lambda v: self._set(flip=v))
        form.addRow("", mirror)
        form.addRow("Effect when it appears", self._combo(
            [("None", "none")] + [(label, key) for key, label in EFFECTS.items()],
            block.get("effect", "none"), lambda v: self._set(effect=v)))
        layout.addWidget(self._note("Tip: you can also drag the character on the stage. Height lifts it up off "
                                    "the bottom of the screen, and a negative height moves it down, so a big "
                                    "size can show only the upper half of the body. Size 100% is the picture as drawn."))

    def _layer_panel(self, sheet, block, base: dict | None = None) -> QWidget:
        """A .psd sprite's layers as a tree: groups fold, tick boxes switch, search finds.

        ``base`` is the look of the preset in use (its layer switches); ticks on the step win over it.
        """
        from ..layers import walk

        base = base or {}
        overrides = block.get("layers") or {}

        def own_state(node) -> bool:
            return bool(overrides.get(node.key, base.get(node.key, node.visible)))
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        search = QLineEdit()
        search.setPlaceholderText("Find a layer…")
        tree = QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setSelectionMode(QTreeWidget.SelectionMode.NoSelection)
        tree.setMinimumHeight(260)
        items: dict[str, QTreeWidgetItem] = {}

        def add(parent, nodes) -> None:
            for node in nodes:
                item = QTreeWidgetItem()
                label = node.name
                if node.kind == "group":
                    label += f"   ({sum(1 for _ in walk(node.children))} layers)"
                item.setText(0, label)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(0, Qt.Checked if own_state(node) else Qt.Unchecked)
                if parent is None:
                    tree.addTopLevelItem(item)
                else:
                    parent.addChild(item)
                items[node.key] = item
                add(item, node.children)

        add(None, sheet.nodes)
        tree.expandToDepth(0)

        def store() -> None:
            """Save every layer's switch on the step."""
            self._set(layers={key: item.checkState(0) == Qt.Checked for key, item in items.items()})

        def set_children(item, state) -> None:
            for i in range(item.childCount()):
                child = item.child(i)
                child.setCheckState(0, state)
                set_children(child, state)

        def changed(item, _column) -> None:
            # ticking a group switches all of its layers too
            tree.blockSignals(True)
            set_children(item, item.checkState(0))
            tree.blockSignals(False)
            store()

        def set_all(state) -> None:
            tree.blockSignals(True)
            for item in items.values():
                item.setCheckState(0, state)
            tree.blockSignals(False)
            store()

        def reset() -> None:
            tree.blockSignals(True)
            for node in walk(sheet.nodes):
                items[node.key].setCheckState(0, Qt.Checked if base.get(node.key, node.visible) else Qt.Unchecked)
            tree.blockSignals(False)
            self._set(layers={})

        def filter_tree(text: str) -> None:
            text = text.strip().lower()

            def visit(item) -> bool:
                own = not text or text in item.text(0).lower()
                below = False
                for i in range(item.childCount()):
                    below = visit(item.child(i)) or below
                item.setHidden(not (own or below))
                if text and below:
                    item.setExpanded(True)
                return own or below

            for i in range(tree.topLevelItemCount()):
                visit(tree.topLevelItem(i))

        buttons = QHBoxLayout()
        for label, action in (
            ("All on", lambda: set_all(Qt.Checked)),
            ("All off", lambda: set_all(Qt.Unchecked)),
            ("Reset", reset),
        ):
            button = QPushButton(label)
            button.clicked.connect(action)
            buttons.addWidget(button)
        search.textChanged.connect(filter_tree)
        tree.itemChanged.connect(changed)
        column.addWidget(search)
        column.addLayout(buttons)
        column.addWidget(tree)
        column.addWidget(self._note("Layers at the top of the list are drawn on top. Ticking a group switches "
                                    "all of its layers."))
        return panel

    def _build_effect(self, block, form, layout) -> None:
        form.addRow("Character", self._combo(self._char_items(), block.get("char", ""),
                                             lambda v: self._set(char=v)))
        form.addRow("Effect", self._combo(list(EFFECTS.items()), block.get("kind", "shake"),
                                          lambda v: self._set(kind=v)))
        form.addRow("Length", self._number_box(block.get("ms", 500), 100, 3000,
                                              lambda v: self._set(ms=v), suffix=" ms", step=50))
        layout.addWidget(self._note("The character must be on the stage when this step runs."))

    def _number_box(self, value, low: int, high: int, on_change, suffix: str = "%", step: int = 1) -> QSpinBox:
        box = QSpinBox()
        box.setRange(low, high)
        box.setSuffix(suffix)
        box.setSingleStep(step)
        box.setValue(int(round(float(value))))
        box.valueChanged.connect(on_change)
        return box

    def _build_hide(self, block, form, layout) -> None:
        form.addRow("Character", self._combo(self._char_items(), block.get("char", ""), lambda v: self._set(char=v)))

    def _build_set(self, block, form, layout) -> None:
        form.addRow("Variable", self._var_combo(block.get("var", ""), lambda v: self._set(var=v)))
        form.addRow("Do this", self._combo([(label, op) for op, label in SET_VERBS.items()], block.get("op", "="),
                                           lambda v: self._set(op=v)))
        form.addRow("Value", self._text_field(block.get("value", 0), lambda t: self._set(value=coerce(t))))

    def _build_if(self, block, form, layout) -> None:
        form.addRow("If variable", self._var_combo(block.get("var", ""), lambda v: self._set(var=v)))
        form.addRow("", self._combo([(CMP_LABELS[c], c) for c in COMPARATORS], block.get("cmp", "=="),
                                    lambda v: self._set(cmp=v)))
        form.addRow("Value", self._text_field(block.get("value", 0), lambda t: self._set(value=coerce(t))))
        form.addRow("Then go to", self._combo(self._scene_items(), block.get("goto", ""), lambda v: self._set(goto=v)))
        layout.addWidget(self._note("If it isn't true, the story simply continues with the next step."))

    def _build_jump(self, block, form, layout) -> None:
        form.addRow("Go to scene", self._combo(self._scene_items(), block.get("goto", ""), lambda v: self._set(goto=v)))

    def _build_music(self, block, form, layout) -> None:
        form.addRow("Track", self._asset_row("audio", block.get("file", ""), lambda v: self._set_structural(file=v),
                                             allow_none=True))
        layout.addWidget(self._note("Choose “(none)” to stop the music."))

    def _build_sfx(self, block, form, layout) -> None:
        form.addRow("Sound", self._asset_row("audio", block.get("file", ""), lambda v: self._set_structural(file=v),
                                             allow_none=True))

    def _build_voice(self, block, form, layout) -> None:
        form.addRow("Voice clip", self._asset_row("audio", block.get("file", ""),
                                                  lambda v: self._set_structural(file=v), allow_none=True))
        layout.addWidget(self._note("Plays once when the step is reached. A new voice clip cuts off the one "
                                    "before it. Voice is not heard while the player is skipping."))

    def _build_end(self, block, form, layout) -> None:
        layout.addWidget(self._note("The story ends here and the player returns to the title screen."))

    # ----------------------------------------------------------------- choices
    def _options(self) -> list[dict]:
        return copy.deepcopy(self._block().get("options", []))

    def _edit_option(self, k: int, **fields) -> None:
        options = self._options()
        options[k].update(fields)
        self._set(options=options)

    def _edit_cond(self, k: int, **fields) -> None:
        options = self._options()
        options[k].setdefault("cond", {"var": "", "cmp": ">=", "value": 1}).update(fields)
        self._set(options=options)

    def _toggle_cond(self, k: int, on: bool) -> None:
        options = self._options()
        if on:
            names = list(self.doc.project.variables)
            options[k]["cond"] = {"var": names[0] if names else "", "cmp": ">=", "value": 1}
        else:
            options[k].pop("cond", None)
        self._set_structural(options=options)

    def _edit_effect(self, k: int, **fields) -> None:
        options = self._options()
        options[k].setdefault("effect", {"var": "", "op": "=", "value": 0}).update(fields)
        self._set(options=options)

    def _toggle_effect(self, k: int, on: bool) -> None:
        options = self._options()
        if on:
            names = list(self.doc.project.variables)
            options[k]["effect"] = {"var": names[0] if names else "", "op": "+", "value": 1}
        else:
            options[k].pop("effect", None)
        self._set_structural(options=options)

    @staticmethod
    def _target_value(opt: dict) -> str:
        """Encode where an option leads as one dropdown value."""
        step = opt.get("step")
        if step == "next":
            return "next"
        if isinstance(step, int) and not isinstance(step, bool):
            return f"step:{step}"
        return f"scene:{opt.get('goto', '')}"

    def _target_items(self) -> list[tuple[str, object]]:
        """Where an option can lead: the next step, any step of this scene, or a scene's start."""
        items: list[tuple[str, object]] = [("Next step in this scene", "next")]
        scene = self.doc.project.scenes.get(self.scene_id)
        if scene is not None:
            for k, block in enumerate(scene.blocks):
                items.append((f"Step {k + 1}: {describe(self.doc.project, block)}", f"step:{k}"))
        for sid, s in self.doc.project.scenes.items():
            label = "Start of this scene" if sid == self.scene_id else f"Start of “{s.name}”"
            items.append((label, f"scene:{sid}"))
        return items

    def _set_target(self, k: int, value: str) -> None:
        options = self._options()
        opt = options[k]
        opt.pop("step", None)
        if value == "next":
            opt["goto"], opt["step"] = self.scene_id, "next"
        elif value.startswith("step:"):
            opt["goto"], opt["step"] = self.scene_id, int(value[5:])
        else:
            opt["goto"] = value[len("scene:"):]
        self._set_structural(options=options)

    def _add_option(self) -> None:
        options = self._options()
        options.append({"text": f"Option {len(options) + 1}", "goto": self.scene_id, "step": "next"})
        self._set_structural(options=options)

    def _remove_option(self, k: int) -> None:
        options = self._options()
        del options[k]
        self._set_structural(options=options)

    def _build_choice(self, block, form, layout) -> None:
        form.addRow("Question", self._text_field(block.get("prompt", ""), lambda t: self._set(prompt=t)))
        options = block.get("options", [])
        for k, opt in enumerate(options):
            frame = QFrame()
            frame.setFrameShape(QFrame.StyledPanel)
            inner = QFormLayout(frame)
            inner.addRow(f"Option {k + 1}", self._text_field(opt.get("text", ""), lambda t, k=k: self._edit_option(k, text=t)))
            inner.addRow("Leads to", self._combo(self._target_items(), self._target_value(opt),
                                                 lambda v, k=k: self._set_target(k, v)))
            cond = opt.get("cond")
            check = QCheckBox("Only show this option if…")
            check.setChecked(bool(cond))
            check.toggled.connect(lambda on, k=k: self._toggle_cond(k, on))
            inner.addRow("", check)
            if cond:
                inner.addRow("Variable", self._var_combo(cond.get("var", ""), lambda v, k=k: self._edit_cond(k, var=v)))
                inner.addRow("", self._combo([(CMP_LABELS[c], c) for c in COMPARATORS], cond.get("cmp", ">="),
                                             lambda v, k=k: self._edit_cond(k, cmp=v)))
                inner.addRow("Value", self._text_field(cond.get("value", 1), lambda t, k=k: self._edit_cond(k, value=coerce(t))))
            effect = opt.get("effect")
            change = QCheckBox("Change a variable when this option is picked")
            change.setChecked(bool(effect))
            change.toggled.connect(lambda on, k=k: self._toggle_effect(k, on))
            inner.addRow("", change)
            if effect:
                inner.addRow("Variable", self._var_combo(effect.get("var", ""), lambda v, k=k: self._edit_effect(k, var=v)))
                inner.addRow("Change", self._combo([(SET_VERBS[o], o) for o in SET_OPS], effect.get("op", "="),
                                                   lambda v, k=k: self._edit_effect(k, op=v)))
                inner.addRow("Amount", self._text_field(effect.get("value", 0), lambda t, k=k: self._edit_effect(k, value=coerce(t))))
            remove = QPushButton("Remove this option")
            remove.setEnabled(len(options) > 1)
            remove.clicked.connect(lambda _c=False, k=k: self._remove_option(k))
            inner.addRow("", remove)
            layout.addWidget(frame)
        add = QPushButton("Add option")
        add.clicked.connect(self._add_option)
        layout.addWidget(add)
