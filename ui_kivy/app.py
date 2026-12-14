from __future__ import annotations

from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.textinput import TextInput

from core.config import (SYSTEMS, GOODS, SHIP_CLASSES, UPGRADES,
                         FACTION_NAMES, SYSTEM_COLORS, SELL_MARGIN,
                         DAYS, DAY_SECONDS)
from core.game import Game
from core.models import is_docked, shipped
from core.routes import step, go_steps
from core import save as savemod
from .widgets import StarMap, LineChart, left_label

SAVE_PATH = Path.home() / ".starfreighter" / "quicksave.json"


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


class _Tab(BoxLayout):
    def __init__(self, app, **kw):
        super().__init__(orientation="vertical", **kw)
        self.app = app

    @property
    def game(self):
        return self.app.game

    def refresh(self):
        pass


# ------------------------------------------------------------------ Fleet
class FleetTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        self._n = -1
        self.scroll = ScrollView()
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=4, padding=4)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        self.add_widget(self.scroll)
        self.cards = []

    def _rebuild(self):
        self.grid.clear_widgets()
        self.cards = []
        for i in range(len(self.game.ships)):
            box = BoxLayout(orientation="vertical", size_hint_y=None,
                            height=dp(112), spacing=2)
            desc = left_label(font_size=sp(11))
            box.add_widget(desc)
            row = BoxLayout(size_hint_y=None, height=dp(34), spacing=2)
            b_sel = Button(text="Select", font_size=sp(10))
            b_fuel = Button(text="Refuel", font_size=sp(10))
            b_jump = Button(text="Jump", font_size=sp(10))
            b_sel.bind(on_press=lambda *_, i=i: self.app.select_ship(i))
            b_fuel.bind(on_press=lambda *_, i=i: self.app.refuel_ship(i))
            b_jump.bind(on_press=lambda *_, i=i: self.app.jump_dialog(i))
            for b in (b_sel, b_fuel, b_jump):
                row.add_widget(b)
            box.add_widget(row)
            self.grid.add_widget(box)
            self.cards.append({"desc": desc, "sel": b_sel,
                               "fuel": b_fuel, "jump": b_jump})
        self._n = len(self.game.ships)

    def refresh(self):
        g = self.game
        if len(g.ships) != self._n:
            self._rebuild()
        for i, card in enumerate(self.cards):
            s = g.ships[i]
            focused = (i == g.focus)
            tr = s.travel
            if tr:
                f = min(1.0, max(0.0, (g.t - tr["start_t"]) / tr["dur"]))
                where = f"-> {tr['dest']} {f * 100:.0f}%"
            else:
                where = f"@ {s.loc}"
            ups = ", ".join(f"{UPGRADES[k]['name']} Lv{v}"
                            for k, v in s.upgrades.items()) or "none"
            card["desc"].text = (
                f"{s.name} ({s.class_name}){' ★' if focused else ''}   {where}\n"
                f"Fuel {s.fuel:.0f}/{s.tank}   Cargo {shipped(s)}/{s.cap}   "
                f"Speed x{s.speed:.2f}\nUpgrades: {ups}"
            )
            card["sel"].disabled = focused
            card["fuel"].disabled = not is_docked(s)
            card["jump"].disabled = not is_docked(s)


