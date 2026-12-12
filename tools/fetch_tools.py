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
import gzip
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
FFMPEG = "https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/"

# platform -> (vgmstream zip, its sha256, ffmpeg gz, its sha256, ffmpeg license gz, its sha256);
# no zip means vgmstream-cli is built from source (tools/build_vgmstream.py)
PINS = {
    "linux-x64": (
        "vgmstream-linux.zip", "2dfdfddda68e0e36e62f20dc050a4e45f4bc3318c7efeadf8a063df646d57c84",
        "ffmpeg-linux-x64.gz", "bfe8a8fc511530457b528c48d77b5737527b504a3797a9bc4866aeca69c2dffa",
        "linux-x64.LICENSE.gz", "e6f01cb10f21032b80e78a1b0bd13d6c387d6f18eed9a37f99ea35d7e3f7bb7a"),
    "windows-x64": (
        "vgmstream-win64.zip", "692d45070852a35c1fa42726aa3c9de528e44eec925d37d99b1074256b99a229",
        "ffmpeg-win32-x64.gz", "8883a3dffbd0a16cf4ef95206ea05283f78908dbfb118f73c83f4951dcc06d77",
        "win32-x64.LICENSE.gz", "d751d40ef8ba97bf46964ae203bf88e7c0027b5459946ac758403c1bb032523f"),
    "macos-arm64": (
        None, None,
        "ffmpeg-darwin-arm64.gz", "8923876afa8db5585022d7860ec7e589af192f441c56793971276d450ed3bbfa",
        "darwin-arm64.LICENSE.gz", "5995e6d7b7fdb371505351fce50b9d6fd4d051f69d3468ed4dd4cbfc14a5b916"),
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
    vgm_zip, vgm_sha, ff_gz, ff_sha, lic_gz, lic_sha = PINS[plat]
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

    with gzip.open(fetch(FFMPEG + ff_gz, ff_sha)) as src, open(dest / f"ffmpeg{exe}", "wb") as out:
        shutil.copyfileobj(src, out)
    with gzip.open(fetch(FFMPEG + lic_gz, lic_sha)) as src, open(licenses / "ffmpeg-LICENSE.txt", "wb") as out:
        shutil.copyfileobj(src, out)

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
