# kkbp-sounds

Turn the sounds of your own KK, KKS or SVS install into ordinary audio files:

- Every character's voice lines
- Background music and songs
- Sound effects
- System and UI sounds
- Convert to Ogg Vorbis, Opus, MP3, AAC (.m4a), FLAC or WAV

It reads the game files directly, so the game never has to start, and it ships no game content. Every file it writes comes from your own install. 

![The kkbp-sounds window, set to extract KK's background music and five personalities' voice lines as Ogg Vorbis](docs/window.png)

**Status:** v0.1 is tested on Linux with KK, KKS and SVS. The Windows and macOS builds are made the same way and checked by CI, but haven't been tried by hand yet.

## Using it

[Download the zip for your platform from the releases page](https://github.com/kkbp-dev/kkbp-sounds/releases) and unzip it anywhere.

- **Windows:** run `kkbp-sounds\kkbp-sounds.exe`.
  - Windows may warn that the app is from an unknown publisher; choose *More info*, then *Run anyway*.
- **macOS:** move `kkbp-sounds.app` to Applications. The app isn't signed, so the first time, right-click it and choose *Open*.
  - If macOS still refuses, run `xattr -dr com.apple.quarantine /Applications/kkbp-sounds.app` once in Terminal.
- **Linux:** run `kkbp-sounds/kkbp-sounds`.

In the window, pick your game folder (the one that holds `Game.exe`) and an output folder. Choose a format, choose what sound files you want, then press the **Extract** button. Files go to `<output>/<KK|KKS|SVS>/` with the following naming scheme:

```
KK/bgm/bgm_00 (Title Screen).ogg
KK/system/se_07_button_A.ogg
KK/se/map/env/…
KK/songs/RunningDreamer (Running Dreamer).ogg
KK/voice/c02 (Snobby)/adv/com_ev_00_418.ogg
```

A run that is interrupted will pick up where it left off. Files that already exist are skipped. Each run adds to `kkbp-sounds.log` in the output folder.
Everything at once takes a while: all of KK is about 192,000 files from 11 GB of game data, which took 16 minutes on an 8-thread Linux desktop and came to 9.4 GB as standard-quality Ogg Vorbis. Extracting only a few character voice lines is much quicker.

Music plays once through, without the game's looping; tick *Keep the game's loop points* to have it loop twice and fade out instead. 

### The command line

The same download has `kkbp-sounds-cli` (in `kkbp-sounds.app/Contents/MacOS/` on macOS):

```
kkbp-sounds-cli list "<game folder>"
kkbp-sounds-cli extract "<game folder>" "<output folder>" --format mp3 --quality high
kkbp-sounds-cli extract "<game folder>" "<output folder>" --categories voice --characters c00,c01
```

`kkbp-sounds-cli extract --help` lists every option, including `--ffmpeg` to use your own ffmpeg instead of the bundled one.