# ------------------------------------------------------------------ Cargo
class CargoTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        self.head = left_label(size_hint_y=None, height=dp(24),
                               font_size=sp(12), bold=True)
        self.add_widget(self.head)
        self.scroll = ScrollView()
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=3)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        self.add_widget(self.scroll)
        self.rows = {}
        for good in GOODS:
            row = BoxLayout(size_hint_y=None, height=dp(50), spacing=2)
            lbl = left_label(font_size=sp(11))
            row.add_widget(lbl)
            b1 = Button(text="Buy 1", font_size=sp(10),
                        size_hint_x=None, width=dp(52))
            bm = Button(text="Max", font_size=sp(10),
                        size_hint_x=None, width=dp(46))
            s1 = Button(text="Sell 1", font_size=sp(10),
                        size_hint_x=None, width=dp(52))
            sm = Button(text="All", font_size=sp(10),
                        size_hint_x=None, width=dp(46))
            b1.bind(on_press=lambda *_, gd=good: self._act("buy", gd, 1))
            bm.bind(on_press=lambda *_, gd=good: self._act("buy", gd, None))
            s1.bind(on_press=lambda *_, gd=good: self._act("sell", gd, 1))
            sm.bind(on_press=lambda *_, gd=good: self._act("sell", gd, None))
            for b in (b1, bm, s1, sm):
                row.add_widget(b)
            self.grid.add_widget(row)
            self.rows[good] = {"lbl": lbl, "b1": b1, "bm": bm,
                               "s1": s1, "sm": sm}
        self.foot = left_label(size_hint_y=None, height=dp(22), font_size=sp(11))
        self.add_widget(self.foot)

    def _act(self, kind, good, qty):
        getattr(self.game, kind)(good, qty)
        self.app.sync()

    def refresh(self):
        g = self.game
        s = g.focus_ship
        docked = is_docked(s)
        self.head.text = (f"{s.name} @ {s.loc}" if docked
                          else f"{s.name} in transit - no trading")
        m = g.markets[s.loc]
        for good, row in self.rows.items():
            p = m[good]
            row["lbl"].text = (f"{good}  ${p:,.0f}  sell ${p * SELL_MARGIN:,.0f}   "
                               f"({s.cargo[good]} aboard)")
            for b in (row["b1"], row["bm"], row["s1"], row["sm"]):
                b.disabled = (not docked) or g.over
        self.foot.text = (f"Cargo {shipped(s)}/{s.cap}   "
                          f"Space {s.cap - shipped(s)}   Cash ${g.cash:,.0f}")


# ----------------------------------------------------------------- Market
class MarketTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        note = left_label(size_hint_y=None, height=dp(18), font_size=sp(10),
                          color=(0.55, 0.65, 0.8, 1))
        note.text = "Green = cheapest, red = dearest, ? = uncharted. You sell at 90%."
        self.add_widget(note)

        self.grid = GridLayout(cols=len(SYSTEMS) + 1, size_hint_y=None,
                               spacing=1, padding=2)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.cells = {}
        self.grid.add_widget(Label(text="", font_size=sp(10)))
        for s in SYSTEMS:
            self.grid.add_widget(Label(text=s, font_size=sp(10), bold=True,
                                       color=SYSTEM_COLORS[s]))
        for gd in GOODS:
            self.grid.add_widget(Label(text=gd, font_size=sp(10)))
            for s in SYSTEMS:
                lab = Label(text="", font_size=sp(10))
                self.cells[(s, gd)] = lab
                self.grid.add_widget(lab)
        self.add_widget(self.grid)

        self.chart = LineChart(size_hint=(1, 1))
        self.add_widget(self.chart)
        brow = BoxLayout(size_hint_y=None, height=dp(30), spacing=2)
        for gd in GOODS:
            b = Button(text=gd, font_size=sp(11))
            b.bind(on_press=lambda *_, g=gd: self._render(g))
            brow.add_widget(b)
        self.add_widget(brow)

        self._good = "ore"
        self._n = 0
        self._render("ore")

    def _series(self, good):
        g = self.game
        series = []
        for s in SYSTEMS:
            if s not in g.explored:
                continue
            pts = g.history[s][good]
            if pts:
                series.append({"name": s, "color": SYSTEM_COLORS[s],
                               "points": pts})
        return series

    def _render(self, good):
        self._good = good
        self.chart.set_data(f"{good} - price by system", self._series(good))

    def refresh(self):
        g = self.game
        for s in SYSTEMS:
            for gd in GOODS:
                lab = self.cells[(s, gd)]
                if s not in g.explored:
                    lab.text = "?"
                    lab.color = (0.45, 0.45, 0.45, 1)
                    continue
                lab.text = f"${g.markets[s][gd]:,.0f}"
                vals = [g.markets[x][gd] for x in SYSTEMS if x in g.explored]
                p = g.markets[s][gd]
                lab.color = ((0.45, 1, 0.55, 1) if p == min(vals)
                             else (1, 0.55, 0.55, 1) if p == max(vals)
                             else (1, 1, 1, 1))
        self._n += 1
        if self._n % 4 == 0:
            self._render(self._good)


