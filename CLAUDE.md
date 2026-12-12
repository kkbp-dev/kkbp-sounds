# Working on kkbp-sounds

Instructions for an AI agent (or anyone) changing this repository. Read this first, then [CONTEXT.md](CONTEXT.md), the glossary; use its terms, not the ones it lists under "Avoid".

kkbp-sounds reads the sound data of a user's own KK, KKS or SVS install and writes it as ordinary audio files in the Format they choose. It is a desktop app (a Qt window and a command line) built per platform with PyInstaller, shipping two Tools beside it: vgmstream-cli to decode the games' FMOD audio and ffmpeg to encode. It is a sister project of KKBP and kkbp-maps, whose repositories sit beside this one at `../kkbp` and `../kkbp-maps` on the development machine.

Status: v0.1.0, tested on Linux with KK, KKS and SVS. The Windows and macOS builds come from CI and are untried by hand.

## How it works

1. `games.py` detects the Game from its `<Name>_Data` folder and says which folders under `abdata/sound/data` hold which Category.
2. `plan.py` makes the Plan from the file tree alone: the Folders to read, their output paths and sizes. `names.py` gives it each Character's name, so a voice Folder goes to `voice/c00 (Sexy)/…`: personalities from the game's `cha_sample_voice` lists (MessagePack), story characters from their cards in `action/fixchara`, both in English from HF Patch's translations (`BepInEx/Translation/en`) when the install has them, in Japanese otherwise. Characters the game names nowhere get a label from `games.py` (`c-100`, the side characters). SVS isn't named yet (`Game.named_characters`). `names.py` also names KK's music from CharaStudio's `BGM_` lists (`Game.named_music`), which `convert.py` puts in the file name (`bgm_00 (Title Screen)`) and the title tag; KKS's lists only say "BGM 01"…, one off from its files, so its music stays unnamed.
3. `run.py` works on several Folders at once (threads; the work is in the Tools' processes) and reports progress. Before a Folder starts it waits while less than 1.5 GB of memory is free, unless nothing else is running.
4. `convert.py` does one Folder: reads its bundles with `unity.py` (later bundles replace earlier Clips of the same name), writes each Clip's FSB5 bank to a work folder, decodes them with vgmstream-cli many at a time, encodes with ffmpeg many at a time (one process, several inputs and outputs), and renames each part file when it is complete. A file that exists is finished, so a run resumes by skipping it.
5. `cli.py` and `gui.py` are the two front ends over the same Plan and run.

KK keeps each Clip's audio in a `.resource` file beside its bundle; KKS and SVS keep it inside the bundle. UnityPy reads both the same way.

## How to work

- Before writing code, list every undecided point with a proposal and wait for the user's OK.
- Work in small commits. Stage files by path; never `git add -A`. End every commit message with the `Co-Authored-By:` trailer of the model that wrote it.
- The git author is a placeholder from the global `~/.gitconfig`; leave it alone.
- Long runs (extracting a whole Game) run in the background.

## Rules the code follows

- **No game content in the repository:** no bundles, clips or extracted audio, not even in tests. Tests that need game data read the developer's installs and skip without them.
- **Files only:** the app never starts or talks to a game.
- **Names come from the install:** no table of personality or character names in the code; a name the install doesn't give stays the bare id.
- **Layers:** only `unity.py` imports UnityPy (`names.py` reads bundles through it), and only `gui.py` imports PySide6. `games.py`, `plan.py`, `formats.py`, `memory.py` and `tools.py` import only the standard library.
- **Three platforms:** Windows x64, macOS arm64 and Linux x64. Use `pathlib`, never hard-coded separators or shell-only tooling. Child processes get `tools.NO_WINDOW`, so Windows shows no console for each one. Command lines stay short (the batches in `convert.py` use short names in a work folder) because Windows limits their length.
- **Game differences** are data in `games.py`, not checks of the Game's id elsewhere.
- **The Tools are pinned** in `tools/fetch_tools.py`, by URL and sha256. On macOS, vgmstream-cli is built from its pinned source with only Vorbis, linked statically (`tools/build_vgmstream.py`, needs CMake and Xcode), because vgmstream's own macOS release loads FFmpeg, libvorbis and mpg123 from Homebrew; the build fails if the binary loads anything but system libraries. ffmpeg is this project's own LGPL build (`tools/build_ffmpeg.py`): only the WAV input and the encoders, muxers and filter the Formats use, with libogg, libvorbis, opus and LAME linked statically and no GPL or nonfree parts. The `ffmpeg` workflow, run by hand with a tag such as `tools-ffmpeg-9.1`, builds it for the three platforms, encodes a test tone to every Format, and publishes the zips and `ffmpeg-sources.tar` as that release; `fetch_tools.py` pins the zips. A new Format needs its encoder and muxer added to `COMPONENTS` there and a new release. While the repository is private, its release downloads need a login: put them in `.tools/dl` with `gh release download` first. Raising a pin: change both, run the fetch for every platform, check the licenses in `bin/licenses/` and update NOTICE. The shipped ffmpeg must have every encoder in `tools.NEEDED_ENCODERS`; `tools/build_app.py` checks it.
- **No in-process FFmpeg:** PyAV's wheels lack libvorbis and include GPL-only libraries, which would put the app itself under the GPL. ffmpeg runs as a separate program, which a user can replace.

## Commands

| What | Command |
|---|---|
| Get the pinned Tools into `.tools/bin` for development | `python3 tools/fetch_tools.py` |
| The tests (about 40 s): host tests, and game-backed ones that skip without the installs in `../games` (or `KKBP_SOUNDS_GAMES`), the Tools, or a full ffmpeg on the PATH (or `KKBP_SOUNDS_READER`) to read the output back, which the shipped one can't | `.venv/bin/python -I -m pytest tests` |
| Run the app from the source | `PYTHONPATH=src .venv/bin/python -m kkbp_sounds [list|extract …]` |
| Build this platform's zip into `dist/` | `<python> -I tools/build_app.py` |

The dev venv needs the packages in `requirements-build.txt`. PyInstaller needs a Python built with a shared library: on this machine the system Python 3.14 (a venv in `.work/venv-build`) works, and KKBP's Python 3.13 doesn't. CI builds on Python 3.13 from `actions/setup-python`.

CI (`.github/workflows/build.yml`) runs the host tests on every push and pull request. The three release builds run by hand (*Run workflow*, which can build one platform only) or for a `v*` tag, which also makes a draft release with the three zips.

## The machine

- The games are in `../games/` (KK `Koikatsu`, KKS `Koikatsu Sunshine`, SVS `Summer Vacation Scramble`).
- `.work/` holds throwaway output and the build venv; `.tools/` the developer's Tools and downloads. Neither is committed.
