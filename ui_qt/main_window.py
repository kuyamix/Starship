import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QLabel,
                               QPushButton, QComboBox, QPlainTextEdit,
                               QToolBar, QTabWidget, QDialog, QMessageBox,
                               QDockWidget)

from core.config import SYSTEMS, DAYS
from core.game import Game
from core import save as savemod

from .tabs import (FleetTab, CargoTab, MarketTab, ContractsTab, MapTab,
                   ShipyardTab)
from .plan_tab import PlanTab
from .dialogs import SaveLoadDialog, SummaryDialog, slot_path, SLOT_DIR


class MainWindow(QMainWindow):
    def __init__(self, game: Game):
        super().__init__()
        self.game = game
        self.paused = False
        self.time_scale = 1.0
        self._last = time.perf_counter()
        self._ui_acc = 0.0
        self._chart_acc = 0.0
        self._summary_shown = False

        self.setWindowTitle("Star Freighter")
        self.resize(1180, 800)
        self.setMinimumSize(980, 640)

        self._build_ui()
        self._build_actions()
        self._log("Welcome aboard. Space = pause, 1/2/3 = speed, J = jump.")

        self.sim_timer = QTimer(self)
        self.sim_timer.setInterval(16)
        self.sim_timer.timeout.connect(self._tick)
        self._last = time.perf_counter()
        self.sim_timer.start()
        self.refresh()

    # ------------------------------------------------------------ layout
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        self.status = QLabel()
        self.status.setObjectName("status")
        root.addWidget(self.status)

        self.fleet_tab = FleetTab(self)
        self.cargo_tab = CargoTab(self)
        self.market_tab = MarketTab(self)
        self.contracts_tab = ContractsTab(self)
        self.map_tab = MapTab(self)
        self.shipyard_tab = ShipyardTab(self)
        self.plan_tab = PlanTab(self)
        self.tabs = [self.fleet_tab, self.cargo_tab, self.market_tab,
                     self.contracts_tab, self.map_tab, self.shipyard_tab,
                     self.plan_tab]

        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.fleet_tab, "Fleet")
        self.tab_widget.addTab(self.cargo_tab, "Cargo")
        self.tab_widget.addTab(self.market_tab, "Market")
        self.tab_widget.addTab(self.contracts_tab, "Contracts")
        self.tab_widget.addTab(self.map_tab, "Map")
        self.tab_widget.addTab(self.shipyard_tab, "Shipyard")
        self.tab_widget.addTab(self.plan_tab, "Route")
        root.addWidget(self.tab_widget, 1)

        self.setCentralWidget(central)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(800)

        self.log_dock = QDockWidget("Log", self)
        self.log_dock.setWidget(self.log)
        self.log_dock.setAllowedAreas(
            Qt.DockWidgetArea.BottomDockWidgetArea
            | Qt.DockWidgetArea.TopDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.log_dock)

        self.statusBar().showMessage(
            "Space pause | 1/2/3 speed | J jump | R refuel | U unload all "
            "| B shipyard | H crew | Ctrl+S save | Ctrl+O load")

    # ----------------------------------------------------------- actions
    def _mk(self, text, slot, shortcut=None, checkable=False):
        a = QAction(text, self)
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.setAutoRepeat(False)
        self.addAction(a)
        return a

    def _build_actions(self):
        self.act_pause = self._mk("Pause", self._set_paused, "Space", True)
        self.act_jump = self._mk("Jump...", lambda: self.jump_dialog(self.game.focus), "J")
        self.act_refuel = self._mk("Refuel", lambda: self.refuel(self.game.focus), "R")
        self.act_unload_all = self._mk("Unload all", self._unload_all, "U")
        self.act_shipyard = self._mk("Shipyard", self._open_shipyard, "B")
        self.act_hire = self._mk("Hire crew", self._hire, "H")
        self.act_save = self._mk("Save...", self._save_dialog, "Ctrl+S")
        self.act_load = self._mk("Load...", self._load_dialog, "Ctrl+O")
        self.act_new = self._mk("New run", self._new_game, "Ctrl+N")
        self.act_restart = self._mk("Restart seed", self._restart)
        self.act_quit = self._mk("Quit", self.close, "Ctrl+Q")

        for label, val, key in (("x1", 1.0, "1"), ("x2", 2.0, "2"), ("x4", 4.0, "3")):
            self._mk(f"Speed {label}", lambda _f=False, v=val: self._set_speed(v), key)

        self.speed_combo = QComboBox()
        self.speed_combo.addItems(["x1", "x2", "x4"])
        self.speed_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.speed_combo.currentIndexChanged.connect(
            lambda i: self._set_speed([1.0, 2.0, 4.0][i]))

        tb = QToolBar("Main", self)
        tb.setMovable(False)
        self.addToolBar(tb)
        tb.addAction(self.act_pause)
        tb.addWidget(self.speed_combo)
        tb.addSeparator()
        tb.addAction(self.act_jump)
        tb.addAction(self.act_refuel)
        tb.addAction(self.act_unload_all)
        tb.addSeparator()
        tb.addAction(self.act_shipyard)
        tb.addAction(self.act_hire)
        tb.addSeparator()
        tb.addAction(self.act_save)
        tb.addAction(self.act_load)
        tb.addAction(self.act_new)

        game_menu = self.menuBar().addMenu("&Game")
        for a in (self.act_new, self.act_restart, self.act_save, self.act_load):
            game_menu.addAction(a)
        game_menu.addSeparator()
        game_menu.addAction(self.act_quit)

        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self.log_dock.toggleViewAction())

    # -------------------------------------------------------------- clock
    def _tick(self):
        now = time.perf_counter()
        dt = now - self._last
        self._last = now

        if not self.paused and not self.game.over:
            self.game.advance(dt, self.time_scale)

        self._drain_log()

        self._ui_acc += dt
        if self._ui_acc >= 1.0 / 8.0:
            self._ui_acc = 0.0
            self.refresh()

        self._chart_acc += dt
        if self._chart_acc >= 0.5:
            self._chart_acc = 0.0
            self.market_tab.chart.refresh()

        if self.game.over and not self._summary_shown:
            self._summary_shown = True
            self._show_summary()

    def _drain_log(self):
        if not self.game.events:
            return
        day, clock = self.game.clock_text()
        for msg in self.game.events:
            self._log(f"[{day:>2} {clock}] {msg}")
        self.game.events.clear()

    def _log(self, text):
        self.log.appendPlainText(text)
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def sync(self):
        self._drain_log()
        self.refresh()

    # --------------------------------------------------------------- view
    def refresh(self):
        g = self.game
        day, clock = g.clock_text()
        docked = sum(1 for s in g.ships if s.travel is None)
        self.status.setText(
            f"Day {day:>2}/{DAYS}  {clock}    Cash ${g.cash:,.0f}    "
            f"NW ${g.net_worth():,.0f}\n"
            f"Fleet {docked}/{len(g.ships)} docked    Crew {g.crew}"
            + ("    PAUSED" if self.paused else "")
        )
        for tab in self.tabs:
            tab.refresh()

    # ----------------------------------------------------- tab callbacks
    def select_ship(self, index):
        self.game.set_focus(index)
        self.refresh()

    def refuel(self, index):
        self.game.refuel(index)
        self.sync()

    # ------------------------------------------------------------ actions
    def _set_paused(self, flag):
        self.paused = bool(flag)
        self.act_pause.setText("Resume" if self.paused else "Pause")
        if not self.paused:
            self._last = time.perf_counter()
        self.refresh()

    def _set_speed(self, value):
        self.time_scale = value
        idx = {1.0: 0, 2.0: 1, 4.0: 2}[value]
        if self.speed_combo.currentIndex() != idx:
            self.speed_combo.blockSignals(True)
            self.speed_combo.setCurrentIndex(idx)
            self.speed_combo.blockSignals(False)
        self._last = time.perf_counter()

    def _hire(self):
        self.game.hire()
        self.sync()

    def _open_shipyard(self):
        self.tab_widget.setCurrentWidget(self.shipyard_tab)

    def _unload_all(self):
        self.game.deliver_all()
        self.sync()

    # ------------------------------------------------------------ modals
    def _modal(self, dlg: QDialog):
        self.sim_timer.stop()
        try:
            return dlg.exec()
        finally:
            self._last = time.perf_counter()
            self.sim_timer.start()

    def jump_dialog(self, index):
        g = self.game
        ship = g.ships[index]
        if ship.travel:
            self.sync()
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{ship.name} @ {ship.loc} - pick a destination")
        lay = QVBoxLayout(dlg)
        for s in SYSTEMS:
            if s == ship.loc:
                continue
            cost = g.jump_cost(ship.loc, s)
            dur = g.travel_time(cost, ship.speed)
            b = QPushButton(f"{s}    {cost} fuel    ~{dur:.0f}s")
            b.clicked.connect(
                lambda _=False, d=dlg, dest=s: (d.done(1), g.send(index, dest)))
            lay.addWidget(b)
        self._modal(dlg)
        self.sync()

    # ------------------------------------------------------- save / load
    def _save_dialog(self):
        dlg = SaveLoadDialog("save", self)
        self._modal(dlg)
        if dlg.chosen:
            SLOT_DIR.mkdir(parents=True, exist_ok=True)
            path = slot_path(dlg.chosen)
            try:
                savemod.save(self.game, path)
                self._log(f"Saved to slot {dlg.chosen}.")
            except Exception as e:
                QMessageBox.warning(self, "Save failed", str(e))

    def _load_dialog(self):
        dlg = SaveLoadDialog("load", self)
        self._modal(dlg)
        if dlg.chosen:
            path = slot_path(dlg.chosen)
            try:
                self._set_game(savemod.load(path))
                self._log(f"Loaded slot {dlg.chosen}.")
            except Exception as e:
                QMessageBox.warning(self, "Load failed", str(e))

    def _set_game(self, game: Game):
        self.game = game
        for tab in self.tabs:
            tab.set_game(game)
        self._summary_shown = False
        self.refresh()

    def _new_game(self):
        self._set_game(Game())
        self._log("New fleet launched.")

    def _restart(self):
        self.game.reset(self.game.seed)
        for tab in self.tabs:
            tab.set_game(self.game)
        self._summary_shown = False
        self.refresh()
        self._log("Replaying the same seed.")

    # ------------------------------------------------------------ summary
    def _show_summary(self):
        self.sim_timer.stop()
        dlg = SummaryDialog(self.game, self)
        choice = dlg.exec()
        if choice == 1:
            self._set_game(Game())
        elif choice == 2:
            self.game.reset(self.game.seed)
            for tab in self.tabs:
                tab.set_game(self.game)
            self._summary_shown = False
            self.refresh()
        else:
            self.close()
            return
        self._last = time.perf_counter()
        self.sim_timer.start()
