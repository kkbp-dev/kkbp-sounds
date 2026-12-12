# kkbp-sounds

Turn the sounds of your own KK, KKS or SVS install into ordinary audio files:

- the background music, the system and UI sounds, the sound effects and the songs;
- every character's voice lines, all of them or only the characters you pick;
- as Ogg Vorbis, Opus, MP3, AAC (.m4a), FLAC or WAV, with a choice of quality for the lossy formats.

It runs on Windows, Mac and Linux, as a small window or from the command line. It reads the game's files directly, so the game never has to start, and it ships no game content: every file it writes comes from your own install. It is a sister project of [KKBP](https://github.com/kkbp-dev/kkbp).

![The kkbp-sounds window, set to extract KK's background music and five personalities' voice lines as Ogg Vorbis](docs/window.png)

*The window, ready to extract KK's background music and the voice lines of five personalities.*

**Status:** v0.1 is tested on Linux with KK, KKS and SVS. The Windows and macOS builds are made the same way and checked by CI, but haven't been tried by hand yet.

## Using it

Download the zip for your platform from the releases page and unzip it anywhere.

- **Windows:** run `kkbp-sounds\kkbp-sounds.exe`. Windows may warn that the app is from an unknown publisher; choose *More info*, then *Run anyway*.
- **macOS:** move `kkbp-sounds.app` to Applications. The app isn't signed, so the first time, right-click it and choose *Open*. If macOS still refuses, run `xattr -dr com.apple.quarantine /Applications/kkbp-sounds.app` once in Terminal.
- **Linux:** run `kkbp-sounds/kkbp-sounds`.

In the window, pick your game folder (the one that holds `abdata`) and an output folder, choose a format and what to extract, and press **Extract**. Files go to `<output>/<KK|KKS|SVS>/`, in the game's own folders and under the game's own clip names:

```
KK/bgm/bgm_00 (Title Screen).ogg
KK/system/se_07_button_A.ogg
KK/se/map/env/…
KK/songs/RunningDreamer (Running Dreamer).ogg
KK/voice/c00 (Sexy)/adv/com_ev_00_418.ogg
KK/voice/c-1 (Lina Roberts)/adv/teach_-1_077.ogg
```

KK's music is named after CharaStudio's name for each track (30 of its 38); KKS's and SVS's music keeps its clip names, since neither game names its tracks. Voice lines go in a folder per character, named after the personality or, for the story's own characters, the person. The names come from your install: in English when it has HF Patch's translations, in Japanese otherwise. SVS's voice folders keep their bare ids (`c000`…) for now.

Each file's title tag is the track's name where it has one and the clip name otherwise, and its album tag is the game and the category. Music plays once through, without the game's looping; tick *Keep the game's loop points* to have it loop twice and fade out instead. A run that stops, or is stopped, picks up where it left off: a file that exists is finished and is skipped. Each run adds to `kkbp-sounds.log` in the output folder.

Everything at once takes a while: all of KK is about 192,000 files from 11 GB of game data, which took 16 minutes on an 8-thread Linux desktop and came to 9.4 GB as standard-quality Ogg Vorbis. Extracting only some characters' voices is much quicker.

### The command line

The same download has `kkbp-sounds-cli` (in `kkbp-sounds.app/Contents/MacOS/` on macOS):

```
kkbp-sounds-cli list "<game folder>"
kkbp-sounds-cli extract "<game folder>" "<output folder>" --format mp3 --quality high
kkbp-sounds-cli extract "<game folder>" "<output folder>" --categories voice --characters c00,c01
```

`kkbp-sounds-cli extract --help` lists every option, including `--ffmpeg` to use your own ffmpeg.

## Developing

See [CLAUDE.md](CLAUDE.md) for how the code is laid out, the rules it follows and the commands, and [CONTEXT.md](CONTEXT.md) for the glossary.

Licensed under the MIT License; see [LICENSE](LICENSE) and [NOTICE](NOTICE). The release builds also ship vgmstream and ffmpeg as separate programs, under their own licenses (see NOTICE).
