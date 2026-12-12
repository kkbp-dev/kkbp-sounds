"""Character names: the MessagePack the game's lists and cards use, the translations, the folder
names, and (with the installs) the names KK and KKS give."""

from __future__ import annotations

import struct
import subprocess
import zipfile
from pathlib import PurePosixPath

import pytest
from conftest import installed, make_tree

from kkbp_sounds import names
from kkbp_sounds.convert import Job, unique_names
from kkbp_sounds.formats import FORMATS
from kkbp_sounds.run import run
from kkbp_sounds.unity import Clip
from kkbp_sounds.games import detect
from kkbp_sounds.plan import character_folder, make_plan


def pack(v) -> bytes:
    """Just enough of a MessagePack writer for the tests."""
    if isinstance(v, bool) or v is None:
        return {None: b"\xc0", False: b"\xc2", True: b"\xc3"}[v]
    if isinstance(v, int):
        if 0 <= v <= 0x7F:
            return bytes([v])
        if -32 <= v < 0:
            return struct.pack(">b", v)
        return b"\xd2" + struct.pack(">i", v)
    if isinstance(v, str):
        b = v.encode()
        return (bytes([0xA0 | len(b)]) if len(b) < 32 else b"\xd9" + bytes([len(b)])) + b
    if isinstance(v, list):
        return bytes([0x90 | len(v)]) + b"".join(pack(x) for x in v)
    if isinstance(v, dict):
        return bytes([0x80 | len(v)]) + b"".join(pack(k) + pack(x) for k, x in v.items())
    raise TypeError(v)


def test_unpack_a_sample_voice_list():
    table = {"lstKey": ["ID", "Kind", "Name"],
             "dictList": {0: ["0", "0", "セクシー系お姉さま"], 1: ["-1", "0", "long name " * 4]}}
    data, end = names.unpack(pack(table))
    assert data == table and end == len(pack(table))
    assert names.unpack(b"\xd2\xff\xff\xff\xfe")[0] == -2
    with pytest.raises(ValueError):
        names.unpack(b"\xc1")


def test_card_fields():
    card = b"\x89PNG...junk..." + pack({"version": "0.0.5", "lastname": "柊", "firstname": "このみ", "nickname": ""})
    assert names.card_field(card, "lastname") == "柊"
    assert names.card_field(card, "firstname") == "このみ"
    assert names.card_field(card, "nickname") is None
    assert names.card_field(card, "missing") is None


def test_translations_read_only_their_entries(tmp_path):
    en = tmp_path / "BepinEx" / "Translation" / "en"
    (en / "RedirectedResources" / "assets").mkdir(parents=True)
    with zipfile.ZipFile(en / "RedirectedResources" / "assets" / "pack.zip", "w") as z:
        z.writestr("abdata/list/characustom/00/cha_sample_voice_00/translation.txt",
                   "//comment\nセクシー系お姉さま=Sexy\nr:regex=ignored\n")
        z.writestr("abdata/list/other/translation.txt", "セクシー系お姉さま=Wrong\n")
        z.writestr("abdata/studio/info/00/bgm_00/translation.txt", "タイトル=Title Screen\n")
    (en / "Text").mkdir()
    with zipfile.ZipFile(en / "Text" / "text.zip", "w") as z:
        z.writestr("Localizations/Names/Heroines.txt", "柊=Hiiragi\nこのみ = Konomi\n")
        z.writestr("Other.txt", "柊=Wrong\n")
    tl = names.Translations(tmp_path)
    assert tl.personality("セクシー系お姉さま") == "Sexy"
    assert tl.name("柊") == "Hiiragi" and tl.name("このみ") == "Konomi"
    assert tl.music_name("タイトル") == "Title Screen" and tl.personality("タイトル") is None
    (tmp_path / "bare").mkdir()
    assert names.Translations(tmp_path / "bare").name("柊") is None


def test_character_folders(tmp_path):
    assert names.character_id(0) == "c00" and names.character_id(38) == "c38" and names.character_id(-1) == "c-1"
    assert character_folder("c00", {"c00": "Sexy"}) == "c00 (Sexy)"
    assert character_folder("c01", {"c00": "Sexy"}) == "c01"
    assert character_folder("c02", {"c02": 'A/B: "C".'}) == "c02 (A_B_ _C_)"
    root = make_tree(tmp_path, "Koikatu_Data", ["pcm/c00/adv/00.unity3d", "pcm/c01/h/00.unity3d"])
    plan = make_plan(detect(root), names={"c00": "Sexy"})
    assert sorted(f.out for f in plan.folders) == [PurePosixPath("voice/c00 (Sexy)/adv"), PurePosixPath("voice/c01/h")]
    assert make_plan(detect(root), characters={"c00"}, names={"c00": "Sexy"}).folders[0].character == "c00"


@pytest.mark.parametrize("game_id, cid, english", [("KK", "c00", "Sexy"), ("KK", "c-1", "Lina Roberts"),
                                                   ("KKS", "c39", "Island Girl"), ("KKS", "c-13", "Higa Hikari")])
def test_names_from_an_install(game_id, cid, english):
    install = installed(game_id)
    if install is None:
        pytest.skip(f"no {game_id} install")
    found = names.character_names(install)
    assert found.get("c-100") == "Side characters"
    if names.Translations(install.root).personalities:
        assert found[cid] == english
    else:
        assert found[cid]     # the game's own Japanese name
    plan = make_plan(install, {"voice"}, names=found)
    assert {f.character for f in plan.folders} <= set(found) | {None}, "every voice Character is named"


def test_music_titles_name_files():
    clips = [Clip("bgm_00", b"", 2, 1, 0), Clip("bgm_28", b"", 2, 1, 0), Clip("bgm_01", b"", 2, 1, 0)]
    titles = {"bgm_00": "Title Screen", "bgm_01": "Date (Cheerful)/Night?"}
    assert [n for _, n in unique_names(clips, titles)] == \
        ["bgm_00 (Title Screen)", "bgm_28", "bgm_01 (Date (Cheerful)_Night_)"]


def test_kk_music_names_and_files(tools, reader, tmp_path):
    install = installed("KK")
    if install is None:
        pytest.skip("no KK install")
    music = names.music_names(install)
    english = bool(names.Translations(install.root).music)
    assert music["bgm_00"] == ("Title Screen" if english else "タイトル")
    assert len(music) >= 30 and "bgm_28" not in music
    job = Job(install.game, tmp_path, FORMATS["ogg"], "small", tools, music=music)
    assert run(make_plan(install, {"songs"}), job, jobs=2).failures == []
    files = sorted(p.name for p in (tmp_path / "KK" / "songs").iterdir())
    expected = [f"{clip} ({music[clip]}).ogg" for clip in ("AozoraAdventure", "RunningDreamer")]
    assert files == expected
    # Ogg keeps its tags on the audio stream, so read the stream's
    meta = subprocess.run([str(reader), "-v", "error", "-i", str(tmp_path / "KK" / "songs" / expected[1]),
                           "-map_metadata", "0:s:0", "-f", "ffmetadata", "-"],
                          capture_output=True, text=True, check=True).stdout
    assert f"title={music['RunningDreamer']}" in meta.splitlines()
    for other in ("KKS", "SVS"):
        if installed(other):
            assert names.music_names(installed(other)) == {}
