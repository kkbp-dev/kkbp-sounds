# kkbp-sounds

Extracts the music, sound effects and voice lines of a user's own game install and converts them to a common audio format.

## Language

**Game**:
One supported Illusion title, identified by a fixed id: `KK`, `KKS` or `SVS`; the same ids as KKBP.
_Avoid_: title, game name, prefix

**Install**:
A user's own copy of a Game: the folder that holds its `<Name>_Data` folder and `abdata`.
_Avoid_: game path, game dir

**Clip**:
One sound as the game stores it: a Unity AudioClip, whose audio is an FMOD sound bank (FSB5). Known by the game's own name for it, such as `bgm_00` or `com_ev_00_418`.
_Avoid_: sample, track, asset

**Category**:
What a Clip is for, from a small fixed set: background music (`bgm`), system and UI sounds (`system`), sound effects (`se`), songs (`songs`) and voice lines (`voice`). Each Game says which of its sound folders hold which Category.
_Avoid_: type, kind, group

**Folder**:
One game folder of bundles, such as `pcm/c00/adv`, read as one: a later bundle in it replaces any Clip of an earlier one with the same name, as the game does. The unit a run works on.
_Avoid_: directory, bundle group, batch

**Character**:
The first folder under a Game's voice data, such as `c00`, `c-1` or SVS's `titlecall`: a personality (`c00` and up), one of the story's own characters (`c-1` and down), or a group such as the side characters (`c-100`). The voice lines can be limited to some Characters.
_Avoid_: voice id, chara

**Character Name**:
What the install calls a Character: a personality's name (Sexy) or a story character's (Lina Roberts), in English when the install has HF Patch's translations. Shown and used in folder names as `c00 (Sexy)`.
_Avoid_: label, title, display name

**Music Name**:
What the install calls a music Clip, from CharaStudio's BGM lists: `bgm_00` is Title Screen. KK only. Used in the file name as `bgm_00 (Title Screen)` and as the title tag.
_Avoid_: track title, song name

**Format**:
The audio format a run writes: Ogg Vorbis, Opus, MP3, AAC, FLAC or WAV.
_Avoid_: codec, container, output type

**Quality**:
How much a lossy Format keeps: `small`, `standard` or `high`. Lossless Formats have none.
_Avoid_: bitrate, preset, level

**Plan**:
The Folders a run will read and where their Clips go, worked out from the file tree without opening a bundle.
_Avoid_: job list, queue, manifest

**Tools**:
The two programs the app runs: vgmstream-cli, which decodes a Clip's FSB5 audio, and ffmpeg, which encodes it to the Format. Shipped with the app, pinned in `tools/fetch_tools.py`.
_Avoid_: binaries, dependencies, codecs