# ------------------------------------------------------------- Contracts
class ContractsTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        self.rep = left_label(size_hint_y=None, height=dp(20),
                              font_size=sp(10), color=(0.65, 0.75, 0.9, 1))
        self.add_widget(self.rep)
        self.scroll = ScrollView()
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=3, padding=3)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.scroll.add_widget(self.grid)
        self.add_widget(self.scroll)
        self._sig = None
        self.offer_rows = []
        self.active_rows = []
        self.b_unload = None
        self.hint = None

    def _hdr(self, text):
        return left_label(text, size_hint_y=None, height=dp(20),
                          font_size=sp(11), bold=True,
                          color=(0.55, 0.75, 1, 1))

    def _signature(self, here):
        g = self.game
        board = g.offers.get(here, []) if here else []
        return (here,
                tuple((c.good, c.dest, c.qty, c.pay, round(c.due_t, 2))
                      for c in board),
                tuple((c.good, c.dest, c.qty, c.delivered, c.pay)
                      for c in g.active))

    def _rebuild(self, here):
        g = self.game
        self.grid.clear_widgets()
        self.offer_rows = []
        self.active_rows = []
        board = g.offers.get(here, []) if here else []

        self.grid.add_widget(self._hdr(
            f"OFFERS - {here}" if here else "OFFERS - dock to view"))
        if not board:
            self.grid.add_widget(left_label("No offers posted.", font_size=sp(11),
                                            size_hint_y=None, height=dp(22),
                                            color=(0.6, 0.6, 0.6, 1)))
        for i, c in enumerate(board):
            row = BoxLayout(size_hint_y=None, height=dp(42), spacing=2)
            lbl = left_label(font_size=sp(11))
            row.add_widget(lbl)
            b = Button(text="Accept", font_size=sp(10), size_hint_x=None,
                       width=dp(68))
            b.bind(on_press=lambda *_, i=i: self._accept(i))
            row.add_widget(b)
            self.grid.add_widget(row)
            self.offer_rows.append({"lbl": lbl, "btn": b})

        self.grid.add_widget(self._hdr("ACTIVE CONTRACTS"))
        if not g.active:
            self.grid.add_widget(left_label("No active contracts yet.",
                                            font_size=sp(11),
                                            size_hint_y=None, height=dp(22),
                                            color=(0.6, 0.6, 0.6, 1)))
        for i, c in enumerate(g.active):
            row = BoxLayout(size_hint_y=None, height=dp(42), spacing=2)
            lbl = left_label(font_size=sp(11))
            row.add_widget(lbl)
            bd = Button(text="Deliver", font_size=sp(10), size_hint_x=None,
                        width=dp(62))
            bd.bind(on_press=lambda *_, i=i: self._deliver(i))
            row.add_widget(bd)
            bx = Button(text="Drop", font_size=sp(10), size_hint_x=None,
                        width=dp(48))
            bx.bind(on_press=lambda *_, i=i: self._drop(i))
            row.add_widget(bx)
            self.grid.add_widget(row)
            self.active_rows.append({"lbl": lbl, "deliver": bd, "drop": bx})

        self.b_unload = Button(text="Unload all here", font_size=sp(11),
                               size_hint_y=None, height=dp(36))
        self.b_unload.bind(on_press=lambda *_: self._unload_all())
        self.grid.add_widget(self.b_unload)

        self.hint = left_label(size_hint_y=None, height=dp(20),
                               font_size=sp(10), color=(0.55, 0.65, 0.8, 1))
        self.grid.add_widget(self.hint)

    def _accept(self, i):
        self.game.accept(i)
        self.app.sync()

    def _deliver(self, i):
        self.game.deliver(i)
        self.app.sync()

    def _drop(self, i):
        self.game.abandon(i)
        self.app.sync()

    def _unload_all(self):
        self.game.deliver_all()
        self.app.sync()

    def refresh(self):
        g = self.game
        s = g.focus_ship
        here = s.loc if is_docked(s) else None
        self.rep.text = "Reputation:   " + "   ".join(
            f"{n} {g.rep.get(n, 0):+d}" for n in FACTION_NAMES)

        sig = self._signature(here)
        if sig != self._sig:
            self._sig = sig
            self._rebuild(here)

        board = g.offers.get(here, []) if here else []
        for i, c in enumerate(board):
            if i >= len(self.offer_rows):
                break
            left = max(0.0, (c.due_t - g.t) / DAY_SECONDS)
            self.offer_rows[i]["lbl"].text = (
                f"{c.qty} {c.good} -> {c.dest}  ${c.pay:,.0f}   {left:0.1f}d")
            self.offer_rows[i]["btn"].disabled = (not here) or g.over

        for i, c in enumerate(g.active):
            if i >= len(self.active_rows):
                break
            left = max(0.0, (c.due_t - g.t) / DAY_SECONDS)
            ready = g.ship_for_contract(c) is not None
            self.active_rows[i]["lbl"].text = (
                f"{c.good} x{c.qty} -> {c.dest}  {c.delivered}/{c.qty}  "
                f"${c.pay:,.0f}  {left:0.1f}d  "
                f"{'READY' if ready else 'need cargo'}")
            self.active_rows[i]["deliver"].disabled = (not ready) or g.over
            self.active_rows[i]["drop"].disabled = g.over

        batch = g.unloadable_here()
        if self.b_unload is not None:
            self.b_unload.disabled = (not batch) or g.over
        if self.hint is not None:
            self.hint.text = (f"{len(batch)} contracts unloadable here"
                              if len(batch) > 1 else "")


