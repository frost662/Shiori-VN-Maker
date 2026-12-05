"""The editor's main window."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QAction, QColor, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..model import PROJECT_EXT, Problem, Project, ProjectError, validate
from .blocks import BLOCK_ICON, CATEGORY_COLORS, TYPE_LABELS, BlockList, build_add_menu
from .icons import icon, icon_toggle
from .theme import T, apply_theme
from .widgets import FlowLayout, chip, ghost_button
from .document import Document
from .inspector import BlockInspector
from .panels import AssetsPanel, CharactersPanel, ScenesPanel, VariablesPanel
from .stage import StageCanvas


apply_dark_theme = apply_theme  # old name


class ProblemsDialog(QDialog):
    """Lists what is wrong with the story; double-click jumps to the spot."""

    def __init__(self, parent: QWidget, problems: list[Problem], scene_names: dict[str, str]):
        super().__init__(parent)
        self.setWindowTitle("Story check")
        self.resize(620, 380)
        self.chosen: Problem | None = None
        layout = QVBoxLayout(self)
        errors = sum(1 for p in problems if p.level == "error")
        layout.addWidget(QLabel(
            f"<b>{errors} problem(s) to fix, {len(problems) - errors} suggestion(s).</b> Double-click one to go there."
        ))
        self.list = QListWidget()
        self.problems = problems
        for problem in problems:
            where = scene_names.get(problem.scene, "the project")
            if problem.index >= 0:
                where += f", step {problem.index + 1}"
            item = QListWidgetItem(f"{where}: {problem.message}")
            item.setForeground(QColor(T.bad) if problem.level == "error" else QColor(T.warn))
            self.list.addItem(item)
        self.list.itemDoubleClicked.connect(self._pick)
        layout.addWidget(self.list, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _pick(self, _item) -> None:
        self.chosen = self.problems[self.list.currentRow()]
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, doc: Document):
        super().__init__()
        self.doc: Document = doc
        self._players: list[QWidget] = []
        self.resize(1480, 880)
        self.setStatusBar(QStatusBar())
        self.saved_label = QLabel()
        self.statusBar().addPermanentWidget(self.saved_label)
        self._build_toolbar()
        self._make_actions()
        self.load_document(doc)

    # ------------------------------------------------------------ construction
    def load_document(self, doc: Document) -> None:
        self.doc = doc
        self.scenes = ScenesPanel(doc)
        self.characters = CharactersPanel(doc)
        self.assets = AssetsPanel(doc)
        self.variables = VariablesPanel(doc)
        self.variables.usage_selected.connect(self._go_to_usage)

        # left: navigation rail + the panel it selects
        self.nav_stack = QStackedWidget()
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(78)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(6, 10, 6, 10)
        rail_layout.setSpacing(4)
        self.nav_buttons: list[QToolButton] = []
        for i, (name, glyph, panel) in enumerate((
            ("Scenes", "scenes", self.scenes),
            ("Characters", "person", self.characters),
            ("Files", "landscape", self.assets),
            ("Variables", "sliders", self.variables),
        )):
            btn = QToolButton()
            btn.setObjectName("navButton")
            btn.setText(name)
            btn.setIcon(icon_toggle(glyph, T.dim, T.text, 24))
            btn.setIconSize(QSize(24, 24))
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, n=i: self.show_panel(n))
            rail_layout.addWidget(btn)
            self.nav_buttons.append(btn)
            self.nav_stack.addWidget(panel)
        rail_layout.addStretch(1)
        self.nav_buttons[0].setChecked(True)
        side_panel = QFrame()
        side_panel.setObjectName("panel")
        sp = QVBoxLayout(side_panel)
        sp.setContentsMargins(8, 8, 8, 8)
        sp.addWidget(self.nav_stack)
        left = QWidget()
        left_layout = QHBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        left_layout.addWidget(rail)
        left_layout.addWidget(side_panel, 1)

        self.stage = StageCanvas(doc)
        self.blocks = BlockList(doc)
        self.inspector = BlockInspector(doc)

        # centre: scene header, stage, step list with quick-add chips
        self.scene_title = QLabel()
        self.scene_title.setObjectName("h1")
        self.scene_hint = QLabel()
        self.scene_hint.setObjectName("faint")
        header = QVBoxLayout()
        header.setSpacing(0)
        header.addWidget(self.scene_title)
        header.addWidget(self.scene_hint)

        stage_frame = QFrame()
        stage_frame.setObjectName("stageFrame")
        sf = QVBoxLayout(stage_frame)
        sf.setContentsMargins(6, 6, 6, 6)
        sf.addWidget(self.stage)

        self.add_menu_button = QToolButton()
        self.add_menu_button.setText("More")
        self.add_menu_button.setProperty("chip", True)
        self.add_menu_button.setPopupMode(QToolButton.InstantPopup)
        self.add_menu_button.setMenu(build_add_menu(self.add_menu_button, self.add_block))
        self.add_menu_button.setIcon(icon("plus", T.dim, 16))
        quick = QWidget()
        flow = FlowLayout(quick, spacing=8)
        self.quick_chips: dict[str, QPushButton] = {}
        for type_, text in (("say", "Dialogue"), ("choice", "Choice"), ("show", "Character"),
                            ("bg", "Background"), ("music", "Music")):
            c = chip(text, icon(BLOCK_ICON[type_], CATEGORY_COLORS[type_], 16), tooltip=f"Add a {text.lower()} step after the selected one")
            c.clicked.connect(lambda _=False, t=type_: self.add_block(t))
            flow.addWidget(c)
            self.quick_chips[type_] = c
        more = QPushButton("More  ▾")
        more.setProperty("chip", True)
        more.setCursor(Qt.PointingHandCursor)
        more.setMenu(build_add_menu(more, self.add_block))
        flow.addWidget(more)
        self.add_menu_button = more

        steps_head = QHBoxLayout()
        steps_title = QLabel("STEPS")
        steps_title.setObjectName("sectionTitle")
        steps_head.addWidget(steps_title)
        steps_head.addStretch(1)
        self.btn_up = ghost_button("", icon("up", T.dim, 16), "Move step up (Alt+Up)")
        self.btn_down = ghost_button("", icon("down", T.dim, 16), "Move step down (Alt+Down)")
        self.btn_dup = ghost_button("", icon("copy", T.dim, 16), "Duplicate step (Ctrl+D)")
        self.btn_del = ghost_button("", icon("trash", T.bad, 16), "Delete step (Delete)", danger=True)
        self.btn_up.clicked.connect(lambda: self.nudge_block(-1))
        self.btn_down.clicked.connect(lambda: self.nudge_block(1))
        self.btn_dup.clicked.connect(lambda: self.duplicate_block(self.blocks.current_index()))
        self.btn_del.clicked.connect(lambda: self.delete_block(self.blocks.current_index()))
        for b in (self.btn_up, self.btn_down, self.btn_dup, self.btn_del):
            steps_head.addWidget(b)

        steps = QFrame()
        steps.setObjectName("panel")
        steps.setMinimumHeight(300)
        sl = QVBoxLayout(steps)
        sl.setContentsMargins(12, 10, 12, 10)
        sl.setSpacing(8)
        sl.addLayout(steps_head)
        sl.addWidget(quick)
        sl.addWidget(self.blocks, 1)

        centre = QWidget()
        cl = QVBoxLayout(centre)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        cl.addLayout(header)
        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(stage_frame)
        splitter.addWidget(steps)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([430, 330])
        splitter.setChildrenCollapsible(False)
        cl.addWidget(splitter, 1)

        right = QFrame()
        right.setObjectName("panel")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 10, 8, 8)
        rl.addWidget(self.inspector)

        root = QSplitter(Qt.Horizontal)
        root.addWidget(left)
        root.addWidget(centre)
        root.addWidget(right)
        root.setStretchFactor(0, 0)
        root.setStretchFactor(1, 1)
        root.setStretchFactor(2, 0)
        root.setSizes([340, 800, 350])
        holder = QWidget()
        holder.setObjectName("root")
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(12, 12, 12, 8)
        hl.addWidget(root)
        self.setCentralWidget(holder)

        self.scenes.scene_selected.connect(self._on_scene_selected)
        self.blocks.index_changed.connect(lambda _i: self._sync_selection())
        self.blocks.moved.connect(self.move_block)
        self.blocks.delete_requested.connect(self.delete_block)
        self.blocks.duplicate_requested.connect(self.duplicate_block)
        self.stage.block_inserted.connect(self.blocks.select)
        self.stage.block_clicked.connect(self.blocks.select)
        doc.structure_changed.connect(self._on_structure)
        doc.content_changed.connect(self._on_content)
        doc.dirty_changed.connect(lambda _d: self._update_title())

        self._on_scene_selected(self.scenes.current_scene())
        self._update_title()

    def show_panel(self, n: int) -> None:
        self.nav_stack.setCurrentIndex(n)
        self.nav_buttons[n].setChecked(True)

    def nudge_block(self, delta: int) -> None:
        i = self.blocks.current_index()
        sid = self.current_scene()
        if sid and i >= 0 and 0 <= i + delta < self.blocks.count():
            self.move_block(i, i + delta)

    def _build_toolbar(self) -> None:
        bar = QToolBar("Main")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setContextMenuPolicy(Qt.PreventContextMenu)
        bar.setIconSize(QSize(20, 20))
        self.addToolBar(Qt.TopToolBarArea, bar)
        brand = QLabel("◆ Shiori VN Maker")
        brand.setObjectName("brand")
        bar.addWidget(brand)
        bar.addSeparator()
        for text, glyph, slot, tip in (
            ("New", "new", self.new_project, "Start a new story (Ctrl+N)"),
            ("Open", "open", self.open_project, "Open a story (Ctrl+O)"),
            ("Save", "save", self.save, "Save (Ctrl+S)"),
        ):
            a = QAction(icon(glyph, T.dim, 20), text, self)
            a.setToolTip(tip)
            a.triggered.connect(lambda _=False, f=slot: f())
            bar.addAction(a)
        bar.addSeparator()
        self.undo_button_action = QAction(icon("undo", T.dim, 20), "Undo", self)
        self.undo_button_action.setToolTip("Undo (Ctrl+Z)")
        self.undo_button_action.triggered.connect(lambda: self.doc.undo())
        self.redo_button_action = QAction(icon("redo", T.dim, 20), "Redo", self)
        self.redo_button_action.setToolTip("Redo (Ctrl+Shift+Z)")
        self.redo_button_action.triggered.connect(lambda: self.doc.redo())
        bar.addAction(self.undo_button_action)
        bar.addAction(self.redo_button_action)
        self.title_label = QLabel()
        self.title_label.setObjectName("storyTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.title_label.setToolTip("Click Story > Story title… to rename")
        bar.addWidget(self.title_label)
        self.health = QToolButton()
        self.health.setProperty("health", "ok")
        self.health.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.health.setCursor(Qt.PointingHandCursor)
        self.health.clicked.connect(lambda: self.check_story())
        bar.addWidget(self.health)
        bar.addSeparator()
        self.play_button = QToolButton()
        self.play_button.setProperty("primary", True)
        self.play_button.setText("Play")
        self.play_button.setIcon(icon("play", T.on_accent, 18))
        self.play_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.play_button.setPopupMode(QToolButton.MenuButtonPopup)
        self.play_button.setToolTip("Play the story from the start (F5)")
        self.play_button.clicked.connect(lambda: self.play(from_scene=False))
        menu = QMenu(self.play_button)
        menu.addAction(icon("play", T.dim, 18), "Play from the start   F5").triggered.connect(lambda: self.play(from_scene=False))
        menu.addAction(icon("play_scene", T.dim, 18), "Play from this scene   F6").triggered.connect(lambda: self.play(from_scene=True))
        self.play_button.setMenu(menu)
        bar.addWidget(self.play_button)

    def _refresh_health(self) -> None:
        problems = self.doc.problems()
        errors = sum(1 for p in problems if p.level == "error")
        if errors:
            state, text, glyph, color = "bad", f"{errors} problem{'s' if errors != 1 else ''}", "alert", T.bad
        elif problems:
            n = len(problems)
            state, text, glyph, color = "warn", f"{n} suggestion{'s' if n != 1 else ''}", "alert", T.warn
        else:
            state, text, glyph, color = "ok", "Ready to play", "check", T.ok
        self.health.setText(text)
        self.health.setIcon(icon(glyph, color, 18))
        self.health.setToolTip("Click to see the list")
        if self.health.property("health") != state:
            self.health.setProperty("health", state)
            self.health.style().unpolish(self.health)
            self.health.style().polish(self.health)

    def _make_actions(self) -> None:
        def action(menu, text, slot, shortcut=None):
            act = QAction(text, self)
            if shortcut:
                act.setShortcut(QKeySequence(shortcut))
            act.triggered.connect(lambda _checked=False: slot())
            menu.addAction(act)
            return act

        file_menu = self.menuBar().addMenu("&File")
        action(file_menu, "&New story…", self.new_project, QKeySequence.New)
        action(file_menu, "&Open story…", self.open_project, QKeySequence.Open)
        action(file_menu, "&Save", self.save, QKeySequence.Save)
        action(file_menu, "&Export game…", self.export_game)
        file_menu.addSeparator()
        action(file_menu, "E&xit", self.close, QKeySequence.Quit)

        edit_menu = self.menuBar().addMenu("&Edit")
        self.undo_action = action(edit_menu, "&Undo", lambda: self.doc.undo(), QKeySequence.Undo)
        self.redo_action = action(edit_menu, "&Redo", lambda: self.doc.redo(), "Ctrl+Shift+Z")
        edit_menu.addSeparator()
        action(edit_menu, "Duplicate step", lambda: self.duplicate_block(self.blocks.current_index()), "Ctrl+D")
        action(edit_menu, "Move step up", lambda: self.nudge_block(-1), "Alt+Up")
        action(edit_menu, "Move step down", lambda: self.nudge_block(1), "Alt+Down")
        action(edit_menu, "Delete step", lambda: self.delete_block(self.blocks.current_index()), "Ctrl+Backspace")

        story = self.menuBar().addMenu("&Story")
        story.addMenu("Add step").addActions(build_add_menu(self, self.add_block).actions())
        action(story, "Add dialogue", lambda: self.add_block("say"), "Ctrl+Return")
        story.addSeparator()
        action(story, "Story title…", self.rename_story)
        action(story, "Check story for problems", self.check_story, "F7")
        story.addSeparator()
        action(story, "Play from the start", lambda: self.play(from_scene=False), "F5")
        action(story, "Play from this scene", lambda: self.play(from_scene=True), "F6")
        story.addSeparator()
        action(story, "Story map…", self.show_story_map, "Ctrl+M")
        action(story, "Game buttons and config screen…", self.edit_game_ui)
        action(story, "Title screen…", self.edit_title_screen)
        action(story, "Game icon…", self.edit_game_icon)
        action(story, "Remove game icon", self.remove_game_icon)

        help_menu = self.menuBar().addMenu("&Help")
        action(help_menu, "Tutorial…", self.show_tutorial, "F1")

    # ---------------------------------------------------------------- selection
    def current_scene(self) -> str:
        return self.scenes.current_scene()

    def _on_scene_selected(self, sid: str) -> None:
        self.blocks.set_scene(sid)
        self._sync_selection()

    def _sync_selection(self) -> None:
        sid, idx = self.current_scene(), self.blocks.current_index()
        self.stage.set_position(sid, idx)
        self.inspector.set_block(sid, idx)
        scene = self.doc.project.scenes.get(sid)
        if scene:
            total = len(scene.blocks)
            where = f"step {idx + 1} of {total}" if idx >= 0 else f"{total} steps"
            self.scene_title.setText(scene.name)
            start = " · starting scene" if sid == self.doc.project.start else ""
            self.scene_hint.setText(f"{len(scene.blocks)} step{'s' if len(scene.blocks) != 1 else ''}{start}")
            self.statusBar().showMessage(f"{scene.name}: {where}")
        has = idx >= 0
        for b in (self.btn_dup, self.btn_del):
            b.setEnabled(has)
        self.btn_up.setEnabled(has and idx > 0)
        self.btn_down.setEnabled(has and idx < self.blocks.count() - 1)

    def _on_structure(self) -> None:
        self.blocks.refresh()
        self._sync_selection()
        self._update_title()

    def _on_content(self, _scene: str, _index: int) -> None:
        self.blocks.refresh()
        self.stage.update()

    def _update_title(self) -> None:
        self.setWindowTitle(f"{self.doc.project.title}[*] — Shiori VN Maker")
        self.setWindowModified(self.doc.dirty)
        self.undo_action.setEnabled(self.doc.can_undo)
        self.redo_action.setEnabled(self.doc.can_redo)
        self.undo_button_action.setEnabled(self.doc.can_undo)
        self.redo_button_action.setEnabled(self.doc.can_redo)
        self.title_label.setText(self.doc.project.title)
        self.saved_label.setText("● Unsaved changes" if self.doc.dirty else "✓ All changes saved")
        self.saved_label.setStyleSheet(f"color: {T.warn if self.doc.dirty else T.faint}; padding-right: 8px;")
        self._refresh_health()

    # ------------------------------------------------------------- step actions
    def add_block(self, type_: str) -> None:
        sid = self.current_scene()
        if not sid:
            return
        idx = self.blocks.current_index()
        new = self.doc.add_block(sid, type_, None if idx < 0 else idx + 1)
        self.blocks.select(new)

    def delete_block(self, index: int) -> None:
        sid = self.current_scene()
        if sid and index >= 0:
            self.doc.delete_blocks(sid, [index])
            self.blocks.select(index)

    def duplicate_block(self, index: int) -> None:
        sid = self.current_scene()
        if sid and index >= 0:
            self.blocks.select(self.doc.duplicate_block(sid, index))

    def move_block(self, src: int, dst: int) -> None:
        sid = self.current_scene()
        if sid:
            self.doc.move_block(sid, src, dst)
            self.blocks.select(dst)

    # -------------------------------------------------------------- file actions
    def maybe_save(self) -> bool:
        """Offer to save pending changes. Returns False if the person cancelled."""
        if not self.doc.dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            f"Save the changes to “{self.doc.project.title}”?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def save(self) -> bool:
        try:
            path = self.doc.save()
        except (ProjectError, OSError) as exc:
            QMessageBox.warning(self, "Could not save", str(exc))
            return False
        self.statusBar().showMessage(f"Saved {path}", 4000)
        return True

    def new_project(self) -> None:
        if not self.maybe_save():
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose an empty folder for your new story")
        if not folder:
            return
        if (Path(folder) / f"story{PROJECT_EXT}").exists():
            QMessageBox.warning(self, "Folder in use", "That folder already has a story in it. Pick another one.")
            return
        title, ok = QInputDialog.getText(self, "New story", "What is your story called?", text="My Story")
        if ok and title.strip():
            self.load_document(Document.create_new(Path(folder), title.strip()))
            self.save()

    def open_project(self) -> None:
        if not self.maybe_save():
            return
        file, _ = QFileDialog.getOpenFileName(self, "Open a story", "", f"Stories (*{PROJECT_EXT})")
        if file:
            self.open_path(Path(file))

    def open_path(self, path: Path) -> bool:
        try:
            doc = Document.open(path)
        except ProjectError as exc:
            QMessageBox.warning(self, "Can't open that story", str(exc))
            return False
        self.load_document(doc)
        remember_story(Path(path))
        return True

    def rename_story(self) -> None:
        title, ok = QInputDialog.getText(self, "Story title", "Title:", text=self.doc.project.title)
        if ok and title.strip():
            self.doc.set_title(title.strip())

    def edit_game_icon(self) -> None:
        """Story > Game icon: the picture the exe and the player window show as their icon."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose the game icon", "", "Pictures (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        try:
            rel = self.doc.import_asset(Path(path))
        except ProjectError as exc:
            QMessageBox.warning(self, "Game icon", str(exc))
            return
        self.doc.set_icon(rel)
        self.statusBar().showMessage(
            "Game icon set. It shows on the player window now and on the exe when you export.", 6000)

    def remove_game_icon(self) -> None:
        if not self.doc.project.icon:
            self.statusBar().showMessage("This game has no icon.", 4000)
            return
        self.doc.set_icon("")
        self.statusBar().showMessage("Game icon removed.", 4000)

    def closeEvent(self, event) -> None:
        if self.maybe_save():
            for player in list(self._players):
                player.close()
            event.accept()
        else:
            event.ignore()

    # ---------------------------------------------------------- check and play
    def problems(self) -> list[Problem]:
        return self.doc.problems()

    def check_story(self) -> None:
        problems = self.problems()
        if not problems:
            QMessageBox.information(self, "Story check", "No problems found. Your story is ready to play.")
            return
        names = {sid: s.name for sid, s in self.doc.project.scenes.items()}
        dialog = ProblemsDialog(self, problems, names)
        if dialog.exec() == QDialog.Accepted and dialog.chosen:
            self.go_to(dialog.chosen)

    def show_story_map(self) -> None:
        """The map of scenes and how they connect. Opens once; a second click brings it forward."""
        from .graph import open_story_map

        current = getattr(self, "_story_map", None)
        if current is not None and current.isVisible():
            current.raise_()
            current.activateWindow()
            return
        self._story_map = open_story_map(self, self.doc, self._open_scene_from_map)

    def _open_scene_from_map(self, sid: str) -> None:
        if sid in self.doc.project.scenes:
            self.scenes.select(sid)

    def export_game(self) -> None:
        """File > Export game: the story as a zip that plays on its own, without the editor."""
        from .export_ui import export_story

        export_story(self, self.doc.project)

    def edit_title_screen(self) -> None:
        """The title screen: background, music, button layout and names, gallery and help."""
        from .title_ui import edit_title_screen

        if edit_title_screen(self, self.doc):
            self.statusBar().showMessage("Title screen updated", 4000)

    def edit_game_ui(self) -> None:
        """Set the in-game button bar, the config screen options and its look."""
        from .game_ui import edit_game_ui

        if edit_game_ui(self, self.doc):
            self.statusBar().showMessage("Game buttons and config screen updated", 4000)

    def go_to(self, problem: Problem) -> None:
        if problem.scene in self.doc.project.scenes:
            self.scenes.select(problem.scene)
            if problem.index >= 0:
                self.blocks.select(problem.index)

    def play(self, from_scene: bool) -> QWidget | None:
        """Open the real player on a copy of the story as it is right now (unsaved edits included)."""
        from ..player import VNPlayer

        errors = [p for p in self.problems() if p.level == "error"]
        if errors and QMessageBox.question(
            self, "Problems found",
            f"The story has {len(errors)} problem(s) and might stop partway. Play anyway?",
        ) != QMessageBox.Yes:
            return None
        project = Project.from_dict(self.doc.project.to_dict(), root=self.doc.project.root)
        if from_scene and self.current_scene():
            project.start = self.current_scene()
        saves = tempfile.TemporaryDirectory(prefix="vnmaker-preview-")
        player = VNPlayer(project, save_dir=Path(saves.name))
        player._preview_saves = saves  # keeps the temp folder alive as long as the window
        player.setAttribute(Qt.WA_DeleteOnClose)
        player.setWindowTitle(f"Preview: {project.title}")
        player.show()
        player.new_game()
        self._players.append(player)
        player.destroyed.connect(lambda _o=None, p=player: self._players.remove(p) if p in self._players else None)
        return player

    def show_tutorial(self) -> None:
        """The tutorial window, which explains every part of the editor and the player."""
        from .tutorial_dialog import TutorialDialog

        TutorialDialog(self).exec()

    def _go_to_usage(self, scene: str, index: int) -> None:
        """Jump to a step that uses a variable (from the Variables panel)."""
        if scene in self.doc.project.scenes:
            self.scenes.select(scene)
            if index >= 0:
                self.blocks.select(index)

    def show_help(self) -> None:
        QMessageBox.information(
            self,
            "How it works",
            "<b>1.</b> Drop pictures and sounds on the <i>Files</i> tab.<br>"
            "<b>2.</b> Add characters, then drop their pictures on them as sprites.<br>"
            "<b>3.</b> Build each scene as a list of steps: drag a picture onto the stage for a "
            "background, drag a character onto the stage to show them, add dialogue and choices.<br>"
            "<b>4.</b> Press <b>F5</b> to play it, <b>F7</b> to check for problems.<br><br>"
            "Everything is undoable with Ctrl+Z.",
        )


SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "rainy_station" / f"story{PROJECT_EXT}"
MAX_RECENT = 6


def recent_stories(settings: QSettings | None = None) -> list[str]:
    settings = settings or QSettings("VNMaker", "Editor")
    items = settings.value("recent", []) or []
    if isinstance(items, str):
        items = [items]
    return [p for p in items if Path(p).is_file()][:MAX_RECENT]


def remember_story(path: Path, settings: QSettings | None = None) -> None:
    settings = settings or QSettings("VNMaker", "Editor")
    items = [str(path)] + [p for p in recent_stories(settings) if p != str(path)]
    settings.setValue("recent", items[:MAX_RECENT])


class WelcomeDialog(QDialog):
    """First screen: start new, open, try the example, or pick a recent story."""

    def __init__(self, recent: list[str]):
        super().__init__()
        self.setWindowTitle("Shiori VN Maker")
        self.setMinimumWidth(520)
        self.choice = ""  # "new", "open", "example" or "recent"
        self.path = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(10)
        title = QLabel("◆ Shiori VN Maker")
        title.setObjectName("h1")
        lay.addWidget(title)
        sub = QLabel("Make a visual novel by dragging pictures and writing dialogue. No coding.")
        sub.setObjectName("dim")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(8)
        row = QHBoxLayout()
        for key, text, glyph, primary in (("new", "New story", "new", True), ("open", "Open…", "open", False),
                                          ("example", "Try the example", "play", False)):
            b = QPushButton(text)
            b.setIcon(icon(glyph, T.on_accent if primary else T.dim, 18))
            if primary:
                b.setProperty("accent", True)
            b.setMinimumHeight(40)
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            row.addWidget(b)
        lay.addLayout(row)
        self.recent_list = QListWidget()
        if recent:
            lay.addSpacing(10)
            lbl = QLabel("RECENT")
            lbl.setObjectName("sectionTitle")
            lay.addWidget(lbl)
            for p in recent:
                item = QListWidgetItem(f"{Path(p).parent.name}   ·   {p}")
                item.setData(Qt.UserRole, p)
                self.recent_list.addItem(item)
            self.recent_list.setMaximumHeight(34 * min(len(recent), 5) + 8)
            self.recent_list.itemActivated.connect(lambda it: self._pick("recent", it.data(Qt.UserRole)))
            self.recent_list.itemClicked.connect(lambda it: self._pick("recent", it.data(Qt.UserRole)))
            lay.addWidget(self.recent_list)

    def _pick(self, key: str, path: str = "") -> None:
        self.choice, self.path = key, path
        self.accept()


