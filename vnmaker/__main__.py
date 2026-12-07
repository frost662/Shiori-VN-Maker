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
    pack_cmd = sub.add_parser("pack", help="pack a story folder into a game folder of archives (.pak)")
    pack_cmd.add_argument("folder", help="a story folder with story.vnproj and assets/")
    pack_cmd.add_argument("game_folder", help="the folder to write the .pak archives into")
    unpack_cmd = sub.add_parser("unpack", help="unpack game archives into a story folder")
    unpack_cmd.add_argument("source", help="a game folder of .pak archives, or one .pak file")
    unpack_cmd.add_argument("folder", help="the folder to write, which opens in the editor")
    args = parser.parse_args(argv)

    if args.command in ("pack", "unpack"):
        from .pak import PakError, pack_folder, unpack

        try:
            if args.command == "pack":
                written = pack_folder(args.folder, args.game_folder)
                print("Packed: " + ", ".join(path.name for path in written))
            else:
                print(f"Unpacked into {unpack(args.source, args.folder)}")
        except PakError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        return 0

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
