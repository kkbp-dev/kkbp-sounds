"""Names for the Characters and the music, read from the user's own install: each personality's name
from the game's sample-voice lists, each story character's name from their character card, each
music track's from CharaStudio's BGM lists, and the English for all of them from the HF Patch
translations (BepInEx/Translation/en) when the install has them. Without
them the names stay in Japanese, as the game has them. A Character the game names nowhere keeps its
bare id.

Reads bundles through unity.py; the rest is the standard library.
"""

from __future__ import annotations

import re
import struct
import zipfile
from pathlib import Path

from .games import Install
from .unity import BundleError, read_list_rows, read_text_assets

PERSONALITY_LISTS = Path("abdata", "list", "characustom")
FIXED_CHARACTERS = Path("abdata", "action", "fixchara")
SAMPLE_VOICE = "cha_sample_voice"
STUDIO_INFO = Path("abdata", "studio", "info")
BGM_LIST = "BGM_"


def character_names(install: Install) -> dict[str, str]:
    """Character id (c00, c-1...) -> its name, in English where the translations have it."""
    out = dict(install.game.voice_labels)
    if not install.game.named_characters:
        return out
    personalities = _personalities(install.root)
    people = _fixed_characters(install.root)
    if not personalities and not people:
        return out
    tl = Translations(install.root)
    for cid, name in personalities.items():
        out[cid] = tl.personality(name) or name
    for cid, (last, first) in people.items():
        out[cid] = " ".join(tl.name(part) or part for part in (last, first) if part)
    return out


def music_names(install: Install) -> dict[str, str]:
    """Music clip name (bgm_00, AozoraAdventure...) -> its name, in English where the translations
    have it. Only for a Game whose BGM lists name its tracks (Game.named_music)."""
    if not install.game.named_music:
        return {}
    found = {}
    folder = install.root / STUDIO_INFO
    for bundle in sorted(folder.glob("*.unity3d")) if folder.is_dir() else ():
        try:
            rows = read_list_rows(bundle, BGM_LIST)
        except BundleError:
            continue
        for row in rows:
            # number, name, bundle path, clip name; the header row's number isn't a number
            if len(row) >= 4 and row[0].lstrip("-").isdigit() and row[1] and row[3]:
                found[row[3]] = row[1]
    if not found:
        return {}
    tl = Translations(install.root)
    return {clip: tl.music_name(name) or name for clip, name in found.items()}


# --- the game's own data -------------------------------------------------------------------------

def _personalities(root: Path) -> dict[str, str]:
    out = {}
    folder = root / PERSONALITY_LISTS
    if not folder.is_dir():
        return out
    for bundle in sorted(folder.glob("*.unity3d")):
        try:
            assets = read_text_assets(bundle, SAMPLE_VOICE)
        except BundleError:
            continue
        for data in assets.values():
            try:
                table, _ = unpack(data)
                keys = table["lstKey"]
                for row in table["dictList"].values():
                    r = dict(zip(keys, row))
                    out[character_id(int(r["ID"]))] = str(r["Name"])
            except (ValueError, KeyError, TypeError, IndexError, struct.error):
                continue
    return out


def _fixed_characters(root: Path) -> dict[str, tuple[str, str]]:
    out = {}
    folder = root / FIXED_CHARACTERS
    if not folder.is_dir():
        return out
    for bundle in sorted(folder.glob("*.unity3d")):
        try:
            assets = read_text_assets(bundle, "c")
        except BundleError:
            continue
        for name, card in assets.items():
            if re.fullmatch(r"c-?\d+", name):
                last, first = card_field(card, "lastname"), card_field(card, "firstname")
                if last or first:
                    out[name] = (last or "", first or "")
    return out


def character_id(number: int) -> str:
    """The voice folder of a personality or character number: 0 -> c00, -1 -> c-1."""
    return f"c{number:02d}" if number >= 0 else f"c{number}"


def card_field(card: bytes, key: str) -> str | None:
    """A string field of a character card's Parameter block, found by its MessagePack key."""
    k = key.encode()
    i = card.find(bytes([0xA0 | len(k)]) + k)
    if i < 0:
        return None
    try:
        value, _ = unpack(card, i + 1 + len(k))
    except (ValueError, IndexError, struct.error):
        return None
    return value if isinstance(value, str) and value else None


# --- the HF Patch translations -------------------------------------------------------------------

