"""Turns one Folder's clips into files of the chosen Format.

The clips' FSB5 banks are written to a work folder, decoded to WAV by vgmstream-cli many at a time,
then encoded by ffmpeg many at a time (one ffmpeg process with several inputs and outputs). Each
output is written to a part file and renamed when it is complete, so a file that exists is
finished, and a run that stopped can resume by skipping it.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .formats import Format
from .games import CATEGORIES, Game
from .plan import Folder
from .tools import NO_WINDOW, Tools
from .unity import BundleError, Clip, read_clips

MUSIC = ("bgm", "songs")   # the Categories whose clips the music names apply to
DECODE_BATCH = 64     # files per vgmstream-cli call: keeps the command line short on Windows
ENCODE_BATCH = 24     # outputs per ffmpeg call
PART = ".part"

_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                     *(f"LPT{i}" for i in range(1, 10))}


class Cancelled(Exception):
    pass


@dataclass
class Job:
    """The settings of a run that every Folder shares."""
    game: Game
    output: Path            # the run's output folder; clips go under <output>/<Game id>/
    format: Format
    quality: str
    tools: Tools
    loop: bool = False      # False: one pass through each clip, ignoring the game's loop points
    music: dict[str, str] = field(default_factory=dict)   # music clip name -> its name (names.py)
    cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def game_root(self) -> Path:
        return self.output / self.game.id


@dataclass
class FolderResult:
    folder: Folder
    written: int = 0
    skipped: int = 0              # already there from an earlier run
    failed: list[str] = field(default_factory=list)   # "<clip>: <why>"


def safe_name(name: str) -> str:
    """A clip name as a file name that is valid on Windows, macOS and Linux."""
    out = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).rstrip(" .") or "_"
    if out.split(".")[0].upper() in _WINDOWS_RESERVED:
        out = "_" + out
    return out


def unique_names(clips: list[Clip], titles: dict[str, str] | None = None) -> list[tuple[Clip, str]]:
    """Each clip with its file name (without extension), the game's later bundles already applied:
    `bgm_00 (Title Screen)` for a clip `titles` names, the clip name otherwise. Names that differ
    only by case get a suffix, since Windows and macOS can't hold both."""
    seen: dict[str, int] = {}
    out = []
    for clip in clips:
        name = safe_name(clip.name)
        title = (titles or {}).get(clip.name)
        if title:
            name = f"{name} ({safe_name(title)})"
        key = name.casefold()
        if key in seen:
            seen[key] += 1
            name = f"{name}~{seen[key]}"
        else:
            seen[key] = 1
        out.append((clip, name))
    return out


def merged_clips(bundles: tuple[Path, ...]) -> tuple[list[Clip], list[str]]:
    """The clips of a Folder's bundles, a later bundle replacing an earlier clip of the same name,
    and the bundles that couldn't be read."""
    by_name: dict[str, Clip] = {}
    errors = []
    for bundle in bundles:
        try:
            for clip in read_clips(bundle):
                by_name[clip.name] = clip
        except BundleError as e:
            errors.append(str(e))
    return list(by_name.values()), errors


def convert_folder(folder: Folder, job: Job) -> FolderResult:
    result = FolderResult(folder)
    clips, errors = merged_clips(folder.bundles)
    result.failed += [f"(bundle) {e}" for e in errors]
    out_dir = job.game_root.joinpath(*folder.out.parts)
    titles = job.music if folder.category in MUSIC else {}
    todo = []
    for clip, name in unique_names(clips, titles):
        dst = out_dir / f"{name}.{job.format.ext}"
        if dst.exists():
            result.skipped += 1
        else:
            todo.append((clip, dst))
    if not todo:
        return result
    out_dir.mkdir(parents=True, exist_ok=True)
    album = f"{job.game.title} - {CATEGORIES[folder.category]}"
    with tempfile.TemporaryDirectory(prefix="kkbp-sounds-") as work:
        work = Path(work)
        for start in range(0, len(todo), DECODE_BATCH):
            _check(job)
            batch = todo[start:start + DECODE_BATCH]
            wavs = _decode(batch, work, job, result)
            for enc_start in range(0, len(wavs), ENCODE_BATCH):
                _check(job)
                _encode(wavs[enc_start:enc_start + ENCODE_BATCH], album, titles, job, result)
            for wav, _, _ in wavs:
                wav.unlink(missing_ok=True)
    return result


def _check(job: Job) -> None:
    if job.cancel.is_set():
        raise Cancelled()


def _decode(batch: list[tuple[Clip, Path]], work: Path, job: Job,
            result: FolderResult) -> list[tuple[Path, Clip, Path]]:
    names = []
    for i, (clip, _) in enumerate(batch):
        name = f"{i:04d}.fsb"
        (work / name).write_bytes(clip.data)
        names.append(name)
    cmd = [str(job.tools.vgmstream)] + ([] if job.loop else ["-i"]) + ["-o", "?f.wav"] + names
    proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, errors="replace", **NO_WINDOW)
    out = []
    for name, (clip, dst) in zip(names, batch):
        wav = work / (name + ".wav")
        (work / name).unlink(missing_ok=True)
        if wav.is_file() and wav.stat().st_size > 44:
            out.append((wav, clip, dst))
        else:
            why = _last_line(proc.stdout + proc.stderr) or f"vgmstream exited with {proc.returncode}"
            result.failed.append(f"{clip.name}: can't decode ({why})")
    return out


def _encode(batch: list[tuple[Path, Clip, Path]], album: str, titles: dict[str, str], job: Job,
            result: FolderResult) -> None:
    if _run_ffmpeg(batch, album, titles, job) == 0:
        done = [(wav, clip, dst) for wav, clip, dst in batch if _finish(dst)]
        result.written += len(done)
        failed = [b for b in batch if b not in done]
    else:
        failed = batch
    if len(batch) > 1 and failed:
        for item in failed:          # find which ones fail, one at a time
            _encode([item], album, titles, job, result)
        return
    for wav, clip, dst in failed:
        _part(dst).unlink(missing_ok=True)
        result.failed.append(f"{clip.name}: can't encode to {job.format.label}")


def _run_ffmpeg(batch, album: str, titles: dict[str, str], job: Job) -> int:
    cmd = [str(job.tools.ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    for wav, _, _ in batch:
        cmd += ["-i", str(wav)]
    encode = job.format.encode_args(job.quality)
    for i, (_, clip, dst) in enumerate(batch):
        cmd += ["-map", f"{i}:a"] + encode + [
            "-metadata", f"title={titles.get(clip.name) or clip.name}", "-metadata", f"album={album}",
            "-f", job.format.muxer, str(_part(dst))]
    return subprocess.run(cmd, capture_output=True, **NO_WINDOW).returncode


def _part(dst: Path) -> Path:
    return dst.with_name(dst.name + PART)


def _finish(dst: Path) -> bool:
    part = _part(dst)
    if not part.is_file() or part.stat().st_size == 0:
        return False
    os.replace(part, dst)
    return True


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""
