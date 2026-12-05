"""The tutorial window: contents on the left, the chosen section on the right."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..tutorial import SECTIONS, to_html, to_markdown


class TutorialDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Shiori VN Maker tutorial")
        self.resize(1100, 720)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the tutorial…")
        self.search.textChanged.connect(self._filter)
        self.contents = QListWidget()
        self.contents.currentRowChanged.connect(self._show)
        self.body = QTextBrowser()
        self.body.setOpenExternalLinks(True)

        left_widget = QWidget()
        left = QVBoxLayout(left_widget)
        left.addWidget(self.search)
        left.addWidget(self.contents, 1)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left_widget)
        splitter.addWidget(self.body)
        splitter.setStretchFactor(1, 3)

        export = QPushButton("Save as Markdown…")
        export.clicked.connect(self._export)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        footer = QHBoxLayout()
        footer.addWidget(export)
        footer.addStretch(1)
        footer.addWidget(close)

        outer = QVBoxLayout(self)
        outer.addWidget(splitter, 1)
        outer.addLayout(footer)

        self._visible: list[int] = []
        for index, section in enumerate(SECTIONS):
            item = QListWidgetItem(section["title"])
            item.setData(Qt.UserRole, index)
            self.contents.addItem(item)
        self._filter("")
        self.contents.setCurrentRow(0)

    def _filter(self, text: str) -> None:
        query = text.strip().lower()
        self.contents.blockSignals(True)
        self._visible = []
        for row in range(self.contents.count()):
            index = self.contents.item(row).data(Qt.UserRole)
            section = SECTIONS[index]
            haystack = " ".join(
                [section["title"]] + [str(b[1]) for b in section["blocks"] if isinstance(b[1], str)]
                + [str(term) + " " + str(desc) for b in section["blocks"] if b[0] == "list" for term, desc in b[1]]
            ).lower()
            self.contents.item(row).setHidden(bool(query) and query not in haystack)
            if not (bool(query) and query not in haystack):
                self._visible.append(row)
        self.contents.blockSignals(False)
        current = self.contents.currentRow()
        if current not in self._visible and self._visible:
            self.contents.setCurrentRow(self._visible[0])
        elif current in self._visible:
            self._show(current)

    def _show(self, row: int) -> None:
        if row < 0:
            return
        section = SECTIONS[self.contents.item(row).data(Qt.UserRole)]
        self.body.setHtml(to_html(section))
        self.body.verticalScrollBar().setValue(0)

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save the tutorial", "VN-Maker-Tutorial.md", "Markdown (*.md)")
        if path:
            Path(path).write_text(to_markdown(), encoding="utf-8")
