"""Shared fixtures. Game-backed tests use the developer's installs in ../games (or KKBP_SOUNDS_GAMES)
and the tools in .tools/bin or on the PATH, and skip when either is missing. They read their output
back with a full ffmpeg from the PATH (or KKBP_SOUNDS_READER), since the shipped one only encodes."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from kkbp_sounds.games import GAMES, NotAnInstall, detect  # noqa: E402
from kkbp_sounds.tools import ToolMissing, locate  # noqa: E402

GAMES_DIR = Path(os.environ.get("KKBP_SOUNDS_GAMES", REPO.parent / "games"))
FOLDERS = {"KK": "Koikatsu", "KKS": "Koikatsu Sunshine", "SVS": "Summer Vacation Scramble"}


def installed(game_id: str):
    try:
        return detect(GAMES_DIR / FOLDERS[game_id])
    except NotAnInstall:
        return None


@pytest.fixture(params=[g.id for g in GAMES])
def install(request):
    found = installed(request.param)
    if found is None:
        pytest.skip(f"no {request.param} install in {GAMES_DIR}")
    return found


@pytest.fixture(scope="session")
def tools():
    try:
        return locate()
    except ToolMissing as e:
        pytest.skip(str(e))


@pytest.fixture(scope="session")
def reader() -> Path:
    """An ffmpeg that decodes every Format; the shipped one has no decoders but WAV's."""
    found = os.environ.get("KKBP_SOUNDS_READER") or shutil.which("ffmpeg")
    if not found:
        pytest.skip("no ffmpeg on the PATH to read the output back (or set KKBP_SOUNDS_READER)")
    return Path(found)


def make_tree(root: Path, data_folder: str, files: list[str]) -> Path:
    """A fake install: the data folder and empty files under abdata/sound/data."""
    (root / data_folder).mkdir(parents=True)
    data = root / "abdata" / "sound" / "data"
    data.mkdir(parents=True)
    for f in files:
        p = data / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 10)
    return root
