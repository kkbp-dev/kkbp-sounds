"""Builds the small LGPL ffmpeg the app ships: only the WAV input, the encoders, muxers and filter the
Formats use, with libogg, libvorbis, opus and LAME linked statically, and no GPL or nonfree parts.

CI's `ffmpeg` workflow runs it for each platform and publishes the zips as a `tools-ffmpeg-<version>`
release, which `tools/fetch_tools.py` pins. Linux and macOS build natively; the Windows build is
cross-compiled on Linux with mingw-w64. Needs a C compiler, make and (for x86) nasm.

    python3 tools/build_ffmpeg.py --platform linux-x64|windows-x64|macos-arm64 [--out DIR]
    python3 tools/build_ffmpeg.py --check PATH/TO/ffmpeg     # encode a test tone to every Format
    python3 tools/build_ffmpeg.py --sources DIR              # the source archives, for the release

Downloads are kept in `.tools/dl` and reused. Imports only the standard library.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import wave
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "src"))

import build_vgmstream  # noqa: E402
import fetch_tools  # noqa: E402
from build_vgmstream import OGG, VORBIS  # noqa: E402  (one pin for both builds)

# (url, sha256, the folder the tarball unpacks to). FFmpeg's tarball matches its signature by the
# FFmpeg release signing key (FCF986EA15E6E293A5644F10B4322F04D67658D8); xiph.org's match its sums.
FFMPEG = ("https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz",
          "1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433", "ffmpeg-9.1")
OPUS = ("https://downloads.xiph.org/releases/opus/opus-1.6.1.tar.gz",
        "6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1", "opus-1.6.1")
LAME = ("https://downloads.sourceforge.net/project/lame/lame/3.100/lame-3.100.tar.gz",
        "ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e", "lame-3.100")
SOURCES = (FFMPEG, OGG, VORBIS, OPUS, LAME)

MACOS_TARGET = build_vgmstream.MACOS_TARGET
MINGW = "x86_64-w64-mingw32"

# What the app asks of ffmpeg (formats.py and convert.py): WAV in, these encoders and muxers out.
# The ffmpeg program itself selects the helper filters it always uses (aformat, anull, the buffers);
# aresample converts sample formats and rates, such as to Opus's 48 kHz.
COMPONENTS = [
    "--enable-demuxer=wav", "--enable-decoder=pcm_s16le", "--enable-protocol=file",
    "--enable-encoder=libvorbis,libopus,libmp3lame,aac,flac,pcm_s16le",
    "--enable-muxer=ogg,opus,mp3,ipod,flac,wav", "--enable-filter=aresample",
    "--enable-libvorbis", "--enable-libopus", "--enable-libmp3lame",
]

# A Windows ffmpeg may import only DLLs every Windows has.
WINDOWS_DLLS = {"kernel32.dll", "advapi32.dll", "bcrypt.dll", "user32.dll", "shell32.dll", "ole32.dll",
                "psapi.dll", "msvcrt.dll", "ws2_32.dll"}


def run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def build(plat: str, out: Path, work: Path) -> Path:
    windows = plat == "windows-x64"
    if plat == "macos-arm64" and sys.platform != "darwin":
        raise SystemExit("the macOS ffmpeg is built on a Mac")
    if plat in ("linux-x64", "windows-x64") and not sys.platform.startswith("linux"):
        raise SystemExit(f"the {plat} ffmpeg is built on Linux")

    shutil.rmtree(work, ignore_errors=True)
    src = work / "src"
    src.mkdir(parents=True)
    ffmpeg, ogg, vorbis, opus, lame = (build_vgmstream.unpack(p, src) for p in SOURCES)
    prefix = work / "prefix"
    jobs = str(os.cpu_count() or 2)

    env = dict(os.environ)
    cflags = "-O2"
    if plat == "macos-arm64":
        env["MACOSX_DEPLOYMENT_TARGET"] = MACOS_TARGET
        cflags += f" -arch arm64 -mmacosx-version-min={MACOS_TARGET}"
    env["CFLAGS"] = cflags
    env["PKG_CONFIG_PATH"] = str(prefix / "lib" / "pkgconfig")
    env["PKG_CONFIG_LIBDIR"] = str(prefix / "lib" / "pkgconfig")   # never the system's libraries
    host = [f"--host={MINGW}"] if windows else []
    static = ["--prefix=" + str(prefix), "--disable-shared", "--enable-static"] + host

    # libvorbis 1.3.7 passes an old Apple flag that today's clang refuses.
    conf = vorbis / "configure"
    conf.write_text(conf.read_text().replace(" -force_cpusubtype_ALL", ""))
    # LAME's symbol list names a function its sources no longer have.
    sym = lame / "include" / "libmp3lame.sym"
    sym.write_text("".join(line for line in sym.read_text().splitlines(keepends=True)
                           if line.strip() != "lame_init_old"))

    for folder, extra in ((ogg, []),
                          (vorbis, ["--disable-docs", "--disable-examples", "--disable-oggtest",
                                    f"--with-ogg={prefix}"]),
                          (opus, ["--disable-doc", "--disable-extra-programs",
                                  "--disable-stack-protector"]),   # mingw would need libssp
                          (lame, ["--disable-frontend", "--disable-decoder", "--disable-gtktest",
                                  "--disable-analyzer-hooks"])):
        run(["./configure"] + static + extra, folder, env)
        run(["make", "-j", jobs], folder, env)
        run(["make", "install"], folder, env)

    args = ["./configure", f"--prefix={prefix}", "--pkg-config-flags=--static",
            f"--extra-cflags=-I{prefix / 'include'}", f"--extra-ldflags=-L{prefix / 'lib'}",
            "--disable-everything", "--disable-autodetect", "--disable-network", "--disable-doc",
            "--disable-ffprobe", "--disable-ffplay", "--disable-avdevice", "--disable-swscale",
            "--disable-debug"] + COMPONENTS
    if plat == "linux-x64":
        args += ["--enable-pthreads", "--extra-ldflags=-static"]
    elif windows:
        args += ["--enable-w32threads", "--target-os=mingw32", "--arch=x86_64",
                 f"--cross-prefix={MINGW}-", "--extra-ldflags=-static",
                 "--pkg-config=pkg-config"]   # not {MINGW}-pkg-config; PKG_CONFIG_LIBDIR keeps it to ours
    else:
        args += ["--enable-pthreads", "--arch=arm64", f"--extra-cflags=-mmacosx-version-min={MACOS_TARGET}",
                 f"--extra-ldflags=-mmacosx-version-min={MACOS_TARGET}"]
    env.pop("CFLAGS")   # FFmpeg picks its own optimisation flags
    run(args, ffmpeg, env)
    run(["make", "-j", jobs], ffmpeg, env)

    exe = "ffmpeg.exe" if windows else "ffmpeg"
    binary = ffmpeg / exe
    check_self_contained(binary, plat)
    configuration = (ffmpeg / "ffbuild" / "config.log").read_text(errors="replace").splitlines()[0]
    return package(plat, binary, configuration, (ffmpeg, ogg, vorbis, opus, lame), out)


def check_self_contained(binary: Path, plat: str) -> None:
    if plat == "macos-arm64":
        build_vgmstream.check_self_contained(binary)
    elif plat == "linux-x64":
        out = subprocess.run(["file", str(binary)], capture_output=True, text=True, check=True).stdout
        if "statically linked" not in out:
            raise SystemExit(f"{binary} isn't static: {out}")
    else:
        out = subprocess.run([f"{MINGW}-objdump", "-p", str(binary)], capture_output=True, text=True,
                             check=True).stdout
        dlls = {line.split(":", 1)[1].strip().lower() for line in out.splitlines() if "DLL Name:" in line}
        foreign = sorted(d for d in dlls if d not in WINDOWS_DLLS and not d.startswith("api-ms-win-"))
        if foreign:
            raise SystemExit(f"{binary} imports DLLs users won't have: {', '.join(foreign)}")
        print(f"{binary.name} imports only system DLLs: {', '.join(sorted(dlls))}")


def package(plat: str, binary: Path, configuration: str, folders: tuple[Path, ...], out: Path) -> Path:
    """ffmpeg-<plat>.zip: the program, its license (LGPL 2.1 or later), the libraries' licenses and
    how it was built."""
    ffmpeg, ogg, vorbis, opus, lame = folders
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"ffmpeg-{plat}.zip"
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    repo = os.environ.get("GITHUB_SERVER_URL", "https://github.com") + "/" + \
        os.environ.get("GITHUB_REPOSITORY", "kkbp-dev/kkbp-sounds")
    tag = os.environ.get("TOOLS_TAG", "")
    built = "\n".join([
        f"ffmpeg {FFMPEG[2].split('-', 1)[1]} for {plat}, built for kkbp-sounds.",
        "",
        "License: GNU LGPL version 2.1 or later (ffmpeg-LICENSE.txt); no GPL or nonfree parts.",
        "Statically linked: " + ", ".join(f.name for f in (ogg, vorbis, opus, lame)) +
        " (their licenses beside this file).",
        "",
        f"Build script: tools/build_ffmpeg.py at {repo}/blob/{commit or 'main'}/tools/build_ffmpeg.py",
        "Source archives, the script included: " +
        (f"ffmpeg-sources.tar in {repo}/releases/tag/{tag}" if tag else "python3 tools/build_ffmpeg.py --sources DIR"),
        "Upstream: " + ", ".join(p[0] for p in SOURCES),
        "",
        "Configured with:",
        configuration.removeprefix("# "),
        "",
    ])
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(binary, binary.name)
        z.write(ffmpeg / "COPYING.LGPLv2.1", "licenses/ffmpeg-LICENSE.txt")
        z.writestr("licenses/ffmpeg-BUILD.txt", built)
        for folder, name in ((ogg, "libogg"), (vorbis, "libvorbis"), (opus, "opus"), (lame, "lame")):
            z.write(folder / "COPYING", f"licenses/{name}-COPYING.txt")
    print(f"packed {archive} ({archive.stat().st_size:,} bytes)")
    return archive


def check(ffmpeg: Path) -> None:
    """Encodes a test tone the way convert.py does, to every Format and Quality, and checks the license."""
    from kkbp_sounds.formats import FORMATS, QUALITIES

    lic = subprocess.run([str(ffmpeg), "-hide_banner", "-L"], capture_output=True, text=True, check=True).stdout
    if "Lesser General Public License" not in lic or "version 3" in lic:
        raise SystemExit(f"{ffmpeg} isn't LGPL 2.1 or later:\n{lic}")
    with tempfile.TemporaryDirectory() as tmp:
        tone = Path(tmp) / "tone.wav"
        with wave.open(str(tone), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes(b"".join(struct.pack("<hh", s, s) for s in
                                   (int(8000 * math.sin(2 * math.pi * 440 * i / 44100)) for i in range(44100))))
        for fmt in FORMATS.values():
            for quality in (QUALITIES if not fmt.lossless else ("standard",)):
                dst = Path(tmp) / f"out-{quality}.{fmt.ext}"
                subprocess.run([str(ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                                "-i", str(tone), "-map", "0:a"] + fmt.encode_args(quality) +
                               ["-metadata", "title=Tone", "-metadata", "album=Test", "-f", fmt.muxer, str(dst)],
                               check=True)
                if dst.stat().st_size < 1000:
                    raise SystemExit(f"{fmt.id} {quality}: only {dst.stat().st_size} bytes")
            print(f"{fmt.id}: encodes")
    print(f"{ffmpeg} is LGPL and makes every Format")


def sources(dest: Path) -> Path:
    """ffmpeg-sources.tar: every source archive the build uses, and the build scripts."""
    dest.mkdir(parents=True, exist_ok=True)
    tar = dest / "ffmpeg-sources.tar"
    with tarfile.open(tar, "w") as t:
        for url, sha, _ in SOURCES:
            path = fetch_tools.fetch(url, sha)
            t.add(path, f"sources/{path.name}")
        for script in ("build_ffmpeg.py", "build_vgmstream.py", "fetch_tools.py"):
            t.add(REPO / "tools" / script, f"tools/{script}")
    print(f"packed {tar} ({tar.stat().st_size:,} bytes)")
    return tar


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--platform", choices=sorted(fetch_tools.PINS))
    group.add_argument("--check", type=Path, metavar="FFMPEG")
    group.add_argument("--sources", type=Path, metavar="DIR")
    ap.add_argument("--out", type=Path, default=REPO / "build" / "ffmpeg-dist")
    ap.add_argument("--work", type=Path, default=REPO / "build" / "ffmpeg")
    args = ap.parse_args()
    if args.check:
        check(args.check)
    elif args.sources:
        sources(args.sources)
    else:
        build(args.platform, args.out, args.work)


if __name__ == "__main__":
    main()
