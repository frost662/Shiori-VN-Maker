"""The first screen: your stories, New story, Open, and the example. Stories are kept in the Story folder."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..model import PROJECT_EXT, Project, ProjectError
from .document import Document
from .icons import icon
from .theme import T

# The folder that holds the program (vnmaker/, samples/ and, once you make stories, Story/).
APP_ROOT = Path(__file__).resolve().parents[2]
STORY_ROOT = APP_ROOT / "Story"
SAMPLE = APP_ROOT / "samples" / "rainy_station" / f"story{PROJECT_EXT}"
MAX_RECENT = 6
FORBIDDEN = '\\/:*?"<>|'


def _settings() -> QSettings:
    return QSettings("VNMaker", "Editor")


def recent_stories(settings: QSettings | None = None) -> list[str]:
    settings = settings or _settings()
    items = settings.value("recent", []) or []
    if isinstance(items, str):
        items = [items]
    return [p for p in items if Path(p).is_file()][:MAX_RECENT]


def remember_story(path: Path, settings: QSettings | None = None) -> None:
    settings = settings or _settings()
    items = [str(path)] + [p for p in recent_stories(settings) if p != str(path)]
    settings.setValue("recent", items[:MAX_RECENT])


def story_error(name: str, version: str) -> str:
    """Why a story can't be created with this name and version, or "" when it can."""
    name = name.strip()
    if not name:
        return "Give your story a name."
    if len(name) > 60:
        return "That name is too long. Use 60 characters or fewer."
    bad = sorted({c for c in name if c in FORBIDDEN or ord(c) < 32})
    if bad:
        return "A story name can't contain these characters: " + " ".join(bad)
    if name.strip(" .") == "" or name.endswith("."):
        return "A story name can't end with a dot or be only dots."
    version = version.strip()
    if not version:
        return "Give the story a version, such as 1.0."
    if len(version) > 20:
        return "The version should be short, such as 1.0 or 0.2 beta."
    folder = STORY_ROOT / name
    if (folder / f"story{PROJECT_EXT}").exists():
        return f"There is already a story called {name}. Pick another name."
    if folder.exists() and any(folder.iterdir()):
        return f"The folder Story\\{name} already has other files in it. Pick another name."
    return ""


def create_story(name: str, version: str) -> Document:
    """Make Story/<name>/ with the editor's story file and an assets folder, and open it."""
    name, version = name.strip(), version.strip()
    folder = STORY_ROOT / name
    folder.mkdir(parents=True, exist_ok=True)
    doc = Document.create_new(folder, name, version)
    doc.save()
    remember_story(doc.path)
    return doc


