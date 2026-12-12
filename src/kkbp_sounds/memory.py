"""How much memory the machine has left, so a run can wait instead of freezing the desktop. Reads the
operating system's own counters: /proc on Linux, GlobalMemoryStatusEx on Windows, sysctl on macOS,
all through the standard library. A counter that can't be read gives None; nothing is guessed.

Adapted from kkbp-maps (extension/kkbp_maps/jobs/memory.py). Imports only the standard library.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import sys
from pathlib import Path

GB = 2**30


def available_memory() -> int | None:
    try:
        if sys.platform.startswith("linux"):
            return _meminfo()["MemAvailable"]
        if sys.platform == "win32":
            return _windows_status().ullAvailPhys
        if sys.platform == "darwin":
            level = _sysctl_int("kern.memorystatus_level")   # the share of memory free, in percent
            total = _sysctl_int("hw.memsize")
            return None if level is None or total is None else total * level // 100
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return None


def total_memory() -> int | None:
    try:
        if sys.platform.startswith("linux"):
            return _meminfo()["MemTotal"]
        if sys.platform == "win32":
            return _windows_status().ullTotalPhys
        if sys.platform == "darwin":
            return _sysctl_int("hw.memsize")
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return None


def _meminfo() -> dict[str, int]:
    out = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, _, rest = line.partition(":")
        out[name] = int(rest.split()[0]) * 1024
    return out


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def _windows_status() -> _MemoryStatusEx:
    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return status


def _sysctl_int(name: str) -> int | None:
    libc = ctypes.CDLL(ctypes.util.find_library("c"))
    value = ctypes.c_uint64(0)
    size = ctypes.c_size_t(ctypes.sizeof(value))
    if libc.sysctlbyname(name.encode(), ctypes.byref(value), ctypes.byref(size), None, ctypes.c_size_t(0)) != 0:
        return None
    return value.value & ((1 << (8 * size.value)) - 1)


def human_size(n: int) -> str:
    """A byte count as MB or GB, for people."""
    return f"{n / GB:.1f} GB" if n >= GB else f"{n / 2**20:.0f} MB"
