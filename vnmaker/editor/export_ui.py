"""File > Export game: asks where to save the zip, then builds it in the background, with a progress note."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressDialog

from ..export import ExportError, export_game, safe_name


class _ExportWorker(QObject):
    """Runs the export on a thread of its own, so the editor stays responsive while the program is built."""

    progress = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, project, zip_path: str):
        super().__init__()
        self.project = project
        self.zip_path = zip_path

    @Slot()
    def run(self) -> None:
        try:
            export_game(self.project, self.zip_path, log=self.progress.emit)
        except ExportError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # shown to the author rather than crashing the editor
            self.failed.emit(f"The game could not be exported: {exc}")
        else:
            self.done.emit(self.zip_path)


class _ExportScreen(QObject):
    """Shows the progress and the result. It is created on the editor's own thread, so the editor's
    windows are only ever changed from that thread: the worker's signals arrive here queued."""

    def __init__(self, parent, zip_path: str):
        super().__init__(parent)
        self.parent_window = parent
        self.zip_path = zip_path
        self.dialog = QProgressDialog("Exporting the game…", None, 0, 0, parent)
        self.dialog.setWindowTitle("Export game")
        self.dialog.setWindowModality(Qt.WindowModal)
        self.dialog.setMinimumDuration(0)
        self.dialog.setCancelButton(None)  # a build cannot be stopped half way, so there is no cancel
        self.dialog.show()

    @Slot(str)
    def show_progress(self, text: str) -> None:
        self.dialog.setLabelText(text)

    @Slot(str)
    def show_done(self, zip_path: str) -> None:
        self.dialog.close()
        QMessageBox.information(self.parent_window, "Export game",
                                f"The game is exported to:\n{zip_path}\n\n"
                                "Unzip it, then double-click the game's .exe to play.")

    @Slot(str)
    def show_failed(self, message: str) -> None:
        self.dialog.close()
        QMessageBox.warning(self.parent_window, "Export failed", message)


def export_story(parent, project) -> None:
    """Ask for a zip name, then export the story as it is now (saved or not)."""
    path, _ = QFileDialog.getSaveFileName(parent, "Export game", f"{safe_name(project.title)}.zip",
                                          "Game zip (*.zip)")
    if not path:
        return
    if not path.lower().endswith(".zip"):
        path += ".zip"

    screen = _ExportScreen(parent, path)
    thread = QThread(parent)
    worker = _ExportWorker(project, path)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.progress.connect(screen.show_progress)
    worker.done.connect(screen.show_done)
    worker.failed.connect(screen.show_failed)
    worker.done.connect(thread.quit)
    worker.failed.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    parent._export_thread = thread  # kept alive until the export is over
    parent._export_worker = worker
    parent._export_screen = screen
    thread.start()