# -------------------------------------------------------------------- Map
class MapTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        self.hint = left_label(size_hint_y=None, height=dp(22),
                               font_size=sp(10), color=(0.55, 0.65, 0.8, 1))
        self.map = StarMap(app.game, on_jump=self._jump)
        self.add_widget(self.hint)
        self.add_widget(self.map)

    def _jump(self, name):
        self.game.send(self.game.focus, name)
        self.app.sync()

    def refresh(self):
        g = self.game
        if self.map.game is not g:
            self.map.game = g
        self.map.redraw()
        where = "in transit" if g.focus_ship.travel else f"at {g.focus_ship.loc}"
        self.hint.text = (f"Focused: {g.focus_ship.name} ({where}) - "
                          f"tap a system to dispatch")


# ---------------------------------------------------------------- Shipyard
class ShipyardTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        self.head = left_label(size_hint_y=None, height=dp(24),
                               font_size=sp(12), bold=True)
        self.stats = left_label(size_hint_y=None, height=dp(40),
                                font_size=sp(11))
        self.add_widget(self.head)
        self.add_widget(self.stats)

        self.up_buttons = {}
        urow = BoxLayout(size_hint_y=None, height=dp(40), spacing=2)
        for key in UPGRADES:
            b = Button(text=UPGRADES[key]["name"], font_size=sp(10))
            b.bind(on_press=lambda *_, k=key: self._upgrade(k))
            urow.add_widget(b)
            self.up_buttons[key] = b
        self.add_widget(urow)

        self.class_buttons = {}
        crow = BoxLayout(size_hint_y=None, height=dp(40), spacing=2)
        for key, spec in SHIP_CLASSES.items():
            b = Button(text=f"{spec['name']} ${spec['cost']:,}",
                       font_size=sp(10))
            b.bind(on_press=lambda *_, k=key: self._buy(k))
            crow.add_widget(b)
            self.class_buttons[key] = b
        self.add_widget(crow)

        self.note = left_label(size_hint_y=None, height=dp(20),
                               font_size=sp(10), color=(0.55, 0.65, 0.8, 1))
        self.add_widget(self.note)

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
        self.head.text = f"{s.name}  ·  {s.class_name}  ({state})"
        ups = ", ".join(f"{UPGRADES[k]['name']} Lv{v}"
                        for k, v in s.upgrades.items()) or "none"
        self.stats.text = (f"Cap {s.cap}   Tank {s.tank}   Speed x{s.speed:.2f}\n"
                           f"Upgrades: {ups}")
        for key, spec in UPGRADES.items():
            lvl = s.upgrades.get(key, 0)
            b = self.up_buttons[key]
            b.text = f"{spec['name']} Lv{lvl}/{spec['max']} ${spec['cost']:,}"
            b.disabled = (lvl >= spec["max"] or g.cash < spec["cost"] or g.over)
        for key, spec in SHIP_CLASSES.items():
            self.class_buttons[key].disabled = (g.cash < spec["cost"] or g.over)
        self.note.text = f"Cash ${g.cash:,.0f}   New ships spawn at {s.loc}."


