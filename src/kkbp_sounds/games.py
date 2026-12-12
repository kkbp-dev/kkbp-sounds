"""What each Game's sound data looks like: how to recognise an install, and which folders under
`abdata/sound/data` hold which Category. Game differences live here as data, nowhere else.

Imports only the standard library.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

SOUND_DATA = Path("abdata", "sound", "data")

# The Categories, in the order the app shows them: id -> label.
CATEGORIES: dict[str, str] = {
    "bgm": "Background music",
    "system": "System and UI sounds",
    "se": "Sound effects",
    "songs": "Songs",
    "voice": "Voice lines",
}


@dataclass(frozen=True)
class Source:
    """One top-level folder of a Game's sound data and where its clips go."""
    folder: str          # under abdata/sound/data
    category: str        # a key of CATEGORIES
    prefix: str = ""     # a subfolder of the Category the clips go under, if any


# The folders every Game shares. A folder not listed (mixer, setting) holds no clips worth exporting.
_COMMON = (
    Source("bgm", "bgm"),
    Source("systemse", "system"),
    Source("se", "se"),
    Source("song", "songs"),
    Source("pcm", "voice"),
)


@dataclass(frozen=True)
class Game:
    id: str                  # KK, KKS or SVS: the same ids as KKBP
    title: str
    data_folder: str         # the player's <Name>_Data folder, which marks an install
    sources: tuple[Source, ...] = field(default=_COMMON)
    # Whether names.py can name the Characters from the game's sample-voice lists and character
    # cards (KK and KKS; SVS keeps them in another form, not read yet).
    named_characters: bool = False
    # Whether CharaStudio's BGM lists name the music (KK; KKS's say only "BGM 01"..., one off from
    # its files, and SVS has none).
    named_music: bool = False
    # Names for voice Characters the game names nowhere (see names.py), by Character id.
    voice_labels: dict[str, str] = field(default_factory=dict, hash=False, compare=False)


# c-100 holds the voices of the story's unnamed side characters (clips such as op_sub_00_0006).
_SIDE = {"c-100": "Side characters"}

KK = Game("KK", "Koikatsu", "Koikatu_Data", named_characters=True, named_music=True, voice_labels=_SIDE)
KKS = Game("KKS", "Koikatsu Sunshine", "KoikatsuSunshine_Data", named_characters=True, voice_labels=_SIDE)
SVS = Game("SVS", "Summer Vacation Scramble", "SamabakeScramble_Data",
           _COMMON + (Source("env", "se", "env"),))

GAMES = (KK, KKS, SVS)


@dataclass(frozen=True)
class Install:
    game: Game
    root: Path

    @property
    def sound_data(self) -> Path:
        return self.root / SOUND_DATA


class NotAnInstall(ValueError):
    pass


def detect(folder: str | Path) -> Install:
    """The Install in `folder`, which is the game's own folder (the one holding abdata)."""
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise NotAnInstall(f"{root} is not a folder")
    for game in GAMES:
        if (root / game.data_folder).is_dir():
            if not (root / SOUND_DATA).is_dir():
                raise NotAnInstall(f"{root} looks like {game.title}, but has no {SOUND_DATA.as_posix()} folder")
            return Install(game, root)
    names = ", ".join(g.title for g in GAMES)
    raise NotAnInstall(f"{root} is not a game folder of {names} (pick the folder that holds abdata)")