class Translations:
    """The few entries of an install's English translations that name personalities and people.
    Reads only the files that hold them; an install without translations gives nothing."""

    def __init__(self, root: Path):
        self.personalities: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.music: dict[str, str] = {}
        en = _translation_folder(root)
        if en is None:
            return
        for path, read in _text_files(en):
            low = path.lower()
            if SAMPLE_VOICE in low and low.endswith("translation.txt"):
                _parse(read(), self.personalities)
            elif "/studio/info/" in low and "/bgm_" in low and low.endswith("translation.txt"):
                _parse(read(), self.music)
            elif "/names" in low or low.startswith("names"):
                _parse(read(), self.names)

    def personality(self, japanese: str) -> str | None:
        return self.personalities.get(japanese)

    def name(self, japanese: str) -> str | None:
        return self.names.get(japanese)

    def music_name(self, japanese: str) -> str | None:
        return self.music.get(japanese)


def _translation_folder(root: Path) -> Path | None:
    for child in root.iterdir():
        if child.is_dir() and child.name.lower() == "bepinex":
            en = child / "Translation" / "en"
            return en if en.is_dir() else None
    return None


def _text_files(en: Path):
    """(path inside the translations, a function that reads it) for every .txt, in zips or loose."""
    for p in sorted(en.rglob("*")):
        if p.suffix.lower() == ".zip":
            try:
                z = zipfile.ZipFile(p)
            except (zipfile.BadZipFile, OSError):
                continue
            for n in z.namelist():
                if n.lower().endswith(".txt"):
                    yield n, (lambda z=z, n=n: z.read(n))
        elif p.suffix.lower() == ".txt" and p.is_file():
            yield p.relative_to(en).as_posix(), p.read_bytes


def _parse(data: bytes, into: dict[str, str]) -> None:
    for line in data.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line or line.startswith(("//", "r:", "sr:")) or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key and value:
            into.setdefault(key, value)


# --- MessagePack, as far as the game's lists and cards use it ------------------------------------

def unpack(b: bytes, i: int = 0):
    """One MessagePack value at b[i:], and the index after it."""
    t = b[i]
    if t <= 0x7F:
        return t, i + 1
    if t >= 0xE0:
        return t - 0x100, i + 1
    if 0x80 <= t <= 0x8F:
        return _map(b, i + 1, t & 0x0F)
    if 0x90 <= t <= 0x9F:
        return _array(b, i + 1, t & 0x0F)
    if 0xA0 <= t <= 0xBF:
        return _str(b, i + 1, t & 0x1F)
    fixed = {0xC0: None, 0xC2: False, 0xC3: True}
    if t in fixed:
        return fixed[t], i + 1
    ints = {0xCC: ">B", 0xCD: ">H", 0xCE: ">I", 0xCF: ">Q", 0xD0: ">b", 0xD1: ">h", 0xD2: ">i", 0xD3: ">q",
            0xCA: ">f", 0xCB: ">d"}
    if t in ints:
        size = struct.calcsize(ints[t])
        return struct.unpack(ints[t], b[i + 1:i + 1 + size])[0], i + 1 + size
    lengths = {0xD9: ">B", 0xDA: ">H", 0xDB: ">I", 0xC4: ">B", 0xC5: ">H", 0xC6: ">I",
               0xDC: ">H", 0xDD: ">I", 0xDE: ">H", 0xDF: ">I"}
    if t in lengths:
        size = struct.calcsize(lengths[t])
        n = struct.unpack(lengths[t], b[i + 1:i + 1 + size])[0]
        start = i + 1 + size
        if t in (0xD9, 0xDA, 0xDB):
            return _str(b, start, n)
        if t in (0xC4, 0xC5, 0xC6):
            return bytes(b[start:start + n]), start + n
        if t in (0xDC, 0xDD):
            return _array(b, start, n)
        return _map(b, start, n)
    raise ValueError(f"unsupported MessagePack type 0x{t:02x}")


def _str(b: bytes, i: int, n: int):
    if i + n > len(b):
        raise ValueError("truncated string")
    return b[i:i + n].decode("utf-8", "replace"), i + n


def _array(b: bytes, i: int, n: int):
    out = []
    for _ in range(n):
        v, i = unpack(b, i)
        out.append(v)
    return out, i


def _map(b: bytes, i: int, n: int):
    out = {}
    for _ in range(n):
        k, i = unpack(b, i)
        v, i = unpack(b, i)
        out[k] = v
    return out, i
