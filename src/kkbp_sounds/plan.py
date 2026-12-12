"""What a run will do, worked out from the file tree alone, without opening a bundle: the Folders to
read, grouped by Category, and where their clips go.

A Folder is one game folder of bundles (such as pcm/c00/adv, holding 00.unity3d and 20.unity3d). The
bundles of one Folder are read together, because a later bundle replaces any clip of an earlier
one with the same name, as the game itself does.

Imports only the standard library.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .games import CATEGORIES, Install

BUNDLE_SUFFIX = ".unity3d"
VOICE = "voice"


@dataclass(frozen=True)
class Folder:
    source: Path                     # the game folder holding the bundles
    bundles: tuple[Path, ...]        # in the order the game loads them: later ones win
    category: str
    out: PurePosixPath               # where its clips go, under <output>/<Game id>/
    size: int                        # bytes of bundles and their .resource files, for progress
    character: str | None = None     # a voice Folder's Character, such as c00


@dataclass
class Plan:
    install: Install
    folders: list[Folder] = field(default_factory=list)

    @property
    def size(self) -> int:
        return sum(f.size for f in self.folders)

    def characters(self) -> list[str]:
        return sorted({f.character for f in self.folders if f.character}, key=character_sort_key)

    def counts(self) -> dict[str, int]:
        """Folders per Category, for every Category this Install has."""
        out: dict[str, int] = {}
        for f in self.folders:
            out[f.category] = out.get(f.category, 0) + 1
        return out


def character_sort_key(name: str):
    m = re.fullmatch(r"c(-?)(\d+)", name)
    if not m:
        return (2, 0, name)
    return (1 if m.group(1) else 0, int(m.group(2)), name)


def bundle_sort_key(path: Path):
    """Numbered bundles in number order (00, 20, 50...), anything else after them by name."""
    m = re.fullmatch(r"(\d+)", path.stem)
    return (0, int(m.group(1)), path.name) if m else (1, 0, path.name)


def make_plan(install: Install, categories: set[str] | None = None,
              characters: set[str] | None = None, names: dict[str, str] | None = None) -> Plan:
    """The Folders to read. `categories` limits the Categories (all if None); `characters` limits the
    voice Folders to those Characters by id (all if None). `names` (from names.py) names each
    Character's output folder, such as `c00 (Sexy)`; without it the folder is the bare id."""
    unknown = (categories or set()) - set(CATEGORIES)
    if unknown:
        raise ValueError(f"unknown categories: {', '.join(sorted(unknown))}")
    plan = Plan(install)
    data = install.sound_data
    for src in install.game.sources:
        if categories is not None and src.category not in categories:
            continue
        top = data / src.folder
        if not top.is_dir():
            continue
        by_dir: dict[Path, list[Path]] = {}
        for bundle in top.rglob("*" + BUNDLE_SUFFIX):
            by_dir.setdefault(bundle.parent, []).append(bundle)
        for folder in sorted(by_dir):
            rel = PurePosixPath(*folder.relative_to(top).parts)
            character = None
            if src.category == VOICE:
                character = rel.parts[0] if rel.parts else None
                if characters is not None and character not in characters:
                    continue
            bundles = tuple(sorted(by_dir[folder], key=bundle_sort_key))
            if character and names and names.get(character):
                rel = PurePosixPath(character_folder(character, names), *rel.parts[1:])
            out = PurePosixPath(src.category, src.prefix, rel) if src.prefix else PurePosixPath(src.category, rel)
            plan.folders.append(Folder(folder, bundles, src.category, out, _size(bundles), character))
    return plan


def character_folder(cid: str, names: dict[str, str]) -> str:
    """A Character's output folder: `c00 (Sexy)`, safe on every platform, or the bare id."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", names.get(cid, "")).strip(" .")
    return f"{cid} ({name})" if name else cid


def _size(bundles: tuple[Path, ...]) -> int:
    total = 0
    for b in bundles:
        total += b.stat().st_size
        res = b.with_suffix(".resource")
        if res.is_file():
            total += res.stat().st_size
    return total
