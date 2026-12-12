"""The window, offscreen: it finds a game, lists its Characters and enables Extract."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from kkbp_sounds.gui import Window  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_window_finds_the_game(app, install, tools, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    settings.setValue("game", str(install.root))
    settings.setValue("output", str(tmp_path / "out"))
    w = Window(settings)
    assert install.game.title in w.game_status.text()
    assert w.char_list.count() == len(w.plan_all.characters()) > 0
    assert w.start_btn.isEnabled()
    assert w.status.text() == "Ready: press Extract."
    w.out_edit.setText("")
    assert w.status.text() == "Pick an output folder."
    w.out_edit.setText(str(tmp_path / "out"))
    w._check_characters(False)
    for box in w.cat_boxes.values():
        box.setChecked(False)
    assert not w.start_btn.isEnabled()
    assert w.status.text() == "Pick something to extract."
    w.close()


def test_window_without_a_game(app, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    w = Window(settings)
    w.game_edit.setText(str(tmp_path))
    w._game_changed()
    assert "not a game folder" in w.game_status.text()
    assert not w.start_btn.isEnabled()
    assert w.status.text() == "Pick your game folder to start."
    w.close()
