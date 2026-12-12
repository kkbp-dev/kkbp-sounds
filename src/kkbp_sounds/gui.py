"""The window (Qt, through PySide6): pick the game folder and the output folder, choose a Format and
what to extract, and run, with progress and a Stop button. It drives the same Plan and run as the
command line."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from . import __version__
from .convert import Job
from .formats import DEFAULT_FORMAT, DEFAULT_QUALITY, FORMATS, QUALITIES
from .games import CATEGORIES, NotAnInstall, detect
from .memory import human_size
from .names import character_names, music_names
from .plan import VOICE, Plan, character_folder, make_plan
from .run import Progress, Summary, default_jobs, run
from .tools import ToolMissing, Tools, locate, missing_encoders


class Worker(QObject):
    progress = Signal(object)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, plan: Plan, job: Job, jobs: int):
        super().__init__()
        self.plan, self.job, self.jobs = plan, job, jobs

    def work(self) -> None:
        try:
            summary = run(self.plan, self.job, jobs=self.jobs, on_progress=self.progress.emit)
        except Exception as e:   # shown to the user; the log has the rest
            self.failed.emit(f"{type(e).__name__}: {e}")
            return
        self.finished.emit(summary)


class Window(QMainWindow):
    def __init__(self, settings: QSettings | None = None):
        super().__init__()
        self.settings = settings or QSettings("kkbp-dev", "kkbp-sounds")
        self.setWindowTitle(f"kkbp-sounds {__version__}")
        self.install = None
        self.plan_all: Plan | None = None
        self.tools: Tools | None = None
        self.thread: QThread | None = None
        self.worker: Worker | None = None
        self._build()
        self._restore()

    # --- layout ----------------------------------------------------------------------------------

    def _build(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)

        folders = QGroupBox("Folders")
        grid = QGridLayout(folders)
        self.game_edit = QLineEdit()
        self.game_edit.setPlaceholderText("The game's folder, the one holding abdata")
        self.game_edit.editingFinished.connect(self._game_changed)
        game_btn = QPushButton("Browse…")
        game_btn.clicked.connect(self._pick_game)
        self.game_status = QLabel(" ")
        self.game_status.setWordWrap(True)
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("Where the files go: <folder>/KK, KKS or SVS/…")
        self.out_edit.textChanged.connect(self._update_start)
        out_btn = QPushButton("Browse…")
        out_btn.clicked.connect(self._pick_output)
        grid.addWidget(QLabel("Game folder"), 0, 0)
        grid.addWidget(self.game_edit, 0, 1)
        grid.addWidget(game_btn, 0, 2)
        grid.addWidget(self.game_status, 1, 1, 1, 2)
        grid.addWidget(QLabel("Output folder"), 2, 0)
        grid.addWidget(self.out_edit, 2, 1)
        grid.addWidget(out_btn, 2, 2)
        root.addWidget(folders)

        middle = QHBoxLayout()
        what = QGroupBox("What to extract")
        what_layout = QVBoxLayout(what)
        self.cat_boxes: dict[str, QCheckBox] = {}
        for cat, label in CATEGORIES.items():
            box = QCheckBox(label)
            box.setChecked(True)
            box.toggled.connect(self._selection_changed)
            self.cat_boxes[cat] = box
            what_layout.addWidget(box)
        chars_row = QHBoxLayout()
        chars_row.addWidget(QLabel("Voice lines of:"))
        all_btn, none_btn = QPushButton("All"), QPushButton("None")
        all_btn.clicked.connect(lambda: self._check_characters(True))
        none_btn.clicked.connect(lambda: self._check_characters(False))
        chars_row.addStretch(1)
        chars_row.addWidget(all_btn)
        chars_row.addWidget(none_btn)
        what_layout.addLayout(chars_row)
        self.char_list = QListWidget()
        self.char_list.setMinimumHeight(120)
        self.char_list.itemChanged.connect(self._selection_changed)
        what_layout.addWidget(self.char_list)
        self.selection_label = QLabel(" ")
        what_layout.addWidget(self.selection_label)
        middle.addWidget(what, 1)

        how = QGroupBox("Format")
        form = QFormLayout(how)
        self.format_combo = QComboBox()
        for f in FORMATS.values():
            self.format_combo.addItem(f.label, f.id)
        self.format_combo.currentIndexChanged.connect(self._format_changed)
        self.quality_combo = QComboBox()
        for q in QUALITIES:
            self.quality_combo.addItem(q.capitalize(), q)
        self.quality_note = QLabel(" ")
        self.quality_note.setWordWrap(True)
        self.loop_box = QCheckBox("Keep the game's loop points")
        self.loop_box.setToolTip("Off: each clip plays once. On: music loops twice and fades out, "
                                 "as vgmstream plays it.")
        self.jobs_spin = QSpinBox()
        self.jobs_spin.setRange(1, 32)
        self.jobs_spin.setValue(default_jobs())
        self.jobs_spin.setToolTip("Folders worked on at once")
        self.tools_label = QLabel(" ")
        self.tools_label.setWordWrap(True)
        self.tools_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        ffmpeg_btn = QPushButton("Use another ffmpeg…")
        ffmpeg_btn.clicked.connect(self._pick_ffmpeg)
        form.addRow("Format", self.format_combo)
        form.addRow("Quality", self.quality_combo)
        form.addRow("", self.quality_note)
        form.addRow("", self.loop_box)
        form.addRow("At once", self.jobs_spin)
        form.addRow("Tools", self.tools_label)
        form.addRow("", ffmpeg_btn)
        middle.addWidget(how, 1)
        root.addLayout(middle)

        run_row = QHBoxLayout()
        self.start_btn = QPushButton("Extract")
        self.start_btn.setDefault(True)
        self.start_btn.clicked.connect(self._start)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop)
        self.open_btn = QPushButton("Open output folder")
        self.open_btn.clicked.connect(self._open_output)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        run_row.addWidget(self.start_btn)
        run_row.addWidget(self.stop_btn)
        run_row.addWidget(self.progress_bar, 1)
        run_row.addWidget(self.open_btn)
        root.addLayout(run_row)
        self.status = QLabel("Pick your game folder to start.")
        root.addWidget(self.status)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        root.addWidget(self.log, 1)

        self.setCentralWidget(central)
        self.resize(820, 680)

    # --- settings --------------------------------------------------------------------------------

    def _restore(self) -> None:
        s = self.settings
        self._set_combo(self.format_combo, s.value("format", DEFAULT_FORMAT))
        self._set_combo(self.quality_combo, s.value("quality", DEFAULT_QUALITY))
        self.loop_box.setChecked(s.value("loop", False, type=bool))
        self.out_edit.setText(s.value("output", ""))
        self._format_changed()
        self._find_tools()
        game = s.value("game", "")
        if game:
            self.game_edit.setText(game)
            self._game_changed()
        self._update_start()

    def _save(self) -> None:
        s = self.settings
        s.setValue("game", self.game_edit.text())
        s.setValue("output", self.out_edit.text())
        s.setValue("format", self.format_combo.currentData())
        s.setValue("quality", self.quality_combo.currentData())
        s.setValue("loop", self.loop_box.isChecked())

    @staticmethod
    def _set_combo(combo: QComboBox, value) -> None:
        i = combo.findData(value)
        if i >= 0:
            combo.setCurrentIndex(i)

    # --- reacting --------------------------------------------------------------------------------

    def _pick_game(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "The game's folder", self.game_edit.text())
        if folder:
            self.game_edit.setText(folder)
            self._game_changed()

    def _pick_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Output folder", self.out_edit.text())
        if folder:
            self.out_edit.setText(folder)

    def _pick_ffmpeg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "ffmpeg", "")
        if path:
            self.settings.setValue("ffmpeg", path)
            self._find_tools()

    def _find_tools(self) -> None:
        self.tools = None
        try:
            tools = locate(self.settings.value("ffmpeg", "") or None)
            missing = missing_encoders(tools.ffmpeg)
        except (ToolMissing, OSError) as e:
            self.tools_label.setText(f"<span style='color:#c0392b'>{e}</span>")
            self._update_start()
            return
        self.tools = tools
        text = f"ffmpeg: {tools.ffmpeg}<br>vgmstream: {tools.vgmstream}"
        if missing:
            text += f"<br><span style='color:#c0392b'>This ffmpeg lacks: {', '.join(missing)}</span>"
        self.tools_label.setText(text)
        self.missing_encoders = missing
        self._update_start()

    def _game_changed(self) -> None:
        text = self.game_edit.text().strip()
        self.install, self.plan_all, self.names = None, None, {}
        self.char_list.blockSignals(True)
        self.char_list.clear()
        self.char_list.blockSignals(False)
        if not text:
            self.game_status.setText(" ")
        else:
            try:
                self.install = detect(text)
                self.names = character_names(self.install)
                self.plan_all = make_plan(self.install, names=self.names)
            except NotAnInstall as e:
                self.game_status.setText(f"<span style='color:#c0392b'>{e}</span>")
            else:
                g = self.install.game
                self.game_status.setText(f"{g.title} ({g.id}): {human_size(self.plan_all.size)} of sound data")
                self.char_list.blockSignals(True)
                for c in self.plan_all.characters():
                    item = QListWidgetItem(character_folder(c, self.names))
                    item.setData(Qt.UserRole, c)
                    item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                    item.setCheckState(Qt.Checked)
                    self.char_list.addItem(item)
                self.char_list.blockSignals(False)
        counts = self.plan_all.counts() if self.plan_all else {}
        for cat, box in self.cat_boxes.items():
            box.setEnabled(cat in counts)
        self._selection_changed()

    def _check_characters(self, on: bool) -> None:
        self.char_list.blockSignals(True)
        for i in range(self.char_list.count()):
            self.char_list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.char_list.blockSignals(False)
        self._selection_changed()

    def _format_changed(self) -> None:
        fmt = FORMATS[self.format_combo.currentData()]
        self.quality_combo.setEnabled(not fmt.lossless)
        self.quality_note.setText(fmt.note)
        self._update_start()

    def selected_categories(self) -> set[str]:
        return {c for c, b in self.cat_boxes.items() if b.isChecked() and b.isEnabled()}

    def selected_characters(self) -> set[str]:
        return {self.char_list.item(i).data(Qt.UserRole) for i in range(self.char_list.count())
                if self.char_list.item(i).checkState() == Qt.Checked}

    def current_plan(self) -> Plan | None:
        if not self.install:
            return None
        return make_plan(self.install, self.selected_categories(), self.selected_characters(), self.names)

    def _selection_changed(self, *_) -> None:
        self.char_list.setEnabled(self.cat_boxes[VOICE].isChecked())
        plan = self.current_plan()
        if plan is None:
            self.selection_label.setText(" ")
        else:
            self.selection_label.setText(f"{len(plan.folders)} folders, {human_size(plan.size)} to read")
        self._update_start()

    def _update_start(self, *_) -> None:
        running = self.thread is not None
        plan = self.current_plan() if self.install else None
        fmt = FORMATS[self.format_combo.currentData()]
        can_encode = self.tools is not None and fmt.codec not in getattr(self, "missing_encoders", [])
        ok = (not running and plan is not None and bool(plan.folders) and bool(self.out_edit.text().strip())
              and can_encode)
        self.start_btn.setEnabled(ok)
        if not running:   # a run's progress and its summary own the line meanwhile
            self.status.setText(self._what_next(plan, can_encode))

    def _what_next(self, plan: Plan | None, can_encode: bool) -> str:
        """The status line before a run: what is still missing, or that Extract is ready."""
        if plan is None:
            return "Pick your game folder to start."
        if not plan.folders:
            return "Pick something to extract."
        if not self.out_edit.text().strip():
            return "Pick an output folder."
        if self.tools is None:
            return "The tools weren't found; see Tools."
        if not can_encode:
            return "This ffmpeg can't make this format; see Tools."
        return "Ready: press Extract."

    # --- running ---------------------------------------------------------------------------------

    def _start(self) -> None:
        plan = self.current_plan()
        if not plan or not plan.folders or not self.tools:
            return
        out = Path(self.out_edit.text().strip()).expanduser()
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self, "kkbp-sounds", f"Can't make the output folder: {e}")
            return
        self._save()
        fmt = FORMATS[self.format_combo.currentData()]
        job = Job(self.install.game, out, fmt, self.quality_combo.currentData(), self.tools,
                  loop=self.loop_box.isChecked(), music=music_names(self.install))
        self.log.appendPlainText(f"{self.install.game.title}: {len(plan.folders)} folders → {job.game_root} "
                                 f"as {fmt.label}")
        self.thread = QThread(self)
        self.worker = Worker(plan, job, self.jobs_spin.value())
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.work)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished.connect(self._on_finished)
        self.worker.failed.connect(self._on_failed)
        self.thread.start()
        self.stop_btn.setEnabled(True)
        self._set_inputs_enabled(False)
        self._update_start()

    def _set_inputs_enabled(self, on: bool) -> None:
        for w in (self.game_edit, self.out_edit, self.format_combo, self.quality_combo, self.loop_box,
                  self.jobs_spin, self.char_list, *self.cat_boxes.values()):
            w.setEnabled(on)
        if on:
            counts = self.plan_all.counts() if self.plan_all else {}
            for cat, box in self.cat_boxes.items():
                box.setEnabled(cat in counts)
            self.char_list.setEnabled(self.cat_boxes[VOICE].isChecked())
            self._format_changed()

    def _stop(self) -> None:
        if self.worker:
            self.worker.job.cancel.set()
            self.stop_btn.setEnabled(False)
            self.status.setText("Stopping after the folders that are running…")

    def _on_progress(self, p: Progress) -> None:
        self.progress_bar.setValue(int(p.fraction * 1000))
        self.status.setText(f"{p.folders_done}/{p.folders_total} folders · {p.written} written · "
                            f"{p.skipped} already there · {p.failed} failed")
        if p.message.startswith(("Waiting", "Stopping")):
            self.status.setText(self.status.text() + f" · {p.message}")

    def _finish_thread(self) -> None:
        if self.thread:
            self.thread.quit()
            self.thread.wait()
        self.thread, self.worker = None, None
        self.stop_btn.setEnabled(False)
        self._set_inputs_enabled(True)
        self._update_start()

    def _on_finished(self, s: Summary) -> None:
        self._finish_thread()
        word = "Stopped" if s.cancelled else "Done"
        self.status.setText(f"{word} in {s.seconds:.0f} s: {s.written} written, {s.skipped} already there, "
                            f"{len(s.failures)} failed")
        self.log.appendPlainText(self.status.text() + f". Log: {s.log}")
        for line in s.failures[:200]:
            self.log.appendPlainText("  " + line.splitlines()[0])
        if not s.cancelled:
            self.progress_bar.setValue(1000)

    def _on_failed(self, message: str) -> None:
        self._finish_thread()
        self.status.setText("The run stopped with an error")
        self.log.appendPlainText(message)

    def _open_output(self) -> None:
        text = self.out_edit.text().strip()
        if text and Path(text).expanduser().is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(text).expanduser())))

    def closeEvent(self, event) -> None:
        if self.thread is not None:
            if QMessageBox.question(self, "kkbp-sounds", "Stop the run and quit?") != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.job.cancel.set()
            self.thread.quit()
            self.thread.wait()
        self._save()
        super().closeEvent(event)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("kkbp-sounds")
    window = Window()
    window.show()
    return app.exec()
