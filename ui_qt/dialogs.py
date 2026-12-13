import json
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QLabel, QPushButton)

from core.config import DAYS, DAY_SECONDS

SLOT_DIR = Path.home() / ".starfreighter" / "saves"
SLOT_COUNT = 3


def slot_path(i: int) -> Path:
    return SLOT_DIR / f"slot{i}.json"


class SaveLoadDialog(QDialog):
    def __init__(self, mode, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.chosen = None
        self.setWindowTitle("Save game" if mode == "save" else "Load game")
        self.setMinimumWidth(560)

        lay = QVBoxLayout(self)
        for i in range(1, SLOT_COUNT + 1):
            path = slot_path(i)
            row = QHBoxLayout()
            tag = QLabel(f"Slot {i}")
            tag.setMinimumWidth(56)
            desc = QLabel(self._describe(path))
            desc.setStyleSheet("color:#9fb0cc;")
            btn = QPushButton("Save here" if mode == "save" else "Load")
            btn.clicked.connect(lambda _=False, i=i: self._pick(i))
            if mode == "load" and not path.exists():
                btn.setEnabled(False)
            row.addWidget(tag)
            row.addWidget(desc, 1)
            row.addWidget(btn)
            lay.addLayout(row)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)

    def _describe(self, path: Path) -> str:
        if not path.exists():
            return "empty"
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            day = min(1 + int(d["t"] // DAY_SECONDS), DAYS)
            when = time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(path.stat().st_mtime))
            return f"Day {day}   ${d['cash']:,.0f}   {when}"
        except Exception:
            return "unreadable"

    def _pick(self, i: int):
        self.chosen = i
        self.accept()


class SummaryDialog(QDialog):
    def __init__(self, game, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Voyage over")
        self.setMinimumWidth(460)
        s = game.summary()

        lay = QVBoxLayout(self)
        title = QLabel(f"<h2>{s['reason']}</h2>")
        title.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(title)

        grid = QGridLayout()
        rows = [
            ("Net worth", f"${s['net_worth']:,.0f}"),
            ("Rank", game.rank()),
            ("Cash", f"${s['cash']:,.0f}"),
            ("Cargo value", f"${s['cargo_value']:,.0f}"),
            ("Ships", str(s["ships"])),
            ("Crew", str(s["crew"])),
            ("Day reached", f"{s['day']}/{s['days_total']}"),
            ("Seed", str(s["seed"])),
        ]
        for i, (k, v) in enumerate(rows):
            key = QLabel(k)
            key.setStyleSheet("color:#8fa0bd;")
            val = QLabel(v)
            val.setAlignment(Qt.AlignmentFlag.AlignRight)
            grid.addWidget(key, i, 0)
            grid.addWidget(val, i, 1)
        lay.addLayout(grid)

        btns = QHBoxLayout()
        new = QPushButton("New run")
        new.clicked.connect(lambda: self.done(1))
        replay = QPushButton("Replay seed")
        replay.clicked.connect(lambda: self.done(2))
        quit_ = QPushButton("Quit")
        quit_.clicked.connect(lambda: self.done(0))
        for b in (new, replay, quit_):
            btns.addWidget(b)
        lay.addLayout(btns)
