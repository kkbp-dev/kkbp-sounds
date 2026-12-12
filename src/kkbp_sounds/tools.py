"""Finds the two programs the app runs: vgmstream-cli, which decodes the games' FMOD audio, and
ffmpeg, which encodes it. Looked for, in order:

1. a path the user gave (the --ffmpeg/--vgmstream options, or the app's settings);
2. the copy shipped with the app: `bin/` beside the executable in a release build;
3. a developer's copy in the repository's `.tools/` folder (tools/fetch_tools.py puts them there);
4. the system PATH.

Imports only the standard library.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

EXE = ".exe" if sys.platform == "win32" else ""
NAMES = {"ffmpeg": "ffmpeg" + EXE, "vgmstream": "vgmstream-cli" + EXE}

# Encoders the app needs from ffmpeg; a build without one can't make that Format.
NEEDED_ENCODERS = ("libvorbis", "libopus", "libmp3lame", "aac", "flac", "pcm_s16le")

# Keeps a console window from flashing up for every child process on Windows.
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


class ToolMissing(RuntimeError):
    pass


def _search_dirs() -> list[Path]:
    dirs = []
    if getattr(sys, "frozen", False):                 # a PyInstaller build
        exe_dir = Path(sys.executable).resolve().parent
        dirs += [exe_dir / "bin", Path(getattr(sys, "_MEIPASS", exe_dir)) / "bin"]
    repo = Path(__file__).resolve().parents[2]
    dirs += [repo / ".tools" / "bin"]
    return dirs


def find(tool: str, override: str | os.PathLike | None = None) -> Path:
    """The path of `tool` ("ffmpeg" or "vgmstream"), or ToolMissing saying where it looked."""
    name = NAMES[tool]
    if override:
        path = Path(override).expanduser()
        if path.is_dir():
            path = path / name
        if path.is_file():
            return path
        raise ToolMissing(f"{tool} was not found at {path}")
    for folder in _search_dirs():
        if (folder / name).is_file():
            return folder / name
    found = shutil.which(name)
    if found:
        return Path(found)
    raise ToolMissing(f"{name} was not found beside the app, in .tools/bin or on the PATH")


@dataclass(frozen=True)
class Tools:
    ffmpeg: Path
    vgmstream: Path


def locate(ffmpeg: str | None = None, vgmstream: str | None = None) -> Tools:
    return Tools(find("ffmpeg", ffmpeg), find("vgmstream", vgmstream))


def missing_encoders(ffmpeg: Path) -> list[str]:
    """The NEEDED_ENCODERS this ffmpeg lacks."""
    out = subprocess.run([str(ffmpeg), "-hide_banner", "-encoders"], capture_output=True, text=True,
                         check=True, **NO_WINDOW).stdout
    have = {line.split()[1] for line in out.splitlines() if len(line.split()) > 1 and line.startswith(" A")}
    return [e for e in NEEDED_ENCODERS if e not in have]
