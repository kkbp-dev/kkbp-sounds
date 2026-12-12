"""The command line: `kkbp-sounds extract <game folder> <output folder> [options]`, `kkbp-sounds list
<game folder>`, and `kkbp-sounds` alone to open the window."""

from __future__ import annotations

import argparse
import signal
import sys
import time

from . import __version__
from .formats import DEFAULT_FORMAT, DEFAULT_QUALITY, FORMATS, QUALITIES
from .games import CATEGORIES, NotAnInstall, detect
from .memory import human_size
from .plan import character_folder, make_plan
from .tools import ToolMissing, locate, missing_encoders


def _split(value: str | None) -> set[str] | None:
    return {v.strip() for v in value.split(",") if v.strip()} if value else None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kkbp-sounds", description=(
        "Extract the music, sound effects and voice lines of your own KK, KKS or SVS install and "
        "convert them to a common audio format. Run without a command to open the window."))
    p.add_argument("--version", action="version", version=f"kkbp-sounds {__version__}")
    sub = p.add_subparsers(dest="command")

    ls = sub.add_parser("list", help="show what a game folder holds")
    ls.add_argument("game", help="the game's folder, the one holding abdata")

    ex = sub.add_parser("extract", help="extract and convert")
    ex.add_argument("game", help="the game's folder, the one holding abdata")
    ex.add_argument("output", help="the output folder; files go under <output>/<KK|KKS|SVS>/")
    ex.add_argument("-f", "--format", default=DEFAULT_FORMAT, choices=sorted(FORMATS),
                    help=f"output format (default {DEFAULT_FORMAT})")
    ex.add_argument("-q", "--quality", default=DEFAULT_QUALITY, choices=QUALITIES,
                    help=f"quality of a lossy format (default {DEFAULT_QUALITY})")
    ex.add_argument("-c", "--categories", metavar="LIST",
                    help=f"comma-separated, from {', '.join(CATEGORIES)} (default all)")
    ex.add_argument("--characters", metavar="LIST", help="voice lines of these characters only, by id, such as "
                    "c00,c01 (`list` shows each id with its name)")
    ex.add_argument("--loop", action="store_true", help="keep the game's loop points (two loops and a fade) "
                    "instead of one pass")
    ex.add_argument("-j", "--jobs", type=int, help="folders to work on at once (default: CPU cores - 1, up to 8)")
    ex.add_argument("--ffmpeg", help="the ffmpeg to use, instead of the one shipped with the app")
    ex.add_argument("--vgmstream", help="the vgmstream-cli to use, instead of the one shipped with the app")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        from .gui import main as gui_main
        return gui_main()
    try:
        install = detect(args.game)
    except NotAnInstall as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.command == "list":
        return _list(install)
    return _extract(install, args)


def _list(install) -> int:
    plan = make_plan(install)
    print(f"{install.game.title} ({install.game.id}) at {install.root}")
    for cat, label in CATEGORIES.items():
        folders = [f for f in plan.folders if f.category == cat]
        if folders:
            size = sum(f.size for f in folders)
            print(f"  {cat:7} {label}: {len(folders)} folders, {human_size(size)}")
    chars = plan.characters()
    if chars:
        from .names import character_names
        names = character_names(install)
        print("  characters with voice lines:")
        for c in chars:
            print(f"    {character_folder(c, names)}")
    return 0


def _extract(install, args) -> int:
    from .convert import Job
    from .run import run

    from .names import character_names
    try:
        plan = make_plan(install, _split(args.categories), _split(args.characters), character_names(install))
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if not plan.folders:
        print("error: nothing to extract with these choices", file=sys.stderr)
        return 2
    try:
        tools = locate(args.ffmpeg, args.vgmstream)
        missing = missing_encoders(tools.ffmpeg)
    except (ToolMissing, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    fmt = FORMATS[args.format]
    if fmt.codec in missing:
        print(f"error: {tools.ffmpeg} can't encode {fmt.label} (no {fmt.codec} encoder)", file=sys.stderr)
        return 2
    from pathlib import Path
    from .names import music_names
    job = Job(install.game, Path(args.output).expanduser(), fmt, args.quality, tools, loop=args.loop,
              music=music_names(install))
    signal.signal(signal.SIGINT, lambda *_: job.cancel.set())

    last = [0.0]

    def show(p) -> None:
        now = time.monotonic()
        if now - last[0] < 0.5 and p.folders_done < p.folders_total:
            return
        last[0] = now
        line = (f"\r{p.fraction * 100:5.1f}%  {p.folders_done}/{p.folders_total} folders  "
                f"{p.written} written  {p.skipped} already there  {p.failed} failed")
        print(line.ljust(100), end="", flush=True)

    print(f"{install.game.title}: {len(plan.folders)} folders, {human_size(plan.size)} -> "
          f"{job.game_root} as {fmt.label}. Ctrl+C stops after the folders that are running.")
    summary = run(plan, job, jobs=args.jobs, on_progress=show)
    print()
    print(f"{'Cancelled' if summary.cancelled else 'Done'} in {summary.seconds:.0f} s: {summary.written} written, "
          f"{summary.skipped} already there, {len(summary.failures)} failed. Log: {summary.log}")
    for line in summary.failures[:20]:
        print("  " + line.splitlines()[0])
    if len(summary.failures) > 20:
        print(f"  ... and {len(summary.failures) - 20} more in the log")
    return 1 if summary.failures or summary.cancelled else 0
