"""Game-backed tests: extract a small Category of each installed Game to every Format and check the
files against the clips. They skip without the installs or the tools."""

from __future__ import annotations

import subprocess

import pytest

from kkbp_sounds.convert import Job, merged_clips, unique_names
from kkbp_sounds.formats import FORMATS
from kkbp_sounds.plan import make_plan
from kkbp_sounds.run import run


def decoded_seconds(ffmpeg, path, rate=8000) -> float:
    pcm = subprocess.run([str(ffmpeg), "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(rate),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return len(pcm) / 2 / rate


@pytest.mark.parametrize("fmt", sorted(FORMATS))
def test_system_sounds_in_every_format(install, tools, reader, tmp_path, fmt):
    plan = make_plan(install, {"system"})
    assert plan.folders
    job = Job(install.game, tmp_path, FORMATS[fmt], "standard", tools)
    summary = run(plan, job, jobs=2)
    assert summary.failures == [] and not summary.cancelled

    expected = 0
    for folder in plan.folders:
        clips, errors = merged_clips(folder.bundles)
        assert errors == []
        out_dir = job.game_root.joinpath(*folder.out.parts)
        for clip, name in unique_names(clips):
            expected += 1
            path = out_dir / f"{name}.{FORMATS[fmt].ext}"
            assert path.is_file(), path
            if clip.length > 0.2:
                got = decoded_seconds(reader, path)
                assert got == pytest.approx(clip.length, abs=0.1), (path, got, clip.length)
    assert summary.written == expected
    assert not list(tmp_path.rglob("*.part"))


def test_resume_and_cancel(install, tools, tmp_path):
    plan = make_plan(install, {"system"})
    job = Job(install.game, tmp_path, FORMATS["ogg"], "small", tools)
    first = run(plan, job, jobs=2)
    again = run(plan, Job(install.game, tmp_path, FORMATS["ogg"], "small", tools), jobs=2)
    assert again.written == 0 and again.skipped == first.written

    stopped = Job(install.game, tmp_path / "stopped", FORMATS["ogg"], "small", tools)
    stopped.cancel.set()
    summary = run(plan, stopped, jobs=2)
    assert summary.cancelled and summary.written == 0
