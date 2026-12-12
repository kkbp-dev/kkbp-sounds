"""Builds vgmstream-cli from its pinned source with only Vorbis, which every game Clip uses, and links
libogg and libvorbis statically, so the program needs nothing installed beside it.

The macOS build uses this: vgmstream's own macOS release loads FFmpeg, libvorbis, libogg and mpg123
from Homebrew, which users don't have. Needs CMake and a C compiler (Xcode's on macOS).

    python3 tools/build_vgmstream.py --dest DIR

Downloads are kept in `.tools/dl` and reused. Imports only the standard library.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import fetch_tools  # noqa: E402

# (url, sha256, the folder the tarball unpacks to). The xiph.org hashes match its SHA256SUMS files.
VGMSTREAM = ("https://github.com/vgmstream/vgmstream/archive/refs/tags/r2168.tar.gz",
             "6390ac616c4a248616f1b9bf6352fe949fcf2350a84844ba9416feac94f02225", "vgmstream-r2168")
OGG = ("https://downloads.xiph.org/releases/ogg/libogg-1.3.6.tar.gz",
       "83e6704730683d004d20e21b8f7f55dcb3383cdf84c0daedf30bde175f774638", "libogg-1.3.6")
VORBIS = ("https://downloads.xiph.org/releases/vorbis/libvorbis-1.3.7.tar.gz",
          "0e982409a9c3fc82ee06e08205b1355e5c6aa4c36bca58146ef399621b0ce5ab", "libvorbis-1.3.7")

MACOS_TARGET = "12.0"   # the oldest macOS the binary runs on
# Libraries a self-contained macOS binary may still load: the system's own.
SYSTEM_PREFIXES = ("/usr/lib/", "/System/")


def unpack(pin: tuple[str, str, str], into: Path) -> Path:
    url, sha, folder = pin
    archive = fetch_tools.fetch(url, sha)
    with tarfile.open(archive) as t:
        t.extractall(into, filter="data")
    return into / folder


def cmake() -> str:
    found = shutil.which("cmake")
    if not found:
        raise SystemExit("CMake is needed: install it (on macOS, `brew install cmake` or `pip install cmake`)")
    return found


def build(dest: Path, work: Path) -> Path:
    shutil.rmtree(work, ignore_errors=True)
    src = work / "src"
    src.mkdir(parents=True)
    vgm, ogg, vorbis = (unpack(p, src) for p in (VGMSTREAM, OGG, VORBIS))
    out = work / "build"
    args = [cmake(), "-S", str(vgm), "-B", str(out), "-DCMAKE_BUILD_TYPE=Release",
            "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",          # libogg's CMake predates CMake 4
            f"-DOGG_PATH={ogg}", f"-DVORBIS_PATH={vorbis}",   # build these from source, statically
            "-DUSE_VORBIS=ON", "-DUSE_MPEG=OFF", "-DUSE_FFMPEG=OFF", "-DUSE_CELT=OFF", "-DUSE_SPEEX=OFF",
            "-DBUILD_V123=OFF", "-DBUILD_AUDACIOUS=OFF", "-DBUILD_SHARED_LIBS=OFF"]
    if sys.platform == "darwin":
        args += [f"-DCMAKE_OSX_DEPLOYMENT_TARGET={MACOS_TARGET}", "-DCMAKE_OSX_ARCHITECTURES=arm64"]
    subprocess.run(args, check=True)
    subprocess.run([cmake(), "--build", str(out), "--target", "vgmstream_cli", "--parallel",
                    str(os.cpu_count() or 2)], check=True)
    binary = next(out.rglob("vgmstream-cli"))
    check_self_contained(binary)

    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(binary, dest / "vgmstream-cli")
    licenses = dest / "licenses"
    licenses.mkdir(exist_ok=True)
    shutil.copyfile(vgm / "COPYING", licenses / "vgmstream-COPYING.txt")
    shutil.copyfile(ogg / "COPYING", licenses / "libogg-COPYING.txt")
    shutil.copyfile(vorbis / "COPYING", licenses / "libvorbis-COPYING.txt")
    print(f"built {dest / 'vgmstream-cli'}")
    return dest / "vgmstream-cli"


def check_self_contained(binary: Path) -> None:
    """On macOS, the binary may load only the system's libraries."""
    if sys.platform != "darwin":
        return
    lines = subprocess.run(["otool", "-L", str(binary)], capture_output=True, text=True, check=True).stdout
    libs = [line.split()[0] for line in lines.splitlines()[1:] if line.strip()]
    foreign = [lib for lib in libs if not lib.startswith(SYSTEM_PREFIXES)]
    if foreign:
        raise SystemExit(f"{binary} still loads libraries users won't have: {', '.join(foreign)}")
    print(f"{binary.name} loads only system libraries: {', '.join(libs)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dest", type=Path, default=REPO / ".tools" / "bin")
    ap.add_argument("--work", type=Path, default=REPO / "build" / "vgmstream")
    args = ap.parse_args()
    build(args.dest, args.work)


if __name__ == "__main__":
    main()