class NewStoryDialog(QDialog):
    """Asks for a story name and version. Create story makes the folder and the story file."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New story")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        head = QLabel("New story")
        head.setObjectName("h1")
        lay.addWidget(head)
        note = QLabel("Your story is made in the Story folder next to Shiori VN Maker.")
        note.setObjectName("dim")
        note.setWordWrap(True)
        lay.addWidget(note)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        self.name_edit = QLineEdit("My Story")
        self.name_edit.setPlaceholderText("For example: My Story")
        self.version_edit = QLineEdit("1.0")
        self.version_edit.setPlaceholderText("For example: 1.0")
        form.addRow("Story name", self.name_edit)
        form.addRow("Version", self.version_edit)
        lay.addLayout(form)
        self.location = QLabel()
        self.location.setObjectName("dim")
        self.location.setWordWrap(True)
        lay.addWidget(self.location)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet(f"color: {T.bad};")
        lay.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.create_button = QPushButton("Create story")
        self.create_button.setProperty("accent", True)
        self.create_button.setDefault(True)
        buttons.addButton(self.create_button, QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(self.reject)
        self.create_button.clicked.connect(self._accept)
        lay.addWidget(buttons)
        self.name_edit.textChanged.connect(self._refresh)
        self.version_edit.textChanged.connect(self._refresh)
        self._refresh()

    def values(self) -> tuple[str, str]:
        return self.name_edit.text().strip(), self.version_edit.text().strip()

    def _refresh(self) -> None:
        name, _version = self.values()
        problem = story_error(name, self.version_edit.text())
        self.location.setText(f"Saved in Story\\{name}" if name else "")
        self.location.setToolTip(str(STORY_ROOT / name) if name else "")
        self.error.setText(problem)
        self.create_button.setEnabled(not problem)

    def _accept(self) -> None:
        if not story_error(*self.values()):
            self.accept()


def ask_new_story(parent=None) -> Document | None:
    dialog = NewStoryDialog(parent)
    if dialog.exec() != QDialog.Accepted:
        return None
    return create_story(*dialog.values())


@dataclass
class StoryInfo:
    path: Path
    title: str
    version: str
    edited: float
    readable: bool = True


def list_stories() -> list[StoryInfo]:
    """Stories in the Story folder (newest first), then recent stories kept elsewhere."""
    found: list[StoryInfo] = []
    seen: set[Path] = set()
    if STORY_ROOT.is_dir():
        for file in STORY_ROOT.glob(f"*/story{PROJECT_EXT}"):
            found.append(_info(file))
            seen.add(file.resolve())
    found.sort(key=lambda s: s.edited, reverse=True)
    for raw in recent_stories():
        path = Path(raw)
        if path.resolve() not in seen:
            found.append(_info(path))
            seen.add(path.resolve())
    return found


def _info(path: Path) -> StoryInfo:
    edited = path.stat().st_mtime if path.exists() else 0.0
    try:
        project = Project.load(path)
    except (ProjectError, OSError, ValueError):
        return StoryInfo(path, path.parent.name, "", edited, readable=False)
    return StoryInfo(path, project.title, project.version, edited)


class ProjectsWindow(QDialog):
    """First screen: New story, Open, the example, and your stories with a double-click to open."""

    def __init__(self, stories: list[StoryInfo]):
        super().__init__()
        self.setWindowTitle("Shiori VN Maker")
        self.setMinimumSize(760, 540)
        self.choice = ""  # "new", "open", "example" or "recent"
        self.path = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 26, 32, 22)
        root.setSpacing(14)

        top = QHBoxLayout()
        title = QLabel("◆ Shiori VN Maker")
        title.setObjectName("h1")
        top.addWidget(title)
        top.addStretch(1)
        version = QLabel("Version 0.1.0")
        version.setObjectName("dim")
        top.addWidget(version)
        root.addLayout(top)
        sub = QLabel("Make a visual novel by dragging pictures and writing dialogue. No coding.")
        sub.setObjectName("dim")
        sub.setWordWrap(True)
        root.addWidget(sub)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        for key, text, glyph, primary in (
            ("new", "New story", "new", True),
            ("open", "Open a story…", "open", False),
            ("example", "Try the example", "play", False),
        ):
            button = QPushButton(text)
            button.setIcon(icon(glyph, T.on_accent if primary else T.dim, 18))
            if primary:
                button.setProperty("accent", True)
            button.setMinimumHeight(44)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self._pick(k))
            actions.addWidget(button, 1)
        root.addLayout(actions)
        root.addSpacing(6)

        heading = QHBoxLayout()
        section = QLabel("YOUR STORIES")
        section.setObjectName("sectionTitle")
        heading.addWidget(section)
        heading.addStretch(1)
        count = QLabel(f"{len(stories)} found" if stories else "")
        count.setObjectName("dim")
        heading.addWidget(count)
        root.addLayout(heading)

        self.list = QListWidget()
        self.list.setSpacing(4)
        self.list.setCursor(Qt.PointingHandCursor)
        self.list.itemActivated.connect(self._open_item)
        self.list.itemDoubleClicked.connect(self._open_item)
        for story in stories:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, str(story.path))
            item.setSizeHint(QSize(0, 64))
            self.list.addItem(item)
            self.list.setItemWidget(item, self._row(story))
        root.addWidget(self.list, 1)
        if not stories:
            self.list.hide()
            empty = QLabel("No stories yet. Click New story to make your first one, "
                           "or try the example to see how a story is built.")
            empty.setObjectName("dim")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignCenter)
            root.addWidget(empty, 1)

        footer = QHBoxLayout()
        where = QLabel("Your stories are kept in the Story folder, next to Shiori VN Maker.")
        where.setToolTip(str(STORY_ROOT))
        where.setObjectName("dim")
        where.setWordWrap(True)
        footer.addWidget(where, 1)
        folder = QPushButton("Open the Story folder")
        folder.clicked.connect(self._open_folder)
        footer.addWidget(folder)
        root.addLayout(footer)

    def _row(self, story: StoryInfo) -> QWidget:
        row = QWidget()
        lay = QVBoxLayout(row)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(2)
        name = QLabel(story.title + (f"   v{story.version}" if story.version else ""))
        name.setStyleSheet("font-weight: 600;")
        lay.addWidget(name)
        when = datetime.fromtimestamp(story.edited).strftime("%d %b %Y, %H:%M") if story.edited else ""
        folder = story.path.parent
        where = f"Story\\{folder.name}" if folder.parent == STORY_ROOT else f"…\\{folder.parent.name}\\{folder.name}"
        detail = where + (f"   ·   edited {when}" if when else "")
        row.setToolTip(str(folder))
        if not story.readable:
            detail = "This story can't be read. " + detail
        info = QLabel(detail)
        info.setObjectName("dim")
        info.setWordWrap(True)
        lay.addWidget(info)
        return row

    def _open_item(self, item: QListWidgetItem) -> None:
        self._pick("recent", item.data(Qt.UserRole))

    def _open_folder(self) -> None:
        STORY_ROOT.mkdir(parents=True, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(STORY_ROOT)  # Windows: opens the folder in Explorer

    def _pick(self, key: str, path: str = "") -> None:
        if key == "open":
            STORY_ROOT.mkdir(parents=True, exist_ok=True)
            file, _ = QFileDialog.getOpenFileName(self, "Open a story", str(STORY_ROOT),
                                                  f"Stories (*{PROJECT_EXT})")
            if not file:
                return
            key, path = "recent", file
        self.choice, self.path = key, path
        self.accept()