# ------------------------------------------------------------------ Route
class RouteTab(_Tab):
    def __init__(self, app):
        super().__init__(app)
        self.head = left_label(size_hint_y=None, height=dp(22),
                               font_size=sp(11), bold=True)
        self.add_widget(self.head)

        self.scroll = ScrollView()
        self.steps_grid = GridLayout(cols=1, size_hint_y=None, spacing=2)
        self.steps_grid.bind(minimum_height=self.steps_grid.setter("height"))
        self.scroll.add_widget(self.steps_grid)
        self.add_widget(self.scroll)

        r1 = BoxLayout(size_hint_y=None, height=dp(36), spacing=2)
        self.dest = Spinner(text=list(SYSTEMS)[0], values=list(SYSTEMS),
                            font_size=sp(10))
        r1.add_widget(self.dest)
        b_lane = Button(text="Go lane", font_size=sp(10))
        b_lane.bind(on_press=lambda *_: self._add_go(True))
        r1.add_widget(b_lane)
        b_dir = Button(text="Go direct", font_size=sp(10))
        b_dir.bind(on_press=lambda *_: self._add_go(False))
        r1.add_widget(b_dir)
        self.add_widget(r1)

        r2 = BoxLayout(size_hint_y=None, height=dp(36), spacing=2)
        self.good = Spinner(text=list(GOODS)[0], values=list(GOODS),
                            font_size=sp(10))
        r2.add_widget(self.good)
        self.qty = TextInput(text="0", input_filter="int",
                             multiline=False, font_size=sp(11))
        r2.add_widget(self.qty)
        b_buy = Button(text="Add buy", font_size=sp(10))
        b_buy.bind(on_press=lambda *_: self._add_trade("buy"))
        r2.add_widget(b_buy)
        b_sell = Button(text="Add sell", font_size=sp(10))
        b_sell.bind(on_press=lambda *_: self._add_trade("sell"))
        r2.add_widget(b_sell)
        self.add_widget(r2)

        r3 = BoxLayout(size_hint_y=None, height=dp(36), spacing=2)
        b_del = Button(text="Add deliver", font_size=sp(10))
        b_del.bind(on_press=lambda *_: self._add_step(step("deliver")))
        b_ref = Button(text="Add refuel", font_size=sp(10))
        b_ref.bind(on_press=lambda *_: self._add_step(step("refuel")))
        b_undo = Button(text="Remove last", font_size=sp(10))
        b_undo.bind(on_press=lambda *_: self._remove_last())
        b_clear = Button(text="Clear", font_size=sp(10))
        b_clear.bind(on_press=lambda *_: self._clear())
        b_retry = Button(text="Retry", font_size=sp(10))
        b_retry.bind(on_press=lambda *_: self._retry())
        for b in (b_del, b_ref, b_undo, b_clear, b_retry):
            r3.add_widget(b)
        self.add_widget(r3)

        r4 = BoxLayout(size_hint_y=None, height=dp(40), spacing=2)
        b_start = Button(text="Enact route", font_size=sp(11))
        b_start.bind(on_press=lambda *_: self._start())
        b_stop = Button(text="Stop route", font_size=sp(11))
        b_stop.bind(on_press=lambda *_: self._stop())
        r4.add_widget(b_start)
        r4.add_widget(b_stop)
        self.add_widget(r4)

        self.fuel_lbl = left_label(size_hint_y=None, height=dp(20),
                                   font_size=sp(10), color=(0.6, 0.7, 0.85, 1))
        self.blocked_lbl = left_label(size_hint_y=None, height=dp(20),
                                      font_size=sp(10), color=(1, 0.6, 0.35, 1))
        self.add_widget(self.fuel_lbl)
        self.add_widget(self.blocked_lbl)

        self._sig = None

    def _add_go(self, lanes):
        ship = self.game.focus_ship
        dest = self.dest.text
        if lanes and dest != ship.loc:
            for st in go_steps(ship.loc, dest, True):
                self.game.add_plan_step(self.game.focus, st)
            self.app.sync()
        else:
            self._add_step(step("go", dest))

    def _add_trade(self, kind):
        try:
            q = int(self.qty.text or 0)
        except ValueError:
            q = 0
        self._add_step(step(kind, self.good.text, q))

    def _add_step(self, st):
        self.game.add_plan_step(self.game.focus, st)
        self.app.sync()

    def _remove(self, i):
        self.game.remove_plan_step(self.game.focus, i)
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

    def _sig_now(self, ship):
        return (tuple((s.get("kind"), s.get("arg"), int(s.get("qty", 0)))
                      for s in ship.plan),
                ship.plan_i, bool(ship.plan_blocked), ship.plan_active)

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
        self.head.text = f"Route for {ship.name} @ {ship.loc}   [{state}]"

        sig = self._sig_now(ship)
        if sig != self._sig:
            self._sig = sig
            self.steps_grid.clear_widgets()
            for i, st in enumerate(plan):
                row = BoxLayout(size_hint_y=None, height=dp(34), spacing=2)
                row.add_widget(Label(text=str(i + 1), font_size=sp(10),
                                     size_hint_x=None, width=dp(22)))
                row.add_widget(left_label(_fmt_step(st), font_size=sp(11)))
                if i < ship.plan_i:
                    stat = "done"
                elif i == ship.plan_i:
                    stat = "blocked" if ship.plan_blocked else "next"
                else:
                    stat = ""
                row.add_widget(Label(text=stat, font_size=sp(10),
                                     size_hint_x=None, width=dp(56)))
                bx = Button(text="X", font_size=sp(10),
                            size_hint_x=None, width=dp(30))
                bx.bind(on_press=lambda *_, i=i: self._remove(i))
                row.add_widget(bx)
                self.steps_grid.add_widget(row)

        est = g.plan_fuel_estimate(g.focus)
        msg = (f"Fuel {ship.fuel}/{ship.tank}   plan needs {est['total']}   "
               f"off-lane: {est['offlane']}")
        if not est["ok"]:
            msg += "   NOT ENOUGH FUEL - add a refuel step"
        self.fuel_lbl.text = msg
        self.blocked_lbl.text = (f"BLOCKED: {ship.plan_blocked}"
                                 if ship.plan_blocked else "")


