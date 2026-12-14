from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QComboBox, QSpinBox, QCheckBox, QTableWidget,
                               QTableWidgetItem, QAbstractItemView,
                               QHeaderView)

from core.config import SYSTEMS, GOODS
from core.routes import step, go_steps
from .tabs import Tab


def _fmt_step(st):
    k = st.get("kind")
    arg = st.get("arg", "")
    qty = st.get("qty", 0)
    if k == "go":
        return f"Go to {arg}"
    if k == "buy":
        return f"Buy {qty or 'max'} {arg}"
    if k == "sell":
        return f"Sell {qty or 'all'} {arg}"
    if k == "deliver":
        return "Deliver (unload all here)"
    if k == "refuel":
        return "Refuel (full)"
    return str(st)


class PlanTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        self.head = QLabel()
        self.head.setStyleSheet("color:#c8d4ea; font-weight:bold;")
        lay.addWidget(self.head)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["#", "Step", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        lay.addWidget(self.table, 1)

        # go row
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Go to"))
        self.go_combo = QComboBox()
        self.go_combo.addItems(list(SYSTEMS))
        r1.addWidget(self.go_combo)
        self.via_lanes = QCheckBox("via lanes")
        self.via_lanes.setChecked(True)
        r1.addWidget(self.via_lanes)
        b_go = QPushButton("Add go")
        b_go.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_go.clicked.connect(self._add_go)
        r1.addWidget(b_go)
        r1.addStretch(1)
        lay.addLayout(r1)

        # trade row
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Good"))
        self.good_combo = QComboBox()
        self.good_combo.addItems(list(GOODS))
        r2.addWidget(self.good_combo)
        r2.addWidget(QLabel("Qty"))
        self.qty = QSpinBox()
        self.qty.setRange(0, 99)
        self.qty.setValue(0)
        r2.addWidget(self.qty)
        r2.addWidget(QLabel("(0 = max/all)"))
        b_buy = QPushButton("Add buy")
        b_buy.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_buy.clicked.connect(lambda: self._add_trade("buy"))
        b_sell = QPushButton("Add sell")
        b_sell.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_sell.clicked.connect(lambda: self._add_trade("sell"))
        r2.addWidget(b_buy)
        r2.addWidget(b_sell)
        r2.addStretch(1)
        lay.addLayout(r2)

        # action row
        r3 = QHBoxLayout()
        b_deliver = QPushButton("Add deliver")
        b_deliver.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_deliver.clicked.connect(lambda: self._add_step(step("deliver")))
        b_refuel = QPushButton("Add refuel")
        b_refuel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_refuel.clicked.connect(lambda: self._add_step(step("refuel")))
        b_remove = QPushButton("Remove selected")
        b_remove.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_remove.clicked.connect(self._remove_selected)
        b_undo = QPushButton("Remove last")
        b_undo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_undo.clicked.connect(self._remove_last)
        b_clear = QPushButton("Clear plan")
        b_clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_clear.clicked.connect(self._clear)
        b_retry = QPushButton("Retry")
        b_retry.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b_retry.clicked.connect(self._retry)
        for b in (b_deliver, b_refuel, b_remove, b_undo, b_clear, b_retry):
            r3.addWidget(b)
        r3.addStretch(1)
        lay.addLayout(r3)

        # run row
        r4 = QHBoxLayout()
        self.b_start = QPushButton("Enact route")
        self.b_start.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_start.clicked.connect(self._start)
        self.b_stop = QPushButton("Stop route")
        self.b_stop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_stop.clicked.connect(self._stop)
        r4.addWidget(self.b_start)
        r4.addWidget(self.b_stop)
        r4.addStretch(1)
        lay.addLayout(r4)

        self.fuel = QLabel()
        self.fuel.setStyleSheet("color:#9fb0cc;")
        lay.addWidget(self.fuel)
        self.blocked = QLabel()
        self.blocked.setStyleSheet("color:#ff9b5c;")
        lay.addWidget(self.blocked)

    # ---- build a plan ------------------------------------------------
    def _add_step(self, st):
        self.game.add_plan_step(self.game.focus, st)
        self.app.sync()

    def _add_go(self):
        ship = self.game.focus_ship
        dest = self.go_combo.currentText()
        if self.via_lanes.isChecked() and dest != ship.loc:
            for st in go_steps(ship.loc, dest, True):
                self.game.add_plan_step(self.game.focus, st)
            self.app.sync()
        else:
            self._add_step(step("go", dest))

    def _add_trade(self, kind):
        self._add_step(step(kind, self.good_combo.currentText(), self.qty.value()))

    def _remove_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        self.game.remove_plan_step(self.game.focus, row)
        self.app.sync()

    def _remove_last(self):
        ship = self.game.focus_ship
        if ship.plan:
            ship.plan.pop()
            ship.plan_i = min(ship.plan_i, len(ship.plan))
            ship.plan_blocked = ""
        self.app.sync()

    def _clear(self):
        self.game.clear_plan(self.game.focus)
        self.app.sync()

    def _retry(self):
        self.game.retry_plan(self.game.focus)
        self.app.sync()

    def _start(self):
        self.game.start_plan(self.game.focus)
        self.app.sync()

    def _stop(self):
        self.game.stop_plan(self.game.focus)
        self.app.sync()

    # ---- display -----------------------------------------------------
    def refresh(self):
        g = self.game
        ship = g.focus_ship
        plan = ship.plan

        if not plan:
            state = "no steps"
        elif ship.plan_blocked:
            state = "BLOCKED"
        elif ship.plan_active:
            state = "running"
        elif ship.plan_i >= len(plan):
            state = "complete"
        else:
            state = "ready - press Enact route"

        self.head.setText(f"Route for {ship.name} @ {ship.loc}   [{state}]")

        sel = self.table.currentRow()
        self.table.setRowCount(len(plan))
        for i, st in enumerate(plan):
            status = ""
            if i < ship.plan_i:
                status = "done"
            elif i == ship.plan_i:
                status = "blocked" if ship.plan_blocked else "next"
            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(_fmt_step(st)))
            self.table.setItem(i, 2, QTableWidgetItem(status))

        if 0 <= sel < len(plan):
            self.table.selectRow(sel)

        est = g.plan_fuel_estimate(g.focus)
        msg = (f"Fuel {ship.fuel}/{ship.tank}   plan needs {est['total']}   "
               f"off-lane jumps: {est['offlane']}")
        if not est["ok"]:
            msg += "   -> NOT ENOUGH FUEL, add a Refuel step"
        self.fuel.setText(msg)
        self.blocked.setText(
            f"BLOCKED: {ship.plan_blocked}" if ship.plan_blocked else "")

        self.b_start.setEnabled(bool(plan))
        self.b_stop.setEnabled(ship.plan_active)
