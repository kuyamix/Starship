from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QGroupBox, QComboBox,
                               QSpinBox, QTableView, QAbstractItemView,
                               QHeaderView)

from core.config import (GOODS, SYSTEMS, SELL_MARGIN, SHIP_CLASSES, UPGRADES,
                         FACTION_NAMES, DAY_SECONDS,
                         REFINE_IN, REFINE_IN_QTY, REFINE_OUT, REFINE_FEE)
from core.models import is_docked, shipped
from .models import MarketModel, OfferModel, ActiveModel, PriceGridModel
from .starmap import StarMap
from .chart import PriceChart


def make_table(model):
    view = QTableView()
    view.setModel(model)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.setAlternatingRowColors(True)
    view.verticalHeader().setVisible(False)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return view


class Tab(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app

    @property
    def game(self):
        return self.app.game

    def set_game(self, game):
        self.refresh()

    def refresh(self):
        pass


# --------------------------------------------------------------- Fleet
class ShipCard(QGroupBox):
    def __init__(self, app, index):
        super().__init__()
        self.app = app
        self.index = index
        self.setMaximumHeight(160)

        lay = QVBoxLayout(self)
        self.status = QLabel()
        self.stats = QLabel()
        self.cargo = QLabel()
        for w in (self.status, self.stats, self.cargo):
            w.setStyleSheet("color:#b9c5da;")
        lay.addWidget(self.status)
        lay.addWidget(self.stats)
        lay.addWidget(self.cargo)

        row = QHBoxLayout()
        self.btn_select = QPushButton("Select")
        self.btn_refuel = QPushButton("Refuel")
        self.btn_jump = QPushButton("Jump...")
        for b in (self.btn_select, self.btn_refuel, self.btn_jump):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.btn_select.clicked.connect(lambda: self.app.select_ship(self.index))
        self.btn_refuel.clicked.connect(lambda: self.app.refuel(self.index))
        self.btn_jump.clicked.connect(lambda: self.app.jump_dialog(self.index))

    def refresh(self):
        g = self.app.game
        s = g.ships[self.index]
        focused = (self.index == g.focus)
        self.setTitle(f"{s.name}  ·  {s.class_name}"
                      + ("   ★ focused" if focused else ""))

        tr = s.travel
        if tr:
            f = min(1.0, max(0.0, (g.t - tr["start_t"]) / tr["dur"]))
            eta = max(0.0, tr["arrive_t"] - g.t)
            self.status.setText(f"-> {tr['dest']}   {f * 100:.0f}%   (ETA {eta:.0f}s)")
        else:
            self.status.setText(f"@ {s.loc}")

        ups = ", ".join(f"{UPGRADES[k]['name']} Lv{v}"
                        for k, v in s.upgrades.items()) or "no upgrades"
        self.stats.setText(f"Cap {s.cap}   Tank {s.tank}   Speed x{s.speed:.2f}   "
                           f"Fuel {s.fuel:.0f}/{s.tank}   ({ups})")

        manifest = [f"{good} {n}" for good, n in s.cargo.items() if n]
        self.cargo.setText("Cargo " + (", ".join(manifest) if manifest else "empty")
                           + f"   ({shipped(s)}/{s.cap})")

        docked = is_docked(s)
        self.btn_select.setEnabled(not focused)
        self.btn_refuel.setEnabled(docked)
        self.btn_jump.setEnabled(docked)


class FleetTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        head = QLabel("Select a ship to focus it. Cargo / Contracts / Map / "
                      "Shipyard follow the focus.")
        head.setStyleSheet("color:#8fa0bd;")
        lay.addWidget(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.holder = QWidget()
        self.box = QVBoxLayout(self.holder)
        self.box.setSpacing(8)
        self.box.addStretch(1)
        self.scroll.setWidget(self.holder)
        lay.addWidget(self.scroll, 1)

        self.cards = []
        self._n = -1

    def _rebuild(self):
        while self.box.count() > 1:
            item = self.box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self.cards = []
        for i in range(len(self.game.ships)):
            card = ShipCard(self.app, i)
            self.box.insertWidget(self.box.count() - 1, card)
            self.cards.append(card)
        self._n = len(self.game.ships)

    def set_game(self, game):
        self._n = -1
        self.refresh()

    def refresh(self):
        if len(self.game.ships) != self._n:
            self._rebuild()
        for card in self.cards:
            card.refresh()


# --------------------------------------------------------------- Cargo
class CargoTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        self.model = MarketModel(app.game)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        self.head = QLabel()
        self.head.setStyleSheet("color:#c8d4ea; font-weight:bold;")
        lay.addWidget(self.head)

        self.view = make_table(self.model)
        lay.addWidget(self.view, 1)

        row = QHBoxLayout()
        row.addWidget(QLabel("Good"))
        self.combo = QComboBox()
        self.combo.addItems(list(GOODS))
        row.addWidget(self.combo)

        row.addWidget(QLabel("Qty"))
        self.qty = QSpinBox()
        self.qty.setRange(1, 20)
        self.qty.setValue(1)
        row.addWidget(self.qty)

        self.b_qty_buy = QPushButton("Buy")
        self.b_max_buy = QPushButton("Buy Max")
        self.b_qty_sell = QPushButton("Sell")
        self.b_all_sell = QPushButton("Sell All")
        for b in (self.b_qty_buy, self.b_max_buy, self.b_qty_sell, self.b_all_sell):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        self.foot = QLabel()
        self.foot.setStyleSheet("color:#8fa0bd;")
        lay.addWidget(self.foot)

        # ---- refinery ----
        self.refinery_box = QGroupBox("Refinery")
        rv = QVBoxLayout(self.refinery_box)

        self.refinery_head = QLabel()
        rv.addWidget(self.refinery_head)

        rrow = QHBoxLayout()
        rrow.addWidget(QLabel("Metal to make"))
        self.refine_qty = QSpinBox()
        self.refine_qty.setRange(1, 999)
        self.refine_qty.setValue(1)
        rrow.addWidget(self.refine_qty)

        self.b_refine = QPushButton("Start batch")
        self.b_refine.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_refine.clicked.connect(self._refine_clicked)
        rrow.addWidget(self.b_refine)

        self.b_collect = QPushButton("Collect")
        self.b_collect.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_collect.clicked.connect(self._collect_clicked)
        rrow.addWidget(self.b_collect)
        rrow.addStretch(1)
        rv.addLayout(rrow)

        self.refinery_status = QLabel()
        self.refinery_status.setStyleSheet("color:#8fa0bd;")
        rv.addWidget(self.refinery_status)
        lay.addWidget(self.refinery_box)

        self.b_qty_buy.clicked.connect(lambda: self._act("buy", self.qty.value()))
        self.b_max_buy.clicked.connect(lambda: self._act("buy", None))
        self.b_qty_sell.clicked.connect(lambda: self._act("sell", self.qty.value()))
        self.b_all_sell.clicked.connect(lambda: self._act("sell", None))
        self.view.selectionModel().currentRowChanged.connect(self._row_changed)

    def _row_changed(self, current, previous):
        if current.isValid():
            self.combo.setCurrentIndex(current.row())

    def _act(self, kind, qty):
        getattr(self.game, kind)(self.combo.currentText(), qty)
        self.app.sync()

    def _refine_clicked(self):
        self.game.refine(self.refine_qty.value())
        self.app.sync()

    def _collect_clicked(self):
        self.game.collect_refined()
        self.app.sync()

    def set_game(self, game):
        self.model.set_game(game)
        self.refresh()

    def refresh(self):
        g = self.game
        s = g.focus_ship
        docked = is_docked(s)

        self.head.setText(f"{s.name} @ {s.loc}" if docked
                          else f"{s.name} in transit - no trading")
        self.model.refresh()
        for b in (self.b_qty_buy, self.b_max_buy, self.b_qty_sell, self.b_all_sell):
            b.setEnabled(docked and not g.over)
        self.qty.setMaximum(max(1, s.cap))
        self.foot.setText(
            f"Cargo {shipped(s)}/{s.cap}   Space {s.cap - shipped(s)}   "
            f"Cash ${g.cash:,.0f}")

        rate = SYSTEMS[s.loc].get("refinery", 0) if docked else 0
        if not docked or not rate:
            self.refinery_box.setVisible(False)
            return

        self.refinery_box.setVisible(True)
        max_out = int(s.cargo.get(REFINE_IN, 0)) // REFINE_IN_QTY
        busy = any(j["system"] == s.loc for j in g.refine_jobs)
        w = g.warehouse.get(s.loc, 0)

        self.refinery_head.setText(
            f"{s.loc} — {rate} metal/day · ${REFINE_FEE}/batch · "
            f"{REFINE_IN} 2 → {REFINE_OUT} 1")

        self.refine_qty.setMaximum(max(1, max_out))
        self.b_refine.setEnabled(max_out > 0 and not busy and not g.over)
        self.b_collect.setEnabled(w > 0 and not g.over)

        jobs = [j for j in g.refine_jobs if j["system"] == s.loc]
        if jobs:
            j = jobs[0]
            left = max(0.0, (j["ready_at"] - g.t) / DAY_SECONDS)
            job_txt = f"Batch: {j['out_qty']} metal — {left:.1f}d left"
        else:
            job_txt = "No batch running."

        self.refinery_status.setText(
            f"{job_txt}   Warehouse: {w} metal   "
            f"max batch: {max_out} metal ({max_out * REFINE_IN_QTY} ore)")


# -------------------------------------------------------------- Market
class MarketTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        self.model = PriceGridModel(app.game)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        note = QLabel("You sell at 90% of listed. Green = cheapest system, "
                      "red = dearest, ? = uncharted. Stock bar = units left.")
        note.setStyleSheet("color:#8fa0bd;")
        lay.addWidget(note)

        self.grid = make_table(self.model)
        self.grid.verticalHeader().setVisible(True)
        self.grid.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents)
        self.grid.verticalHeader().setDefaultSectionSize(46)
        lay.addWidget(self.grid, 1)

        self.chart = PriceChart(app.game, good="ore")
        goodrow = QHBoxLayout()
        goodrow.addWidget(QLabel("Chart:"))
        for good in GOODS:
            b = QPushButton(good)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, gd=good: self.chart.set_good(gd))
            goodrow.addWidget(b)
        goodrow.addStretch(1)
        lay.addLayout(goodrow)
        lay.addWidget(self.chart, 2)

    def set_game(self, game):
        self.model.set_game(game)
        self.chart.set_game(game)
        self.refresh()

    def refresh(self):
        self.model.refresh()
        self.grid.resizeRowsToContents()


