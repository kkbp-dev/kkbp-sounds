"""Tests that need no game install and no tools."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest
from conftest import make_tree

from kkbp_sounds import convert
from kkbp_sounds.formats import FORMATS, QUALITIES
from kkbp_sounds.games import NotAnInstall, detect
from kkbp_sounds.plan import make_plan
from kkbp_sounds.unity import Clip


def test_every_lossy_format_has_every_quality():
    for f in FORMATS.values():
        if f.lossless:
            assert f.encode_args("anything") == ["-c:a", f.codec]
        else:
            assert set(f.quality) == set(QUALITIES)
            for q in QUALITIES:
                assert f.encode_args(q)[:2] == ["-c:a", f.codec]
    with pytest.raises(ValueError):
        FORMATS["mp3"].encode_args("best")


def test_detect(tmp_path):
    kk = make_tree(tmp_path / "kk", "Koikatu_Data", [])
    assert detect(kk).game.id == "KK"
    svs = make_tree(tmp_path / "svs", "SamabakeScramble_Data", [])
    assert detect(svs).game.id == "SVS"
    (tmp_path / "nosound" / "KoikatsuSunshine_Data").mkdir(parents=True)
    with pytest.raises(NotAnInstall, match="no abdata/sound/data"):
        detect(tmp_path / "nosound")
    with pytest.raises(NotAnInstall, match="not a game folder"):
        detect(tmp_path)
    with pytest.raises(NotAnInstall, match="not a folder"):
        detect(tmp_path / "missing")


def test_plan_groups_folders_and_orders_bundles(tmp_path):
    root = make_tree(tmp_path, "Koikatu_Data", [
        "bgm/bgm_00.unity3d", "bgm/bgm_00.resource", "bgm/bgm_01.unity3d",
        "systemse/00.unity3d", "systemse/titlecall/20.unity3d", "systemse/titlecall/00.unity3d",
        "systemse/titlecall/100.unity3d", "pcm/c00/adv/20.unity3d", "pcm/c00/adv/00.unity3d",
        "pcm/c-1/h/00.unity3d", "mixer/00.unity3d", "setting/x.unity3d"])
    plan = make_plan(detect(root))
    outs = {f.out: f for f in plan.folders}
    assert set(outs) == {PurePosixPath(p) for p in
                         ("bgm", "system", "system/titlecall", "voice/c00/adv", "voice/c-1/h")}
    assert [b.name for b in outs[PurePosixPath("system/titlecall")].bundles] == \
        ["00.unity3d", "20.unity3d", "100.unity3d"]
    assert outs[PurePosixPath("bgm")].size == 30          # two bundles and one .resource
    assert outs[PurePosixPath("voice/c00/adv")].character == "c00"
    assert plan.characters() == ["c00", "c-1"]

    only = make_plan(detect(root), {"voice"}, {"c-1"})
    assert [f.out for f in only.folders] == [PurePosixPath("voice/c-1/h")]
    with pytest.raises(ValueError, match="unknown categories"):
        make_plan(detect(root), {"music"})


def test_svs_ambient_goes_under_se(tmp_path):
    root = make_tree(tmp_path, "SamabakeScramble_Data", ["env/00.unity3d", "se/00.unity3d"])
    assert sorted(str(f.out) for f in make_plan(detect(root)).folders) == ["se", "se/env"]


def test_safe_and_unique_names():
    assert convert.safe_name('a:b/c?') == "a_b_c_"
    assert convert.safe_name("con") == "_con"
    assert convert.safe_name("name. ") == "name"
    clips = [Clip(n, b"", 1, 1, 0) for n in ("Voice", "voice", "VOICE", "other")]
    assert [n for _, n in convert.unique_names(clips)] == ["Voice", "voice~2", "VOICE~3", "other"]


def test_a_later_bundle_replaces_a_clip(monkeypatch):
    contents = {"00": [Clip("a", b"old", 1, 1, 0), Clip("b", b"b", 1, 1, 0)],
                "20": [Clip("a", b"new", 1, 1, 0)]}
    monkeypatch.setattr(convert, "read_clips", lambda p: contents[p.stem])
    clips, errors = convert.merged_clips((Path("00.unity3d"), Path("20.unity3d")))
    assert {c.name: c.data for c in clips} == {"a": b"new", "b": b"b"}
    assert errors == []
