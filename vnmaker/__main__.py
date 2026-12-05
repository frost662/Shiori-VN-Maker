"""Command line: ``python -m vnmaker play story.vnproj`` / ``check story.vnproj``."""
from __future__ import annotations

import argparse
import sys

from .model import Project, ProjectError, validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vnmaker", description="Visual novel maker")
    sub = parser.add_subparsers(dest="command", required=True)
    edit = sub.add_parser("edit", help="open the story editor")
    edit.add_argument("project", nargs="?", help="path to a .vnproj file (optional)")
    play = sub.add_parser("play", help="open a story in the player")
    play.add_argument("project", help="path to a .vnproj file")
    check = sub.add_parser("check", help="look for mistakes in a story")
    check.add_argument("project", help="path to a .vnproj file")
    args = parser.parse_args(argv)

    if args.command == "edit":
        from .editor.window import run_editor

        return run_editor(args.project)

    if args.command == "play":
        from .player import run

        return run(args.project)

    try:
        project = Project.load(args.project)
    except ProjectError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    problems = validate(project)
    for problem in problems:
        print(problem)
    errors = sum(1 for p in problems if p.level == "error")
    warnings = len(problems) - errors
    print(f"{errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