# ----------------------------------------------------------- Contracts
class ContractsTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        self.offers = OfferModel(app.game)
        self.active = ActiveModel(app.game)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        self.rep_label = QLabel()
        self.rep_label.setStyleSheet("color:#9fb0cc;")
        lay.addWidget(self.rep_label)

        top = QGroupBox("Offers here - long-term standing orders")
        tv = QVBoxLayout(top)
        self.offer_view = make_table(self.offers)
        self.offer_view.doubleClicked.connect(lambda _i: self._accept())
        self.b_accept = QPushButton("Accept selected")
        self.b_accept.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_accept.clicked.connect(self._accept)
        tv.addWidget(self.offer_view, 1)
        tv.addWidget(self.b_accept)

        bottom = QGroupBox("Active contracts - unload at the destination over "
                           "as many trips as needed")
        bv = QVBoxLayout(bottom)
        self.active_view = make_table(self.active)
        self.active_view.doubleClicked.connect(lambda _i: self._deliver())
        self.active_hint = QLabel()
        self.active_hint.setStyleSheet("color:#8fa0bd;")
        brow = QHBoxLayout()
        self.b_deliver = QPushButton("Unload here")
        self.b_unload_all = QPushButton("Unload all here")
        self.b_drop = QPushButton("Drop selected")
        for b in (self.b_deliver, self.b_unload_all, self.b_drop):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            brow.addWidget(b)
        brow.addStretch(1)
        bv.addWidget(self.active_view, 1)
        bv.addWidget(self.active_hint)
        bv.addLayout(brow)

        lay.addWidget(top, 1)
        lay.addWidget(bottom, 1)

    def _row(self, view, model):
        idx = view.currentIndex()
        if idx.isValid():
            return idx.row()
        return 0 if model.rowCount() > 0 else -1

    def _ensure_selection(self, view, model):
        if not view.currentIndex().isValid() and model.rowCount() > 0:
            view.setCurrentIndex(model.index(0, 0))

    def _accept(self):
        i = self._row(self.offer_view, self.offers)
        if i >= 0:
            self.game.accept(i)
        self.app.sync()

    def _deliver(self):
        i = self._row(self.active_view, self.active)
        if 0 <= i < len(self.game.active):
            self.game.deliver(i)
        self.app.sync()

    def _deliver_all(self):
        self.game.deliver_all()
        self.app.sync()

    def _drop(self):
        i = self._row(self.active_view, self.active)
        if 0 <= i < len(self.game.active):
            self.game.abandon(i)
        self.app.sync()

    def set_game(self, game):
        self.offers.set_game(game)
        self.active.set_game(game)
        self.refresh()

    def refresh(self):
        g = self.game
        ship = g.focus_ship
        docked = is_docked(ship)

        self.rep_label.setText("Reputation:   " + "   ".join(
            f"{name} {g.rep.get(name, 0):+d}" for name in FACTION_NAMES))

        self.offers.refresh()
        self.active.refresh()
        self._ensure_selection(self.offer_view, self.offers)
        self._ensure_selection(self.active_view, self.active)

        ai = self._row(self.active_view, self.active)
        has_active = 0 <= ai < len(g.active)
        contract = g.active[ai] if has_active else None

        available = 0
        if contract:
            docked_there = [s for s in g.ships
                            if s.travel is None and s.loc == contract.dest]
            available = sum(s.cargo[contract.good] for s in docked_there)
        ready = bool(contract and available > 0)
        batch = g.unloadable_here()

        self.b_accept.setEnabled(
            docked and not g.over and len(g.offers.get(ship.loc, [])) > 0)
        self.b_deliver.setEnabled(ready and not g.over)
        self.b_unload_all.setEnabled(bool(batch) and not g.over)
        self.b_drop.setEnabled(has_active and not g.over)

        if not g.active:
            self.active_hint.setText("No active contracts yet.")
        elif not has_active:
            self.active_hint.setText("Select a contract.")
        else:
            progress = (f"{contract.delivered}/{contract.qty} {contract.good} "
                        f"delivered, {contract.remaining} left.")
            parts = [progress]
            if ready:
                parts.append(f"can unload {min(available, contract.remaining)}.")
            if len(batch) > 1:
                parts.append(f"{len(batch)} contracts unloadable here.")
            self.active_hint.setText(" ".join(parts))


