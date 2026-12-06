"""Double Down main window (stage 1: verified offload)."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton,
                               QVBoxLayout, QWidget)

from doubledown import offload as core

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "assets"

STYLE = """
QWidget { background: #17191d; color: #e6e8eb; font-size: 13px; }
QLineEdit, QComboBox, QPlainTextEdit { background: #22252b; border: 1px solid #343842;
    border-radius: 6px; padding: 6px; }
QPushButton { background: #2c3038; border: 1px solid #3c414c; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background: #363b45; }
QPushButton:disabled { color: #6c717a; }
QPushButton#start { background: #2f7d4f; border-color: #3a9a62; font-weight: 600; font-size: 15px;
    padding: 10px 24px; }
QPushButton#start:disabled { background: #2a3a31; }
QPushButton#cancel { background: #7d2f2f; border-color: #9a3a3a; }
QProgressBar { background: #22252b; border: 1px solid #343842; border-radius: 6px; height: 18px;
    text-align: center; }
QProgressBar::chunk { background: #3a9a62; border-radius: 5px; }
QLabel#title { font-size: 22px; font-weight: 700; }
QLabel#version { color: #9aa0a8; font-size: 13px; }
QLabel#hint { color: #9aa0a8; }
QLabel#drop { border: 2px dashed #3c414c; border-radius: 10px; padding: 14px; color: #9aa0a8; }
"""


class Worker(QThread):
    log = Signal(str)
    progress = Signal(int, int, str)
    done = Signal(object)

    def __init__(self, source, dests, label, algo):
        super().__init__()
        self.args = (source, dests, label, algo)
        self.cancel = threading.Event()

    def run(self):
        src, dests, label, algo = self.args
        r = core.run_offload(src, dests, label, algo, log=self.log.emit,
                             progress=lambda d, t, n: self.progress.emit(int(d * 1000 / t), 1000, n),
                             cancel=self.cancel)
        self.done.emit(r)


class PathRow(QWidget):
    changed = Signal()

    def __init__(self, placeholder, optional=False):
        super().__init__()
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(); self.edit.setPlaceholderText(placeholder)
        self.edit.textChanged.connect(self.changed)
        pick = QPushButton("Choose…"); pick.clicked.connect(self.choose)
        lay.addWidget(self.edit, 1); lay.addWidget(pick)
        if optional:
            clear = QPushButton("Clear"); clear.clicked.connect(lambda: self.edit.setText(""))
            lay.addWidget(clear)

    def choose(self):
        start = self.edit.text() or ("/Volumes" if os.path.isdir("/Volumes") else str(Path.home()))
        d = QFileDialog.getExistingDirectory(self, "Choose folder", start)
        if d:
            self.edit.setText(d)

    def path(self):
        t = self.edit.text().strip()
        return Path(t).expanduser() if t else None


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{core.APP_NAME} {core.VERSION}")
        self.setAcceptDrops(True)
        self.settings = QSettings("Shosho", "Double Down")
        self.worker = None
        self.result = None
        self.label_edited = False
        self.t0 = 0.0

        root = QWidget(); self.setCentralWidget(root)
        v = QVBoxLayout(root); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(12)

        # Header: logo, name and version are always visible.
        head = QHBoxLayout()
        self.logo = QLabel()
        logo = ASSETS / "logo" / "logo.png"
        if logo.exists():
            self.logo.setPixmap(QPixmap(str(logo)).scaledToHeight(36, Qt.SmoothTransformation))
            head.addWidget(self.logo)
        title = QLabel(core.APP_NAME); title.setObjectName("title")
        ver = QLabel(f"v{core.VERSION}"); ver.setObjectName("version")
        head.addWidget(title); head.addWidget(ver, 0, Qt.AlignBottom); head.addStretch()
        sub = QLabel("Copy a card to two drives and check every file."); sub.setObjectName("hint")
        head.addWidget(sub)
        v.addLayout(head)

        drop = QLabel("Drop a camera card or folder anywhere on this window"); drop.setObjectName("drop")
        drop.setAlignment(Qt.AlignCenter)
        v.addWidget(drop)

        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        self.src = PathRow("Card or folder to copy")
        self.d1 = PathRow("First drive or folder")
        self.d2 = PathRow("Second drive or folder (optional, recommended)", optional=True)
        self.label = QLineEdit(); self.label.setPlaceholderText("Folder name created on each drive")
        self.label.textEdited.connect(self._label_edited)
        self.algo = QComboBox(); self.algo.addItems(core.available_algorithms())
        rows = [("Source", self.src), ("Destination 1", self.d1), ("Destination 2", self.d2),
                ("Folder name", self.label), ("Checksum", self.algo)]
        for i, (name, w) in enumerate(rows):
            g.addWidget(QLabel(name), i, 0); g.addWidget(w, i, 1)
        v.addLayout(g)
        self.preview = QLabel(); self.preview.setObjectName("hint"); self.preview.setWordWrap(True)
        v.addWidget(self.preview)

        actions = QHBoxLayout()
        self.start = QPushButton("Start offload"); self.start.setObjectName("start")
        self.start.clicked.connect(self.begin)
        self.cancel = QPushButton("Cancel"); self.cancel.setObjectName("cancel"); self.cancel.setEnabled(False)
        self.cancel.clicked.connect(self.stop)
        self.report = QPushButton("Show report"); self.report.setEnabled(False)
        self.report.clicked.connect(self.show_report)
        actions.addWidget(self.start); actions.addWidget(self.cancel); actions.addStretch()
        actions.addWidget(self.report)
        v.addLayout(actions)

        self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setValue(0)
        self.bar.setFormat("%p%")
        self.status = QLabel("Ready."); self.status.setObjectName("hint")
        self.banner = QLabel(); self.banner.setAlignment(Qt.AlignCenter); self.banner.hide()
        v.addWidget(self.bar); v.addWidget(self.status); v.addWidget(self.banner)

        line = QFrame(); line.setFrameShape(QFrame.HLine); line.setStyleSheet("color:#343842")
        v.addWidget(line)
        loghead = QHBoxLayout()
        loghead.addWidget(QLabel("Session log")); loghead.addStretch()
        copy = QPushButton("Copy log"); copy.clicked.connect(self.copy_log)
        loghead.addWidget(copy)
        v.addLayout(loghead)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(150)
        v.addWidget(self.log, 1)

        for row in (self.src, self.d1, self.d2):
            row.changed.connect(self.refresh)
        self.src.changed.connect(self._auto_label)
        self.label.textChanged.connect(self.refresh)
        self.d1.edit.setText(self.settings.value("dest1", "") or "")
        self.d2.edit.setText(self.settings.value("dest2", "") or "")
        saved_algo = self.settings.value("algo", "")
        if saved_algo in core.available_algorithms():
            self.algo.setCurrentText(saved_algo)
        self.add_log(f"{core.APP_NAME} {core.VERSION} started on {sys.platform}, Python {sys.version.split()[0]}.")
        self.refresh()

    # ----- inputs
    def _label_edited(self, _):
        self.label_edited = True

    def _auto_label(self):
        src = self.src.path()
        if src and not self.label_edited:
            self.label.setText(core.default_label(src))

    def dests(self):
        return [p for p in (self.d1.path(), self.d2.path()) if p]

    def refresh(self):
        src, dests, label = self.src.path(), self.dests(), self.label.text().strip()
        problem = None
        if not src:
            problem = "Choose a source."
        elif not dests:
            problem = "Choose at least one destination."
        else:
            try:
                core.check_plan(src, dests, label)
            except core.OffloadError as e:
                problem = str(e)
        if problem:
            self.preview.setText(problem)
        else:
            extra = "" if len(dests) == 2 else "  Only one copy: add a second destination for a backup."
            self.preview.setText("Copies to: " + "   and   ".join(str(d / label) for d in dests) + extra)
        self.start.setEnabled(problem is None and self.worker is None)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.is_dir():
                self.label_edited = False
                self.src.edit.setText(str(p))
                self.add_log(f"Source set by drop: {p}")
                break

    # ----- run
    def begin(self):
        src, dests, label, algo = self.src.path(), self.dests(), self.label.text().strip(), self.algo.currentText()
        self.settings.setValue("dest1", self.d1.edit.text()); self.settings.setValue("dest2", self.d2.edit.text())
        self.settings.setValue("algo", algo)
        self.banner.hide(); self.report.setEnabled(False); self.bar.setValue(0)
        self.worker = Worker(src, dests, label, algo)
        self.worker.log.connect(self.add_log)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.finished)
        self.start.setEnabled(False); self.cancel.setEnabled(True)
        self.t0 = time.monotonic()
        self.status.setText("Copying…")
        self.worker.start()

    def stop(self):
        if self.worker:
            self.worker.cancel.set()
            self.status.setText("Cancelling…")
            self.add_log("Cancel requested.")

    def on_progress(self, done, total, name):
        self.bar.setValue(done)
        elapsed = time.monotonic() - self.t0
        eta = ""
        if done > 10 and elapsed > 2:
            left = elapsed * (total - done) / done
            eta = f"  ·  about {int(left // 60)}m {int(left % 60):02d}s left"
        self.status.setText(f"{name}{eta}")

    def finished(self, r):
        self.result = r
        self.worker.wait(); self.worker = None
        self.cancel.setEnabled(False)
        word = r.status_word
        colors = {"PASS": "#2f7d4f", "FAIL": "#9a3a3a", "FAILED": "#9a3a3a", "CANCELLED": "#7a6a2a"}
        self.banner.setStyleSheet(f"background:{colors.get(word, '#343842')}; border-radius:8px; "
                                  "padding:10px; font-size:16px; font-weight:700;")
        text = core.summary_line(r) if not r.fatal else f"{word}: {r.fatal}"
        if r.failures and not r.cancelled:
            text += f"\n{len(r.failures)} file(s) need attention. See the log or report."
        self.banner.setText(text); self.banner.show()
        self.status.setText("Done." if r.passed else "Finished with problems." if not r.cancelled else "Cancelled.")
        if r.passed:
            self.bar.setValue(1000)
        self.report.setEnabled(bool(r.files))
        self.refresh()

    # ----- output
    def add_log(self, msg):
        self.log.appendPlainText(f"[{datetime.now():%H:%M:%S}] {msg}")

    def copy_log(self):
        QApplication.clipboard().setText(f"{core.APP_NAME} {core.VERSION}\n" + self.log.toPlainText())
        self.add_log("Log copied to clipboard.")

    def show_report(self):
        if not self.result:
            return
        folder = Path(self.result.destinations[0]) / self.result.label / core.REPORT_DIR
        reports = sorted(folder.glob("*_report.txt"))
        target = reports[-1] if reports else folder
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", str(target)])
        else:
            self.add_log(f"Report: {target}")


def main():
    if "--version" in sys.argv:
        print(f"{core.APP_NAME} {core.VERSION}"); return 0
    if "--self-check" in sys.argv:
        return core.self_check()
    app = QApplication(sys.argv)
    app.setApplicationName(core.APP_NAME)
    app.setStyleSheet(STYLE)
    icon = ASSETS / "icon" / "AppIcon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    w = Window(); w.resize(820, 720); w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