def _new_story_dialogs(parent=None) -> Document | None:
    folder = QFileDialog.getExistingDirectory(parent, "Choose an empty folder for your new story")
    if not folder:
        return None
    if (Path(folder) / f"story{PROJECT_EXT}").exists():
        QMessageBox.warning(parent, "Folder in use", "That folder already has a story in it. Pick another one.")
        return None
    title, ok = QInputDialog.getText(parent, "New story", "What is your story called?", text="My Story")
    if not ok or not title.strip():
        return None
    doc = Document.create_new(Path(folder), title.strip())
    doc.save()
    return doc


def run_editor(path: str | Path | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app)
    doc: Document | None = None
    try:
        if path:
            doc = Document.open(Path(path))
        else:
            while doc is None:
                welcome = WelcomeDialog(recent_stories())
                if welcome.exec() != QDialog.Accepted:
                    return 0
                if welcome.choice == "new":
                    doc = _new_story_dialogs()
                elif welcome.choice == "open":
                    file, _ = QFileDialog.getOpenFileName(None, "Open a story", "", f"Stories (*{PROJECT_EXT})")
                    if file:
                        doc = Document.open(Path(file))
                elif welcome.choice == "example":
                    doc = Document.open(SAMPLE)
                elif welcome.choice == "recent":
                    doc = Document.open(Path(welcome.path))
    except ProjectError as exc:
        QMessageBox.critical(None, "Can't open that story", str(exc))
        return 1
    if doc.path:
        remember_story(doc.path)
    window = MainWindow(doc)
    window.show()
    return app.exec()


__all__ = ["MainWindow", "run_editor", "TYPE_LABELS"]