# ---------------------------------------------------------------- Shipyard
class ShipyardTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        self.head = QLabel()
        self.head.setStyleSheet("color:#c8d4ea; font-weight:bold;")
        self.stats = QLabel()
        self.stats.setStyleSheet("color:#b9c5da;")
        lay.addWidget(self.head)
        lay.addWidget(self.stats)

        lay.addWidget(self._hdr("UPGRADES - focused ship"))
        urow = QHBoxLayout()
        self.up_buttons = {}
        for key, spec in UPGRADES.items():
            b = QPushButton(spec["name"])
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, k=key: self._upgrade(k))
            self.up_buttons[key] = b
            urow.addWidget(b)
        lay.addLayout(urow)

        lay.addWidget(self._hdr("BUY SHIP - spawns at the focused ship's system"))
        srow = QHBoxLayout()
        self.class_buttons = {}
        for key, spec in SHIP_CLASSES.items():
            b = QPushButton(f"{spec['name']}  ${spec['cost']:,}")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, k=key: self._buy(k))
            self.class_buttons[key] = b
            srow.addWidget(b)
        lay.addLayout(srow)

        self.note = QLabel()
        self.note.setStyleSheet("color:#8fa0bd;")
        lay.addWidget(self.note)
        lay.addStretch(1)

    def _hdr(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet("color:#7fa8ff; font-weight:bold; padding-top:10px;")
        return lbl

    def _upgrade(self, key):
        self.game.buy_upgrade(self.game.focus, key)
        self.app.sync()

    def _buy(self, cls):
        self.game.buy_ship(cls)
        self.app.sync()

    def refresh(self):
        g = self.game
        s = g.focus_ship
        state = "in transit" if s.travel else f"at {s.loc}"
        self.head.setText(f"{s.name}  ·  {s.class_name}  ({state})")
        ups = ", ".join(f"{UPGRADES[k]['name']} Lv{v}"
                        for k, v in s.upgrades.items()) or "none"
        self.stats.setText(f"Capacity {s.cap}   Tank {s.tank}   "
                           f"Speed x{s.speed:.2f}   Upgrades: {ups}")
        for key, spec in UPGRADES.items():
            lvl = s.upgrades.get(key, 0)
            b = self.up_buttons[key]
            b.setText(f"{spec['name']} Lv{lvl}/{spec['max']}  ${spec['cost']:,}")
            b.setEnabled(lvl < spec["max"] and g.cash >= spec["cost"]
                         and not g.over)
        for key, spec in SHIP_CLASSES.items():
            self.class_buttons[key].setEnabled(g.cash >= spec["cost"] and not g.over)
        self.note.setText(f"Cash ${g.cash:,.0f}   New ships spawn at {s.loc}.")


# ---------------------------------------------------------------- Map
class MapTab(Tab):
    def __init__(self, app):
        super().__init__(app)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.hint = QLabel()
        self.hint.setStyleSheet("color:#8fa0bd;")
        self.map = StarMap(app.game)
        self.map.system_clicked.connect(self._click)
        lay.addWidget(self.hint)
        lay.addWidget(self.map, 1)

    def _click(self, name):
        self.game.send(self.game.focus, name)
        self.app.sync()

    def set_game(self, game):
        self.map.set_game(game)
        self.refresh()

    def refresh(self):
        g = self.game
        self.map.update()
        where = "in transit" if g.focus_ship.travel else f"at {g.focus_ship.loc}"
        self.hint.setText(f"Focused: {g.focus_ship.name} ({where}) "
                          f"- click a system to dispatch.")
