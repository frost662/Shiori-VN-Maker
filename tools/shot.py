"""Offscreen screenshot of the editor (visual QA): python tools/shot.py out.png [scene] [block] [panel]"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from PySide6.QtWidgets import QApplication
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vnmaker.editor.document import Document
from vnmaker.editor.theme import apply_theme
from vnmaker.editor.window import MainWindow
app = QApplication([])
apply_theme(app)
doc = Document.open(Path(__file__).resolve().parents[1] / "samples/rainy_station/story.vnproj")
w = MainWindow(doc)
w.resize(1480, 880)
w.show()
if len(sys.argv) > 2: w.scenes.select(sys.argv[2])
if len(sys.argv) > 3: w.blocks.select(int(sys.argv[3]))
if len(sys.argv) > 4: w.show_panel(int(sys.argv[4]))
app.processEvents()
w.grab().save(sys.argv[1])
