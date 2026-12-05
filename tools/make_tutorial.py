"""Write the tutorial as Markdown to docs/TUTORIAL.md (run from the project folder)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vnmaker.tutorial import to_markdown  # noqa: E402

target = Path(__file__).resolve().parents[1] / "docs" / "TUTORIAL.md"
target.parent.mkdir(exist_ok=True)
target.write_text(to_markdown(), encoding="utf-8")
print(f"wrote {target}")