# ---------------------------------------------------------------- GameApp
class GameApp(App):
    title = "Star Freighter"

    def __init__(self, game=None, **kw):
        super().__init__(**kw)
        self.game = game if game is not None else Game()

    def build(self):
        self.user_paused = False
        self.time_scale = 1.0
        self.popup_count = 0
        self.over_popup = None
        self.ui_acc = 0.0

        try:
            Window.bind(on_key_down=self._on_key)
        except Exception:
            pass

        root = BoxLayout(orientation="vertical", padding=6, spacing=4)

        self.status = left_label(size_hint_y=None, height=dp(40),
                                 font_size=sp(12))
        root.add_widget(self.status)

        self.note = left_label("Buy low, fly, sell high - or run contracts.",
                               size_hint_y=None, height=dp(22),
                               font_size=sp(11), color=(0.65, 0.95, 0.70, 1))
        root.add_widget(self.note)

        bar = BoxLayout(size_hint_y=None, height=dp(34), spacing=2)
        self.btn_pause = Button(text="Pause", font_size=sp(11))
        self.btn_pause.bind(on_press=lambda *_: self.toggle_pause())
        self.btn_speed = Button(text="x1", font_size=sp(11))
        self.btn_speed.bind(on_press=lambda *_: self.cycle_speed())
        bar.add_widget(self.btn_pause)
        bar.add_widget(self.btn_speed)
        for text, cb in (("Save", self.quicksave), ("Load", self.quickload),
                         ("Restart", self.restart)):
            b = Button(text=text, font_size=sp(11))
            b.bind(on_press=lambda *_, cb=cb: cb())
            bar.add_widget(b)
        root.add_widget(bar)

        self.tabs = [FleetTab(self), CargoTab(self), MarketTab(self),
                     ContractsTab(self), MapTab(self), ShipyardTab(self),
                     RouteTab(self)]
        names = ["Fleet", "Cargo", "Market", "Contracts", "Map",
                 "Shipyard", "Route"]
        panel = TabbedPanel(do_default_tab=False, tab_width=dp(66))
        for name, tab in zip(names, self.tabs):
            item = TabbedPanelItem(text=name)
            item.add_widget(tab)
            panel.add_widget(item)
        self.panel = panel
        root.add_widget(panel)

        self.ev = Clock.schedule_interval(self.frame, 1 / 60.0)
        self.refresh_all()
        return root

    def on_stop(self):
        Clock.unschedule(self.ev)

    def on_pause(self):
        self.user_paused = True
        return True

    def on_resume(self):
        self.game.sim_acc = 0.0

    @property
    def is_paused(self):
        return self.user_paused or self.popup_count > 0

    def frame(self, dt):
        g = self.game
        if not self.is_paused and not g.over:
            g.advance(dt, self.time_scale)
        self._drain_events()
        self.ui_acc += dt
        if self.ui_acc >= 1.0 / 8.0:
            self.ui_acc = 0.0
            self.refresh_all()
        if g.over and self.over_popup is None:
            self.game_over()

    def _drain_events(self):
        if self.game.events:
            for msg in self.game.events:
                self.note.text = msg
            self.game.events.clear()

    def sync(self):
        self._drain_events()
        self.refresh_all()

    def refresh_all(self):
        g = self.game
        day, clock = g.clock_text()
        docked = sum(1 for s in g.ships if is_docked(s))
        self.status.text = (
            f"Day {day:>2}/{DAYS}  {clock}    ${g.cash:,.0f}    "
            f"NW ${g.net_worth():,.0f}\n"
            f"Fleet {docked}/{len(g.ships)} docked    Crew {g.crew}"
            + ("    PAUSED" if self.user_paused else "")
        )
        for tab in self.tabs:
            tab.refresh()

    def toggle_pause(self):
        self.user_paused = not self.user_paused
        self.btn_pause.text = "Resume" if self.user_paused else "Pause"

    def cycle_speed(self):
        self.time_scale = {1.0: 2.0, 2.0: 4.0, 4.0: 1.0}[self.time_scale]
        self.btn_speed.text = f"x{self.time_scale:g}"

    def _on_key(self, window, key, scancode, codepoint, modifiers):
        if key == 32:
            self.toggle_pause()
            return True
        if key in (49, 50, 51):
            self.time_scale = {49: 1.0, 50: 2.0, 51: 4.0}[key]
            self.btn_speed.text = f"x{self.time_scale:g}"
            return True
        return False

    # -------------------------------------------------------- tab helpers
    def select_ship(self, i):
        self.game.set_focus(i)
        self.refresh_all()

    def refuel_ship(self, i):
        self.game.refuel(i)
        self.sync()

    def send_ship(self, i, dest):
        self.game.send(i, dest)
        self.sync()

    # ------------------------------------------------------------- popups
    def open_popup(self, popup):
        self.popup_count += 1
        popup.bind(on_dismiss=lambda *_: self._popup_closed())
        popup.open()

    def _popup_closed(self):
        self.popup_count = max(0, self.popup_count - 1)

    def jump_dialog(self, index):
        g = self.game
        ship = g.ships[index]
        if ship.travel:
            self.note.text = f"{ship.name} is already under way."
            return
        box = BoxLayout(orientation="vertical", spacing=2)
        popup = Popup(title=f"{ship.name} @ {ship.loc} - pick a destination",
                      content=box, size_hint=(0.85, 0.7))
        for s in SYSTEMS:
            if s == ship.loc:
                continue
            cost = g.jump_cost(ship.loc, s)
            dur = g.travel_time(cost, ship.speed)
            b = Button(text=f"{s}   {cost} fuel   ~{dur:.0f}s",
                       font_size=sp(12), size_hint_y=None, height=dp(42))
            b.bind(on_press=lambda *_, d=s: (self.send_ship(index, d),
                                             popup.dismiss()))
            box.add_widget(b)
        self.open_popup(popup)

    def game_over(self):
        if self.over_popup is not None:
            return
        g = self.game
        s = g.summary()
        box = BoxLayout(orientation="vertical", spacing=6)
        box.add_widget(Label(text=f"{s['reason']}\n\n"
                                  f"Net worth ${s['net_worth']:,.0f}\n"
                                  f"Rank: {g.rank()}\n"
                                  f"Day {s['day']}/{s['days_total']}"))
        btn = Button(text="New fleet", size_hint_y=None, height=dp(44))
        box.add_widget(btn)
        popup = Popup(title="Voyage over", content=box,
                      size_hint=(0.8, 0.45), auto_dismiss=False)
        btn.bind(on_press=lambda *_: (popup.dismiss(), self.restart()))
        self.over_popup = popup
        popup.bind(on_dismiss=lambda *_: setattr(self, "over_popup", None))
        self.open_popup(popup)

    def restart(self):
        if self.over_popup is not None:
            try:
                self.over_popup.dismiss()
            except Exception:
                pass
            self.over_popup = None
        self.game.reset()
        self.user_paused = False
        self.time_scale = 1.0
        self.popup_count = 0
        self.ui_acc = 0.0
        self.btn_pause.text = "Pause"
        self.btn_speed.text = "x1"
        self.refresh_all()

    # ------------------------------------------------------------ quick save
    def quicksave(self):
        try:
            SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
            savemod.save(self.game, SAVE_PATH)
            self.note.text = f"Saved to {SAVE_PATH}."
        except Exception as e:
            self.note.text = f"Save failed: {e}"

    def quickload(self):
        if not SAVE_PATH.exists():
            self.note.text = "No quicksave found."
            return
        try:
            self.game = savemod.load(SAVE_PATH)
        except Exception as e:
            self.note.text = f"Load failed: {e}"
            return
        self.refresh_all()
        self.note.text = "Quicksave loaded."


if __name__ == "__main__":
    GameApp().run()
