"""Reads the AudioClips of one game bundle with UnityPy. The only module that imports UnityPy.

Each clip's audio is the FMOD sound bank (FSB5) the game stores, untouched: in a `.resource` file
beside the bundle (KK) or inside the bundle itself (KKS, SVS).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import UnityPy
from UnityPy.helpers.ResourceReader import get_resource_data


@dataclass(frozen=True)
class Clip:
    name: str
    data: bytes          # an FSB5 sound bank
    channels: int
    frequency: int
    length: float        # seconds, as the game records it


class BundleError(RuntimeError):
    pass


def read_clips(bundle: Path) -> list[Clip]:
    try:
        env = UnityPy.load(str(bundle))
    except Exception as e:  # UnityPy raises many kinds; any of them means the bundle can't be read
        raise BundleError(f"can't open {bundle.name}: {e}") from e
    clips = []
    for obj in env.objects:
        if obj.type.name != "AudioClip":
            continue
        clip = obj.read()
        data = _audio_data(clip, obj)
        if data:
            clips.append(Clip(clip.m_Name, data, clip.m_Channels or 0, clip.m_Frequency or 0, clip.m_Length or 0.0))
    return clips


def read_text_assets(bundle: Path, prefix: str = "") -> dict[str, bytes]:
    """The raw bytes of a bundle's TextAssets whose names start with `prefix`, by name."""
    try:
        env = UnityPy.load(str(bundle))
    except Exception as e:
        raise BundleError(f"can't open {bundle.name}: {e}") from e
    out = {}
    for obj in env.objects:
        if obj.type.name != "TextAsset" or not obj.peek_name().startswith(prefix):
            continue
        script = obj.read().m_Script
        # UnityPy gives text as str with the original bytes kept as surrogates.
        out[obj.peek_name()] = script.encode("utf-8", "surrogateescape") if isinstance(script, str) else bytes(script)
    return out


def read_list_rows(bundle: Path, prefix: str) -> list[list[str]]:
    """The rows of a bundle's list MonoBehaviours (the games' ExcelData: a `list` of rows, each a
    `list` of strings) whose names start with `prefix`, header rows included."""
    try:
        env = UnityPy.load(str(bundle))
    except Exception as e:
        raise BundleError(f"can't open {bundle.name}: {e}") from e
    rows = []
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        try:
            if not (obj.peek_name() or "").startswith(prefix):
                continue
            tree = obj.read_typetree()
        except Exception:   # a MonoBehaviour UnityPy can't read is not one of these lists
            continue
        for row in tree.get("list", []):
            if isinstance(row, dict) and isinstance(row.get("list"), list):
                rows.append([str(v) for v in row["list"]])
    return rows


def _audio_data(clip, obj) -> bytes:
    res = getattr(clip, "m_Resource", None)
    if res is not None and res.m_Size:
        try:
            return bytes(get_resource_data(res.m_Source, obj.assets_file, res.m_Offset, res.m_Size))
        except Exception as e:
            raise BundleError(f"{clip.m_Name}: can't read its audio from {res.m_Source}: {e}") from e
    data = getattr(clip, "m_AudioData", None)
    return bytes(data) if data else b""
