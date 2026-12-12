"""Downloads the pinned vgmstream-cli and ffmpeg for one platform, checks their hashes and puts them,
with their licenses, in a bin folder. On macOS vgmstream-cli is built from its pinned source instead
(tools/build_vgmstream.py), since its own macOS release needs Homebrew libraries; that build runs only
on a Mac. The result goes in: `.tools/bin` for development (the default), or the folder a
release build ships.

    python3 tools/fetch_tools.py [--platform linux-x64|windows-x64|macos-arm64] [--dest DIR]

Downloads are kept in `.tools/dl` and reused. Imports only the standard library.
"""

from __future__ import annotations

import argparse
import hashlib
import platform
import shutil
import stat
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CACHE = REPO / ".tools" / "dl"

VGMSTREAM = "https://github.com/vgmstream/vgmstream/releases/download/r2168/"
# The LGPL ffmpeg this project builds (tools/build_ffmpeg.py, the ffmpeg workflow).
FFMPEG = "https://github.com/kkbp-dev/kkbp-sounds/releases/download/tools-ffmpeg-9.1/"

# platform -> (vgmstream zip, its sha256, ffmpeg zip, its sha256);
# no zip means vgmstream-cli is built from source (tools/build_vgmstream.py)
PINS = {
    "linux-x64": (
        "vgmstream-linux.zip", "2dfdfddda68e0e36e62f20dc050a4e45f4bc3318c7efeadf8a063df646d57c84",
        "ffmpeg-linux-x64.zip", "40b1055df98df06c42a9af81cb4103872362aae4264e246d3c5d5ad54e8c66f3"),
    "windows-x64": (
        "vgmstream-win64.zip", "692d45070852a35c1fa42726aa3c9de528e44eec925d37d99b1074256b99a229",
        "ffmpeg-windows-x64.zip", "ffec10330288aa691a50da6d500a12fc53b2da26d358f895fd393e46cf77bb93"),
    "macos-arm64": (
        None, None,
        "ffmpeg-macos-arm64.zip", "20f0a2eefdf4ee8ab0a3744114698b5ba9f1b7ad6331da39bcceaeb79bd7ad33"),
}

# Files of the vgmstream zips that the app doesn't need.
SKIP = {"README.md", "USAGE.md"}


def this_platform() -> str:
    machine = platform.machine().lower()
    if sys.platform == "win32" and machine in ("amd64", "x86_64"):
        return "windows-x64"
    if sys.platform == "darwin" and machine == "arm64":
        return "macos-arm64"
    if sys.platform.startswith("linux") and machine in ("x86_64", "amd64"):
        return "linux-x64"
    raise SystemExit(f"no pinned tools for {sys.platform} {machine}; pass --platform")


def fetch(url: str, sha256: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / url.rsplit("/", 1)[1]
    if not path.is_file() or _sha256(path) != sha256:
        print(f"downloading {url}")
        part = path.with_name(path.name + ".part")
        with urllib.request.urlopen(url) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f)
        if _sha256(part) != sha256:
            part.unlink()
            raise SystemExit(f"{url}: sha256 does not match the pin")
        part.replace(path)
    return path


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def install(plat: str, dest: Path) -> None:
    vgm_zip, vgm_sha, ff_zip, ff_sha = PINS[plat]
    exe = ".exe" if plat.startswith("windows") else ""
    dest.mkdir(parents=True, exist_ok=True)
    licenses = dest / "licenses"
    licenses.mkdir(exist_ok=True)

    if vgm_zip is None:
        if sys.platform != "darwin":
            raise SystemExit(f"{plat}: vgmstream-cli is built from source, which only works on that platform")
        import build_vgmstream
        build_vgmstream.build(dest, REPO / "build" / "vgmstream")
    else:
        with zipfile.ZipFile(fetch(VGMSTREAM + vgm_zip, vgm_sha)) as z:
            for info in z.infolist():
                name = Path(info.filename).name
                if info.is_dir() or name in SKIP:
                    continue
                target = licenses / "vgmstream-COPYING.txt" if name == "COPYING" else dest / name
                target.write_bytes(z.read(info))
    if not (licenses / "vgmstream-COPYING.txt").exists():   # the Linux and macOS zips carry none
        lic = fetch("https://raw.githubusercontent.com/vgmstream/vgmstream/r2168/COPYING",
                    "fcc26d35c4c4365e31f21734f846e4ee362ff0b57ba696085605a7b4768d8763")
        shutil.copyfile(lic, licenses / "vgmstream-COPYING.txt")

    with zipfile.ZipFile(fetch(FFMPEG + ff_zip, ff_sha)) as z:   # ffmpeg and licenses/*
        for info in z.infolist():
            if not info.is_dir():
                target = dest.joinpath(*Path(info.filename).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info))

    if not exe:
        for name in ("ffmpeg", "vgmstream-cli"):
            p = dest / name
            p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"{plat}: tools in {dest}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--platform", choices=sorted(PINS))
    ap.add_argument("--dest", type=Path, default=REPO / ".tools" / "bin")
    args = ap.parse_args()
    install(args.platform or this_platform(), args.dest)


if __name__ == "__main__":
    main()
