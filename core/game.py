from __future__ import annotations

import math
import random

from .config import (START_CASH, DAYS, DAY_SECONDS, RUN_SECONDS, SIM_TICK,
                     MARKET_EVERY, HISTORY_EVERY, FUEL_PRICE, CREW_COST,
                     CREW_WAGE, DOCK_FEE, SHIP_CAP, SELL_MARGIN, BANKRUPT,
                     TRADE_IMPACT, SYSTEMS, GOODS, SHIP_CLASSES, UPGRADES,
                     FACTIONS, FACTION_NAMES, DELIVERY_BASE_DAYS,
                     DELIVERY_DAYS_PER_TRIP, DELIVERY_JITTER_DAYS,
                     EVENT_FIRST_DAY, EVENT_INTERVAL_DAYS,
                     REP_MIN, REP_MAX)
from .models import Ship, make_ship, shipped, is_docked
from .economy import new_market, drift_markets, make_contract, net_worth


class Game:
    """Headless simulation. No Kivy/Qt, no I/O. Drive with step()/advance()."""

    def __init__(self, seed=None):
        self.reset(seed)

    # ---------------------------------------------------------------- setup
    def reset(self, seed=None):
        self.rng = random.Random(seed if seed is not None
                                 else random.randrange(1 << 30))
        self.seed = seed
        self.cash = START_CASH
        self.t = 0.0
        self.crew = 2
        self.ships = [make_ship("hauler", 1)]
        self.focus = 0
        self.markets = {s: new_market(s, self.rng) for s in SYSTEMS}
        self.explored = {"Sol"}
        self.history = {s: {g: [] for g in GOODS} for s in SYSTEMS}
        self.offers = {s: [] for s in SYSTEMS}
        self.active = []
        self.over = False
        self.reason = ""
        self.upkeep_day = 0
        self.rep = {name: 0 for name in FACTION_NAMES}
        self.next_event_day = EVENT_FIRST_DAY
        self.sim_acc = self.market_acc = self.history_acc = 0.0
        self.events: list[str] = []
        for s in SYSTEMS:
            for _ in range(self.contract_slots()):
                self.offers[s].append(self._contract(s))
        self.record_prices("Sol")

    @property
    def focus_ship(self) -> Ship:
        return self.ships[self.focus]

    def contract_slots(self) -> int:
        return min(5, 1 + self.crew)

    def best_cap(self) -> int:
        return max((s.cap for s in self.ships), default=SHIP_CAP)

    def _contract(self, system) -> "Contract":
        return make_contract(system, self.markets, self.explored,
                             self.crew, self.t, self.rng, self.rep)

    def emit(self, text: str) -> None:
        self.events.append(text)

    def net_worth(self) -> float:
        return net_worth(self.cash, self.ships, self.markets)

    def clock_text(self):
        day = 1 + int(self.t // DAY_SECONDS)
        frac = (self.t % DAY_SECONDS) / DAY_SECONDS
        hh = int(frac * 24)
        mm = int((frac * 24 - hh) * 60)
        return min(day, DAYS), f"{hh:02d}:{mm:02d}"

    def summary(self) -> dict:
        cargo_value = sum(
            sum(s.cargo[g] * self.markets[s.loc][g] for g in GOODS)
            for s in self.ships
        )
        return {
            "reason": self.reason,
            "net_worth": self.net_worth(),
            "cash": self.cash,
            "cargo_value": cargo_value,
            "ships": len(self.ships),
            "crew": self.crew,
            "day": self.clock_text()[0],
            "days_total": DAYS,
            "seed": self.seed,
        }

    def rank(self) -> str:
        nw = self.net_worth()
        if nw < 3000:
            return "Deckhand"
        if nw < 6000:
            return "Trader"
        if nw < 12000:
            return "Merchant"
        return "Fleet Owner"

    def record_prices(self, system: str) -> None:
        x = 1.0 + self.t / DAY_SECONDS
        for g in GOODS:
            series = self.history[system][g]
            series.append((x, self.markets[system][g]))
            if len(series) > 600:
                del series[0]

    # ----------------------------------------------------------- reputation
    def _add_rep(self, system: str, delta: int) -> None:
        faction = FACTIONS.get(system)
        if faction is None:
            return
        self.rep[faction] = max(REP_MIN, min(REP_MAX,
                                            self.rep.get(faction, 0) + delta))

    # ----------------------------------------------------------------- clock
    def step(self, dt: float) -> None:
        self.t += dt

        self.market_acc += dt
        if self.market_acc >= MARKET_EVERY:
            self.market_acc -= MARKET_EVERY
            drift_markets(self.markets, self.rng)

        self.history_acc += dt
        if self.history_acc >= HISTORY_EVERY:
            self.history_acc -= HISTORY_EVERY
            for s in list(self.explored):
                self.record_prices(s)

        for ship in self.ships:
            tr = ship.travel
            if tr and self.t >= tr["arrive_t"]:
                ship.loc = tr["dest"]
                ship.travel = None
                self.explored.add(tr["dest"])
                self.record_prices(tr["dest"])
                self.emit(f"{ship.name} docked at {tr['dest']}.")

        for s in SYSTEMS:
            board = self.offers[s]
            for i in range(len(board) - 1, -1, -1):
                if self.t >= board[i].due_t:
                    board[i] = self._contract(s)

        for i in range(len(self.active) - 1, -1, -1):
            c = self.active[i]
            if self.t >= c.due_t:
                self.active.pop(i)
                self._add_rep(c.dest, -1)
                self.emit(f"Contract expired: {c.delivered}/{c.qty} {c.good} "
                          f"-> {c.dest}.")

        day_now = int(self.t // DAY_SECONDS)
        if day_now > self.upkeep_day:
            self.upkeep_day = day_now
            docked = sum(1 for s in self.ships if is_docked(s))
            cost = self.crew * CREW_WAGE + docked * DOCK_FEE
            self.cash -= cost
            self.emit(f"Upkeep: -${cost:,.0f}  (wages + docking)")

        if day_now >= self.next_event_day:
            self.next_event_day = day_now + self.rng.randint(*EVENT_INTERVAL_DAYS)
            self._fire_event()

        if self.cash < BANKRUPT:
            self._end("Creditors have seized the fleet.")
        elif self.t >= RUN_SECONDS:
            self._end("The run is over.")

    def _fire_event(self) -> None:
        roll = self.rng.random()
        if roll < 0.45:
            s = self.rng.choice(list(SYSTEMS))
            g = self.rng.choice(list(GOODS))
            self.markets[s][g] = round(self.markets[s][g] * 1.35, 2)
            self.emit(f"Demand surge: {g} in {s} +35%.")
        elif roll < 0.80:
            s = self.rng.choice(list(SYSTEMS))
            g = self.rng.choice(list(GOODS))
            self.markets[s][g] = round(self.markets[s][g] * 0.70, 2)
            self.emit(f"Glut: {g} in {s} -30%.")
        else:
            toll = self.rng.randint(80, 200)
            self.cash -= toll
            self.emit(f"Pirate toll: -${toll:,}.")

    def _end(self, reason: str) -> None:
        self.reason = reason
        self.over = True

    def advance(self, real_dt: float, time_scale: float = 1.0) -> None:
        if self.over:
            return
        self.sim_acc += min(real_dt, 0.25) * time_scale
        while self.sim_acc >= SIM_TICK and not self.over:
            self.step(SIM_TICK)
            self.sim_acc -= SIM_TICK

    def run_for(self, seconds: float, time_scale: float = 1.0) -> None:
        remaining = seconds
        while remaining > 0 and not self.over:
            dt = min(0.25, remaining)
            self.advance(dt, time_scale)
            remaining -= dt

    # ---------------------------------------------------------------- fleet
    def send(self, index: int, dest: str) -> None:
        ship = self.ships[index]
        if self.over or ship.travel or dest == ship.loc:
            return
        cost = SYSTEMS[dest]["fuel"]
        if ship.fuel < cost:
            self.emit(f"{ship.name}: needs {cost} fuel, has {ship.fuel:.0f}.")
            return
        ship.fuel -= cost
        dur = (8.0 + cost * 0.08) / max(0.2, ship.speed)
        ship.travel = {"dest": dest, "start_t": self.t,
                       "arrive_t": self.t + dur, "dur": dur}
        self.emit(f"{ship.name} departing for {dest} (~{dur:0.0f}s).")

    def refuel(self, index: int) -> None:
        ship = self.ships[index]
        if self.over or not is_docked(ship):
            return
        missing = ship.tank - ship.fuel
        if missing <= 0:
            self.emit(f"{ship.name} is already full.")
            return
        units = min(missing, int(self.cash // FUEL_PRICE))
        if units <= 0:
            self.emit("No cash for fuel.")
            return
        self.cash -= units * FUEL_PRICE
        ship.fuel += units
        self.emit(f"{ship.name}: {units} fuel for ${units * FUEL_PRICE:,.0f}.")

    def set_focus(self, index: int) -> None:
        self.focus = index

    # ---------------------------------------------------------------- trade
    def buy(self, good: str, want: int | None = None) -> None:
        ship = self.focus_ship
        if self.over or not is_docked(ship):
            return
        m = self.markets[ship.loc]
        p = m[good]
        space = ship.cap - shipped(ship)
        afford = int(self.cash // p)
        qty = min(space, afford) if want is None else min(want, space, afford)
        if qty <= 0:
            self.emit("No cargo space." if space <= 0 else "Not enough cash.")
            return
        self.cash -= p * qty
        ship.cargo[good] += qty
        m[good] = round(min(p * 1.4, p * (1 + TRADE_IMPACT * qty)), 2)
        self.emit(f"{ship.name}: bought {qty} {good} at ${p:,.0f}.")

    def sell(self, good: str, want: int | None = None) -> None:
        ship = self.focus_ship
        if self.over or not is_docked(ship):
            return
        have = ship.cargo[good]
        qty = have if want is None else min(want, have)
        if qty <= 0:
            self.emit(f"{ship.name} has no {good}.")
            return
        m = self.markets[ship.loc]
        p = m[good]
        self.cash += p * SELL_MARGIN * qty
        ship.cargo[good] -= qty
        m[good] = round(max(p * 0.6, p * (1 - TRADE_IMPACT * qty)), 2)
        self.emit(f"{ship.name}: sold {qty} {good} for ${p * SELL_MARGIN * qty:,.0f}.")

    # ------------------------------------------------------ contracts (long)
    def accept(self, index: int) -> None:
        if self.over:
            return
        ship = self.focus_ship
        if not is_docked(ship):
            self.emit("Dock first to take a contract.")
            return
        board = self.offers[ship.loc]
        if not (0 <= index < len(board)):
            return
        c = board.pop(index)

        loads = max(1, math.ceil(c.qty / self.best_cap()))
        days = (DELIVERY_BASE_DAYS
                + loads * DELIVERY_DAYS_PER_TRIP
                + self.rng.uniform(0.0, DELIVERY_JITTER_DAYS))
        c.due_t = self.t + days * DAY_SECONDS
        c.accepted_t = self.t
        c.delivered = 0
        self.active.append(c)

        if len(board) < self.contract_slots():
            board.append(self._contract(ship.loc))

        self.emit(f"Accepted: {c.qty} {c.good} -> {c.dest} "
                  f"({loads} loads, {days:.0f} days).")

    def abandon(self, index: int) -> None:
        if self.over:
            return
        if 0 <= index < len(self.active):
            c = self.active.pop(index)
            self._add_rep(c.dest, -1)
            self.emit(f"Dropped: {c.delivered}/{c.qty} {c.good} -> {c.dest}.")

    def ship_for_contract(self, c):
        for s in self.ships:
            if is_docked(s) and s.loc == c.dest and s.cargo[c.good] > 0:
                return s
        return None

    def unloadable_here(self):
        ship = self.focus_ship
        if not is_docked(ship):
            return []
        here = ship.loc
        goods = {}
        for s in self.ships:
            if is_docked(s) and s.loc == here:
                for g, n in s.cargo.items():
                    if n > 0:
                        goods[g] = goods.get(g, 0) + n
        return [c for c in self.active
                if c.dest == here and goods.get(c.good, 0) > 0]

    def deliver(self, index: int) -> None:
        if self.over or not (0 <= index < len(self.active)):
            return
        c = self.active[index]
        if c.remaining <= 0:
            self.active.pop(index)
            return

        here = [s for s in self.ships
                if is_docked(s) and s.loc == c.dest and s.cargo[c.good] > 0]
        if not here:
            self.emit(f"Deliver {c.good} to {c.dest}: no docked ship with cargo.")
            return

        take = min(c.remaining, sum(s.cargo[c.good] for s in here))
        left = take
        for s in here:
            if left <= 0:
                break
            n = min(s.cargo[c.good], left)
            s.cargo[c.good] -= n
            left -= n

        payout = round(c.pay * take / c.qty, 2)
        self.cash += payout
        c.delivered += take

        if c.complete:
            self.active.pop(index)
            self._add_rep(c.dest, +1)
            self.emit(f"Contract complete: {c.qty} {c.good} -> {c.dest}: "
                      f"+${payout:,.0f} final.")
        else:
            self.emit(f"Unloaded {take}/{c.qty} {c.good} -> {c.dest}: "
                      f"+${payout:,.0f}  ({c.remaining} left).")

    def deliver_all(self, dest: str | None = None) -> float:
        if self.over:
            return 0.0
        ship = self.focus_ship
        if dest is None:
            if not is_docked(ship):
                self.emit("Dock first to unload.")
                return 0.0
            dest = ship.loc

        total_paid = 0.0
        units = 0
        completed = 0
        contracts = sorted(
            (c for c in self.active if c.dest == dest and c.remaining > 0),
            key=lambda c: c.due_t,
        )
        for c in contracts:
            here = [s for s in self.ships
                    if is_docked(s) and s.loc == dest and s.cargo[c.good] > 0]
            if not here:
                continue
            take = min(c.remaining, sum(s.cargo[c.good] for s in here))
            if take <= 0:
                continue
            left = take
            for s in here:
                if left <= 0:
                    break
                n = min(s.cargo[c.good], left)
                s.cargo[c.good] -= n
                left -= n
            payout = round(c.pay * take / c.qty, 2)
            self.cash += payout
            c.delivered += take
            total_paid += payout
            units += take
            if c.complete:
                self.active.remove(c)
                completed += 1
                self._add_rep(c.dest, +1)
            else:
                self.emit(f"Unloaded {take}/{c.qty} {c.good} -> {c.dest}: "
                          f"+${payout:,.0f}  ({c.remaining} left).")

        if units:
            self.emit(f"Batch unload at {dest}: {units} units, "
                      f"+${total_paid:,.0f}"
                      + (f", {completed} complete." if completed else "."))
        else:
            self.emit(f"Nothing to unload at {dest}.")
        return total_paid

    # ----------------------------------------------------------------- staff
    def hire(self) -> None:
        if self.over or self.cash < CREW_COST:
            self.emit(f"Crew costs ${CREW_COST}.")
            return
        self.cash -= CREW_COST
        self.crew += 1
        here = self.focus_ship.loc
        while len(self.offers[here]) < self.contract_slots():
            self.offers[here].append(self._contract(here))
        self.emit("Crew hired: bigger payouts, more offers at this station.")

    # -------------------------------------------------------------- shipyard
    def buy_ship(self, cls: str = "hauler") -> None:
        spec = SHIP_CLASSES.get(cls)
        if spec is None:
            return
        cost = spec["cost"]
        if self.over or self.cash < cost:
            self.emit(f"A {spec['name']} costs ${cost:,}.")
            return
        self.cash -= cost
        number = 1 + sum(1 for s in self.ships if s.cls == cls)
        home = self.focus_ship.loc
        self.ships.append(make_ship(cls, number, home))
        self.emit(f"{spec['name']}-{number} joined the fleet at {home}.")

    def buy_upgrade(self, index: int, key: str) -> None:
        if self.over or not (0 <= index < len(self.ships)):
            return
        ship = self.ships[index]
        spec = UPGRADES.get(key)
        if spec is None:
            return
        level = ship.upgrades.get(key, 0)
        if level >= spec["max"]:
            self.emit(f"{ship.name}: {spec['name']} is already at max.")
            return
        if self.cash < spec["cost"]:
            self.emit(f"{spec['name']} costs ${spec['cost']:,}.")
            return
        self.cash -= spec["cost"]
        ship.upgrades[key] = level + 1
        ship.cap += spec.get("cap", 0)
        ship.tank += spec.get("tank", 0)
        ship.speed *= 1.0 + spec.get("speed", 0.0)
        self.emit(f"{ship.name}: {spec['name']} Lv{level + 1} installed.")
