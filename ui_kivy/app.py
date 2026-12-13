from __future__ import annotations
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup

from core.config import (SYSTEMS, GOODS, SHIP_COST, CREW_COST, SELL_MARGIN,
                         DAYS, DAY_SECONDS, UI_HZ)
from core.game import Game
from core.models import is_docked, shipped
from core import save as savemod
from .widgets import StarMap, LineChart, left_label

SAVE_PATH = Path.home() / ".starfreighter" / "quicksave.json"


class GameApp(App):
    title = "Star Freighter"

    def __init__(self, game: Game | None = None, **kw):
        super().__init__(**kw)
        self.game = game if game is not None else Game()

    # -------------------------------------------------------------- setup
    def build(self):
        self.user_paused = False
        self.time_scale = 1.0
        self.popup_count = 0
        self.over_popup = None
        self.ui_acc = 0.0
        self.structure_key = None
        self.ui = {"ships": [], "goods": {}, "offers": [], "active": []}

        try:
            Window.minimum_width, Window.minimum_height = 900, 600
        except Exception:
            pass

        root = BoxLayout(orientation="vertical", padding=6, spacing=5)

        self.status = left_label(size_hint_y=None, height="40dp", font_size="12sp")
        root.add_widget(self.status)

        self.note_lbl = left_label("Buy low, fly, sell high - or run contracts.",
                                   size_hint_y=None, height="22dp", font_size="11sp",
                                   color=(0.65, 0.95, 0.70, 1))
        root.add_widget(self.note_lbl)

        self.body = ScrollView()
        self.grid = GridLayout(cols=1, size_hint_y=None, spacing=4)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.body.add_widget(self.grid)
        root.add_widget(self.body)

        nav_scroll = ScrollView(size_hint_y=None, height="224dp", do_scroll_x=False)
        nav = GridLayout(cols=2, size_hint_y=None, spacing=4)
        nav.bind(minimum_height=nav.setter("height"))

        self.btn_pause = Button(text="Pause", size_hint_y=None, height="40dp",
                                on_press=lambda b: self.toggle_pause())
        self.btn_speed = Button(text="x1", size_hint_y=None, height="40dp",
                                on_press=lambda b: self.cycle_speed())
        nav.add_widget(self.btn_pause)
        nav.add_widget(self.btn_speed)

        actions = [
            ("Jump (focused ship)", lambda: self.jump_dialog(self.game.focus)),
            ("Refuel (focused ship)", lambda: self.refuel_ship(self.game.focus)),
            ("Map", self.show_map),
            ("Prices", self.show_prices),
            ("History", self.show_charts),
            (f"Buy hauler (${SHIP_COST})", self.buy_ship),
            (f"Hire crew (${CREW_COST})", self.hire),
            ("Save", self.save_game),
            ("Load", self.load_game),
            ("Restart", self.restart),
        ]
        for text, cb in actions:
            nav.add_widget(Button(text=text, size_hint_y=None, height="40dp",
                                  font_size="12sp",
                                  on_press=lambda b, cb=cb: cb()))

        nav_scroll.add_widget(nav)
        root.add_widget(nav_scroll)

        try:
            Window.bind(on_key_down=self._on_key)
        except Exception:
            pass
        self.ev = Clock.schedule_interval(self.frame, 1 / 60.0)
        self.refresh_ui()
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

    # -------------------------------------------------------------- clock
    def frame(self, dt):
        g = self.game
        if not self.is_paused and not g.over:
            g.advance(dt, self.time_scale)
        self._drain_events()
        self.ui_acc += dt
        if self.ui_acc >= 1.0 / UI_HZ:
            self.ui_acc = 0.0
            self.refresh_ui()
        if g.over and self.over_popup is None:
            self.game_over()

    def _drain_events(self):
        if self.game.events:
            for msg in self.game.events:
                self.note_lbl.text = msg
            self.game.events.clear()

    def toggle_pause(self):
        self.user_paused = not self.user_paused
        self.btn_pause.text = "Resume" if self.user_paused else "Pause"

    def cycle_speed(self):
        self.time_scale = {1.0: 2.0, 2.0: 4.0, 4.0: 1.0}[self.time_scale]
        self.btn_speed.text = f"x{self.time_scale:g}"

    def _close_popup(self):
        for child in list(Window.children):
            if isinstance(child, Popup):
                child.dismiss()
                return

    def _on_key(self, window, key, scancode, codepoint, modifiers):
        if key == 27:                       # Esc
            self._close_popup()
            return True
        if self.popup_count:
            return False
        if key == 32:                       # Space
            self.toggle_pause()
            return True
        if key in (49, 50, 51):             # 1 / 2 / 3
            self.time_scale = {49: 1.0, 50: 2.0, 51: 4.0}[key]
            self.btn_speed.text = f"x{self.time_scale:g}"
            return True
        if key == 9:                        # Tab
            g = self.game
            g.set_focus((g.focus + 1) % len(g.ships))
            self.refresh_ui()
            return True
        if codepoint == "j":
            self.jump_dialog(self.game.focus); return True
        if codepoint == "m":
            self.show_map(); return True
        if codepoint == "p":
            self.show_prices(); return True
        if codepoint == "h":
            self.show_charts(); return True
        if codepoint == "s" and "ctrl" in modifiers:
            self.save_game(); return True
        if codepoint == "o" and "ctrl" in modifiers:
            self.load_game(); return True
        return False

    # ---------------------------------------------------------- persistence
    def save_game(self):
        try:
            SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
            savemod.save(self.game, SAVE_PATH)
            self.note(f"Saved to {SAVE_PATH}.")
        except Exception as e:
            self.note(f"Save failed: {e}")

    def load_game(self):
        if not SAVE_PATH.exists():
            self.note("No quicksave found.")
            return
        try:
            self.game = savemod.load(SAVE_PATH)
        except Exception as e:
            self.note(f"Load failed: {e}")
            return
        self.structure_key = None
        self.user_paused = False
        self.time_scale = 1.0
        self.over_popup = None
        self.popup_count = 0
        self.btn_pause.text = "Pause"
        self.btn_speed.text = "x1"
        self.note("Loaded quicksave.")
        self.refresh_ui()

    # -------------------------------------------------------------- fleet
    def send_ship(self, index, dest):
        self.game.send(index, dest)
        self.refresh_ui()

    def refuel_ship(self, index):
        self.game.refuel(index)
        self.refresh_ui()

    def set_focus(self, index):
        self.game.set_focus(index)
        self.refresh_ui()

    # -------------------------------------------------------------- trade
    def buy(self, good, want=None):
        self.game.buy(good, want)
        self.refresh_ui()

    def sell(self, good, want=None):
        self.game.sell(good, want)
        self.refresh_ui()

    # ---------------------------------------------------------- contracts
    def accept(self, index):
        self.game.accept(index)
        self.refresh_ui()

    def abandon(self, index):
        self.game.abandon(index)
        self.refresh_ui()

    def deliver(self, index):
        self.game.deliver(index)
        self.refresh_ui()

    # -------------------------------------------------------------- staff
    def hire(self):
        self.game.hire()
        self.refresh_ui()

    def buy_ship(self):
        self.game.buy_ship()
        self.refresh_ui()

    # --------------------------------------------------------------- view
    def note(self, text):
        self.note_lbl.text = text

    def clock_text(self):
        return self.game.clock_text()

    def refresh_ui(self):
        g = self.game
        ship = g.focus_ship
        here = ship.loc if is_docked(ship) else None
        key = (len(g.ships),
               len(g.offers.get(here, [])) if here else 0,
               len(g.active), g.focus, here)
        if key != self.structure_key:
            self.structure_key = key
            self.rebuild_body()
        self.update_texts()

    def section(self, text):
        return left_label(text, size_hint_y=None, height="20dp",
                          font_size="11sp", bold=True, color=(0.55, 0.75, 1, 1))

    def rebuild_body(self):
        g = self.game
        self.grid.clear_widgets()
        self.ui = {"ships": [], "goods": {}, "offers": [], "active": []}

        # ---- FLEET ----
        self.grid.add_widget(self.section("FLEET"))
        for i, ship in enumerate(g.ships):
            row = BoxLayout(size_hint_y=None, height="44dp", spacing=3)
            lbl = left_label(font_size="11sp")
            row.add_widget(lbl)
            b_use = Button(text="Use", font_size="10sp", size_hint_x=None, width="46dp",
                           on_press=lambda b, i=i: self.set_focus(i))
            b_fuel = Button(text="Fuel", font_size="10sp", size_hint_x=None, width="48dp",
                            on_press=lambda b, i=i: self.refuel_ship(i))
            b_go = Button(text="Go", font_size="10sp", size_hint_x=None, width="42dp",
                          on_press=lambda b, i=i: self.jump_dialog(i))
            for b in (b_use, b_fuel, b_go):
                row.add_widget(b)
            self.grid.add_widget(row)
            self.ui["ships"].append({"label": lbl, "use": b_use,
                                     "fuel": b_fuel, "go": b_go})

        # ---- MARKET ----
        self.grid.add_widget(self.section("MARKET"))
        self.market_head = left_label(size_hint_y=None, height="20dp", font_size="11sp")
        self.grid.add_widget(self.market_head)

        for good in GOODS:
            row = BoxLayout(size_hint_y=None, height="50dp", spacing=3)
            lbl = left_label(font_size="11sp")
            row.add_widget(lbl)
            b1 = Button(text="Buy 1", font_size="10sp", size_hint_x=None, width="48dp",
                        on_press=lambda b, gd=good: self.buy(gd, 1))
            bm = Button(text="Max", font_size="10sp", size_hint_x=None, width="44dp",
                        on_press=lambda b, gd=good: self.buy(gd))
            s1 = Button(text="Sell 1", font_size="10sp", size_hint_x=None, width="48dp",
                        on_press=lambda b, gd=good: self.sell(gd, 1))
            sm = Button(text="All", font_size="10sp", size_hint_x=None, width="44dp",
                        on_press=lambda b, gd=good: self.sell(gd))
            for b in (b1, bm, s1, sm):
                row.add_widget(b)
            self.grid.add_widget(row)
            self.ui["goods"][good] = {"label": lbl, "b1": b1, "bm": bm,
                                      "s1": s1, "sm": sm}

        # ---- OFFERS HERE ----
        ship = g.focus_ship
        here = ship.loc if is_docked(ship) else None
        self.grid.add_widget(self.section(
            f"OFFERS - {here}" if here else "OFFERS - dock to view"))

        if here:
            board = g.offers[here]
            if not board:
                self.grid.add_widget(left_label("No offers posted.",
                                                size_hint_y=None, height="24dp",
                                                font_size="11sp",
                                                color=(0.65, 0.65, 0.65, 1)))
            for i, c in enumerate(board):
                row = BoxLayout(size_hint_y=None, height="44dp", spacing=3)
                lbl = left_label(font_size="11sp")
                row.add_widget(lbl)
                btn = Button(text="Accept", font_size="10sp",
                             size_hint_x=None, width="66dp")
                btn.bind(on_press=lambda b, i=i: self.accept(i))
                row.add_widget(btn)
                self.grid.add_widget(row)
                self.ui["offers"].append({"label": lbl, "btn": btn})

        # ---- ACTIVE ----
        self.grid.add_widget(self.section("ACTIVE CONTRACTS"))
        if not g.active:
            self.grid.add_widget(left_label("No jobs accepted yet.",
                                            size_hint_y=None, height="24dp",
                                            font_size="11sp",
                                            color=(0.65, 0.65, 0.65, 1)))
        for i, c in enumerate(g.active):
            row = BoxLayout(size_hint_y=None, height="44dp", spacing=3)
            lbl = left_label(font_size="11sp")
            row.add_widget(lbl)
            d = Button(text="Deliver", font_size="10sp",
                       size_hint_x=None, width="66dp")
            d.bind(on_press=lambda b, i=i: self.deliver(i))
            row.add_widget(d)
            x = Button(text="Drop", font_size="10sp", size_hint_x=None, width="48dp")
            x.bind(on_press=lambda b, i=i: self.abandon(i))
            row.add_widget(x)
            self.grid.add_widget(row)
            self.ui["active"].append({"label": lbl, "deliver": d, "drop": x})

    def update_texts(self):
        g = self.game
        day, clock = g.clock_text()
        docked = sum(1 for s in g.ships if is_docked(s))
        self.status.text = (
            f"Day {day}/{DAYS}  {clock}    ${g.cash:,.0f}    "
            f"NW ${g.net_worth():,.0f}\n"
            f"Fleet {docked}/{len(g.ships)} docked    Crew {g.crew}"
            + ("    PAUSED" if self.user_paused else "")
        )

        for i, ship in enumerate(g.ships):
            ui = self.ui["ships"][i]
            tr = ship.travel
            if tr:
                prog = min(1.0, max(0.0, (g.t - tr["start_t"]) / tr["dur"]))
                where = f"-> {tr['dest']} {prog * 100:3.0f}%"
            else:
                where = f"@ {ship.loc}"
            mark = "*" if i == g.focus else " "
            ui["label"].text = (f"{mark}{ship.name}  {where}   "
                                f"{shipped(ship)}/{ship.cap}   "
                                f"fuel {ship.fuel:.0f}")
            ui["use"].disabled = (i == g.focus)
            ui["fuel"].disabled = not is_docked(ship)
            ui["go"].disabled = not is_docked(ship)

        ship = g.focus_ship
        docked_now = is_docked(ship)
        here = ship.loc if docked_now else None
        self.market_head.text = (
            f"{ship.name} @ {ship.loc}" if docked_now
            else f"{ship.name} in transit - no trading"
        )
        m = g.markets[ship.loc]
        for good in GOODS:
            ui = self.ui["goods"][good]
            p = m[good]
            ui["label"].text = (f"{good}  ${p:,.0f}   sell ${p * SELL_MARGIN:,.0f}\n"
                                f"{ship.cargo[good]} aboard")
            for k in ("b1", "bm", "s1", "sm"):
                ui[k].disabled = not docked_now

        board = g.offers[here] if here else []
        for i, c in enumerate(board):
            if i >= len(self.ui["offers"]):
                break
            ui = self.ui["offers"][i]
            left = max(0.0, (c.due_t - g.t) / DAY_SECONDS)
            ui["label"].text = (f"{c.qty} {c.good} -> {c.dest}  "
                                f"${c.pay:,.0f}   offer {left:0.1f}d")
            ui["btn"].disabled = (not here or g.over)

        for i, c in enumerate(g.active):
            if i >= len(self.ui["active"]):
                break
            ui = self.ui["active"][i]
            left = max(0.0, (c.due_t - g.t) / DAY_SECONDS)
            ui["label"].text = (f"{c.qty} {c.good} -> {c.dest}  "
                                f"${c.pay:,.0f}   due {left:0.1f}d")
            ui["deliver"].disabled = g.ship_for_contract(c) is None
            ui["drop"].disabled = g.over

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
            self.note(f"{ship.name} is already under way.")
            return
        box = BoxLayout(orientation="vertical", spacing=3)
        popup = Popup(title=f"{ship.name} @ {ship.loc} - pick a destination",
                      content=box, size_hint=(0.8, 0.6))
        for s in SYSTEMS:
            if s == ship.loc:
                continue
            cost = SYSTEMS[s]["fuel"]
            dur = 8.0 + cost * 0.08
            btn = Button(text=f"{s}    {cost} fuel    ~{dur:0.0f}s",
                         font_size="12sp", size_hint_y=None, height="42dp")
            btn.bind(on_press=lambda b, d=s: (self.send_ship(index, d),
                                              popup.dismiss()))
            box.add_widget(btn)
        self.open_popup(popup)

    def show_map(self):
        box = BoxLayout(orientation="vertical", spacing=4)
        m = StarMap(self.game, size_hint=(1, 1))
        box.add_widget(m)
        name = self.game.focus_ship.name
        popup = Popup(title=f"Charted space - tap to send {name}",
                      content=box, size_hint=(0.95, 0.72))

        def do_jump(dest):
            popup.dismiss()
            self.send_ship(self.game.focus, dest)

        m.on_jump = do_jump
        self.open_popup(popup)

    def show_prices(self):
        g = self.game
        grid = GridLayout(cols=len(SYSTEMS) + 1, spacing=2,
                          size_hint_y=None, padding=4)
        grid.bind(minimum_height=grid.setter("height"))
        grid.add_widget(Label(text="", font_size="11sp"))
        for s in SYSTEMS:
            grid.add_widget(Label(text=s, font_size="11sp", bold=True,
                                  color=SYSTEM_COLORS[s]))
        for good in GOODS:
            grid.add_widget(Label(text=good, font_size="11sp"))
            known = [g.markets[s][good] for s in SYSTEMS if s in g.explored]
            lo = min(known) if known else 0
            hi = max(known) if known else 0
            for s in SYSTEMS:
                if s not in g.explored:
                    grid.add_widget(Label(text="?", font_size="11sp",
                                          color=(0.45, 0.45, 0.45, 1)))
                    continue
                p = g.markets[s][good]
                col = ((0.45, 1, 0.55, 1) if p == lo else
                       (1, 0.55, 0.55, 1) if p == hi else (1, 1, 1, 1))
                grid.add_widget(Label(text=f"${p:,.0f}", font_size="11sp", color=col))
        scroll = ScrollView()
        scroll.add_widget(grid)
        self.open_popup(Popup(title=f"Live feed - you sell at {SELL_MARGIN:.0%}",
                              content=scroll, size_hint=(0.95, 0.55)))

    def show_charts(self):
        g = self.game
        box = BoxLayout(orientation="vertical", spacing=4)
        chart = LineChart(size_hint=(1, 1))
        legend = GridLayout(cols=len(SYSTEMS), size_hint_y=None,
                            height="22dp", spacing=2)
        btns = BoxLayout(size_hint_y=None, height="36dp", spacing=3)

        def render(good):
            series = []
            for s in SYSTEMS:
                if s not in g.explored:
                    continue
                pts = g.history[s][good]
                if pts:
                    series.append({"name": s, "color": SYSTEM_COLORS[s],
                                   "points": pts})
            chart.set_data(f"{good} - price by system", series)
            legend.clear_widgets()
            for item in series:
                legend.add_widget(Label(text=item["name"], font_size="10sp",
                                        color=item["color"]))

        box.add_widget(chart)
        box.add_widget(legend)
        box.add_widget(btns)
        for good in GOODS:
            btns.add_widget(Button(text=good, font_size="12sp",
                                   on_press=lambda b, gd=good: render(gd)))
        render("ore")
        self.open_popup(Popup(title="Price history", content=box,
                              size_hint=(0.95, 0.72)))

    def game_over(self):
        if self.over_popup is not None:
            return
        g = self.game
        nw = g.net_worth()
        rank = ("Deckhand" if nw < 3000 else
                "Trader" if nw < 6000 else
                "Merchant" if nw < 12000 else "Fleet Owner")
        box = BoxLayout(orientation="vertical", spacing=6)
        box.add_widget(Label(text=f"{g.reason}\n\n"
                                  f"Net worth ${nw:,.0f}\nRank: {rank}"))
        btn = Button(text="New fleet", size_hint_y=None, height="44dp")
        box.add_widget(btn)
        popup = Popup(title="Voyage over", content=box,
                      size_hint=(0.75, 0.45), auto_dismiss=False)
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
        self.structure_key = None
        self.btn_pause.text = "Pause"
        self.btn_speed.text = "x1"
        self.refresh_ui()
