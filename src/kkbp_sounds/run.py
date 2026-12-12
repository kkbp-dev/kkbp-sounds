"""Runs a Plan: several Folders at once, with progress, cancelling, a memory check and a log.

The work of a Folder is mostly in vgmstream-cli and ffmpeg, so threads are enough to keep every core
busy. Before a Folder starts, the run waits while the machine is short of memory, unless nothing
else is running, so a large run can't freeze the desktop.
"""

from __future__ import annotations

import os
import threading
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, CancelledError, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import __version__
from .convert import Cancelled, FolderResult, Job, convert_folder
from .memory import GB, available_memory
from .plan import Folder, Plan

LOG_NAME = "kkbp-sounds.log"
MIN_AVAILABLE = 1.5 * GB


@dataclass
class Progress:
    total_bytes: int
    done_bytes: int = 0
    folders_total: int = 0
    folders_done: int = 0
    written: int = 0
    skipped: int = 0
    failed: int = 0
    current: list[str] = field(default_factory=list)   # the Folders running now
    message: str = ""

    @property
    def fraction(self) -> float:
        return self.done_bytes / self.total_bytes if self.total_bytes else 1.0


@dataclass
class Summary:
    written: int
    skipped: int
    failures: list[str]
    cancelled: bool
    seconds: float
    log: Path


def default_jobs() -> int:
    return max(1, min(8, (os.cpu_count() or 2) - 1))


def run(plan: Plan, job: Job, *, jobs: int | None = None,
        on_progress: Callable[[Progress], None] = lambda p: None) -> Summary:
    jobs = jobs or default_jobs()
    start = time.monotonic()
    job.game_root.mkdir(parents=True, exist_ok=True)
    log_path = job.output / LOG_NAME
    progress = Progress(plan.size, folders_total=len(plan.folders))
    failures: list[str] = []
    lock = threading.Lock()

    def report(message: str = "") -> None:
        with lock:
            if message:
                progress.message = message
            snapshot = Progress(**{**progress.__dict__, "current": list(progress.current)})
        on_progress(snapshot)

    def work(folder: Folder) -> FolderResult:
        _wait_for_memory(job, progress, report)
        with lock:
            progress.current.append(folder.out.as_posix())
        report()
        try:
            return convert_folder(folder, job)
        except Cancelled:
            raise
        except Exception as e:   # one broken Folder must not stop the rest
            result = FolderResult(folder)
            result.failed.append(f"(folder) {type(e).__name__}: {e}\n{traceback.format_exc()}")
            return result
        finally:
            with lock:
                progress.current.remove(folder.out.as_posix())

    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"\n=== kkbp-sounds {__version__}, {datetime.now():%Y-%m-%d %H:%M:%S}: "
                  f"{plan.install.game.title} at {plan.install.root} -> {job.game_root}, "
                  f"{job.format.label} ({'lossless' if job.format.lossless else job.quality}), "
                  f"{len(plan.folders)} folders, {jobs} at once\n")
        report("Starting")
        cancelled = False
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            pending = {pool.submit(work, f): f for f in plan.folders}
            while pending:
                done, _ = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
                for fut in done:
                    folder = pending.pop(fut)
                    try:
                        result = fut.result()
                    except (Cancelled, CancelledError):
                        cancelled = True
                        continue
                    with lock:
                        progress.done_bytes += folder.size
                        progress.folders_done += 1
                        progress.written += result.written
                        progress.skipped += result.skipped
                        progress.failed += len(result.failed)
                    for f in result.failed:
                        line = f"{folder.out.as_posix()}: {f}"
                        failures.append(line)
                        log.write("FAILED " + line + "\n")
                    log.write(f"{folder.out.as_posix()}: {result.written} written, {result.skipped} already there, "
                              f"{len(result.failed)} failed\n")
                    log.flush()
                    report(f"Finished {folder.out.as_posix()}")
                if job.cancel.is_set() and not cancelled:
                    cancelled = True
                    for fut in pending:
                        fut.cancel()
                    report("Stopping after the folders that are running")
        seconds = time.monotonic() - start
        log.write(f"{'Cancelled' if cancelled else 'Done'} in {seconds:.0f} s: {progress.written} written, "
                  f"{progress.skipped} already there, {len(failures)} failed\n")
    report("Cancelled" if cancelled else "Done")
    return Summary(progress.written, progress.skipped, failures, cancelled, seconds, log_path)


def _wait_for_memory(job: Job, progress: Progress, report) -> None:
    while not job.cancel.is_set():
        free = available_memory()
        if free is None or free >= MIN_AVAILABLE or not progress.current:
            return
        report(f"Waiting: less than {MIN_AVAILABLE / GB:.1f} GB of memory is free")
        time.sleep(1.0)
    raise Cancelled()
