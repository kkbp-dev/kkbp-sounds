"""Builds the release zip for this platform: fetches the pinned tools, runs PyInstaller, checks the
built programs start, and zips the folder into dist/.

    python tools/build_app.py

Needs PyInstaller, PySide6-Essentials and UnityPy in the running Python (see requirements-build.txt).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

import fetch_tools  # noqa: E402
from kkbp_sounds import __version__  # noqa: E402


def main() -> None:
    plat = fetch_tools.this_platform()
    build = REPO / "build"
    tools = build / "tools" / plat
    shutil.rmtree(tools, ignore_errors=True)
    fetch_tools.install(plat, tools)

    dist = REPO / "dist"
    work = build / "pyinstaller"
    env = {**os.environ, "KKBP_SOUNDS_TOOLS": str(tools)}
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", str(dist),
                    "--workpath", str(work), str(REPO / "packaging" / "kkbp-sounds.spec")], check=True, env=env)

    folder = dist / "kkbp-sounds"
    exe = ".exe" if plat.startswith("windows") else ""
    cli = folder / f"kkbp-sounds-cli{exe}"
    out = subprocess.run([str(cli), "--version"], capture_output=True, text=True, check=True).stdout.strip()
    print(f"built: {out}")
    smoke = subprocess.run([str(cli), "list", str(build)], capture_output=True, text=True)
    assert smoke.returncode == 2 and "not a game folder" in smoke.stderr, smoke.stderr
    from kkbp_sounds.tools import missing_encoders
    shipped = next(folder.rglob(f"bin/ffmpeg{exe}"))
    missing = missing_encoders(shipped)
    assert not missing, f"the shipped ffmpeg lacks {missing}"
    vgm = subprocess.run([str(shipped.with_name(f"vgmstream-cli{exe}")), "-V"], capture_output=True, text=True)
    import json   # -V prints its formats as JSON and exits with 1, so the exit code says nothing
    try:
        formats = json.loads(vgm.stdout)["extensions"]["vgm"]
    except (ValueError, KeyError) as e:
        raise SystemExit(f"the shipped vgmstream-cli doesn't run (exit {vgm.returncode}): {vgm.stderr.strip()}") from e
    assert "fsb" in formats, "the shipped vgmstream-cli can't read .fsb"
    print("shipped tools: ffmpeg has every encoder, vgmstream-cli reads .fsb")
    if plat.startswith("linux"):   # Qt's X11 window needs it, and minimal systems lack it
        assert list(folder.rglob("libxcb-cursor.so*")), "libxcb-cursor isn't bundled: install libxcb-cursor0 first"

    if plat.startswith("macos"):
        top = dist / "kkbp-sounds.app"
        root_name = "kkbp-sounds.app"
    else:
        top = folder
        root_name = "kkbp-sounds"
    zip_path = dist / f"kkbp-sounds-{__version__}-{plat}.zip"
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(top.rglob("*")):
            arc = Path(root_name) / p.relative_to(top)
            if p.is_symlink():                      # .app bundles use symlinks; keep them as links
                info = zipfile.ZipInfo(str(arc))
                info.external_attr = 0o120777 << 16
                z.writestr(info, os.readlink(p))
            elif p.is_file():
                info = zipfile.ZipInfo.from_file(p, str(arc))
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(p, "rb") as f:
                    z.writestr(info, f.read())
    print(f"{zip_path} ({zip_path.stat().st_size / 2**20:.0f} MB)")


if __name__ == "__main__":
    main()
