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
                     REP_MIN, REP_MAX,
                     LANE_PAIRS, LANE_DISCOUNT, OFFLANE_PENALTY,
                     TRAVEL_BASE_SECONDS, TRAVEL_PER_FUEL,
                     REFINE_IN, REFINE_IN_QTY, REFINE_OUT, REFINE_OUT_QTY,
                     REFINE_FEE, REFINE_MIN_DAYS,
                     CONTRACT_KINDS, CONTRACT_DEPOSIT, CONTRACT_FAIL_REP,
                     CONTRACT_MIN_DAYS, CONTRACT_CHAIN_CHANCE,
                     CONTRACT_CHAIN_MAX, CONTRACT_CHAIN_QTY,
                     CONTRACT_CHAIN_PAY, OFFER_DAYS)
from .models import Ship, Contract, make_ship, shipped, is_docked
from .economy import (new_stock, drift_stock, price_from_stock,
                      make_contract, net_worth)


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
        self.stock = new_stock(self.rng)
        self.markets = {s: {g: price_from_stock(s, g, self.stock[s][g])
                            for g in GOODS} for s in SYSTEMS}
        self.explored = {"Sol"}
        self.history = {s: {g: [] for g in GOODS} for s in SYSTEMS}
        self.offers = {s: [] for s in SYSTEMS}
        self.active = []
        self.over = False
        self.reason = ""
        self.upkeep_day = 0
        self.rep = {name: 0 for name in FACTION_NAMES}
        self.next_event_day = EVENT_FIRST_DAY
        self.refine_jobs = []
        self.warehouse = {s: 0 for s in SYSTEMS}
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

    def _add_rep(self, system: str, delta: int) -> None:
        faction = FACTIONS.get(system)
        if faction is None:
            return
        self.rep[faction] = max(REP_MIN, min(REP_MAX,
                                            self.rep.get(faction, 0) + delta))

    # ------------------------------------------------------------- fuel rule
    def jump_cost(self, origin: str, dest: str) -> int:
        base = SYSTEMS[dest]["fuel"]
        if frozenset((origin, dest)) in LANE_PAIRS:
            return max(1, int(round(base * (1.0 - LANE_DISCOUNT))))
        return int(round(base * (1.0 + OFFLANE_PENALTY)))

    def travel_time(self, cost: float, speed: float) -> float:
        return (TRAVEL_BASE_SECONDS + cost * TRAVEL_PER_FUEL) / max(0.2, speed)

    # ---------------------------------------------------------------- stock
    def _set_stock(self, system: str, good: str, value: float) -> None:
        self.stock[system][good] = max(0.0, round(value, 1))
        self.markets[system][good] = price_from_stock(
            system, good, self.stock[system][good])

    def _reprice_all(self) -> None:
        for s in SYSTEMS:
            for g in GOODS:
                self.markets[s][g] = price_from_stock(s, g, self.stock[s][g])

    # ----------------------------------------------------------------- clock
    def step(self, dt: float) -> None:
        self.t += dt

        self.market_acc += dt
        if self.market_acc >= MARKET_EVERY:
            self.market_acc -= MARKET_EVERY
            drift_stock(self.stock, self.rng)
            self._reprice_all()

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

        self._run_plans()

        for job in list(self.refine_jobs):
            if self.t >= job["ready_at"]:
                self.refine_jobs.remove(job)
                self.warehouse[job["system"]] = (
                    self.warehouse.get(job["system"], 0) + job["out_qty"])
                self.emit(f"Refinery at {job['system']}: "
                          f"{job['out_qty']} {REFINE_OUT} ready.")

        for s in SYSTEMS:
            board = self.offers[s]
            for i in range(len(board) - 1, -1, -1):
                if self.t >= board[i].due_t:
                    board[i] = self._contract(s)

        for i in range(len(self.active) - 1, -1, -1):
            c = self.active[i]
            if self.t >= c.due_t:
                self.active.pop(i)
                self._add_rep(c.dest, CONTRACT_FAIL_REP)
                self.emit(f"Contract expired: {c.delivered}/{c.qty} {c.good} "
                          f"-> {c.dest} (bond lost).")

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
        cost = self.jump_cost(ship.loc, dest)
        if ship.fuel < cost:
            self.emit(f"{ship.name}: needs {cost} fuel, has {ship.fuel:.0f}.")
            return
        ship.fuel -= cost
        dur = self.travel_time(cost, ship.speed)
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
    def _buy_ship(self, ship: Ship, good: str, want: int | None = None) -> None:
        if self.over or not is_docked(ship):
            return
        p = self.markets[ship.loc][good]
        space = ship.cap - shipped(ship)
        afford = int(self.cash // p)
        stock = int(self.stock[ship.loc][good])
        qty = min(space, afford, stock) if want is None \
            else min(want, space, afford, stock)
        if qty <= 0:
            if space <= 0:
                self.emit("No cargo space.")
            elif stock <= 0:
                self.emit(f"{good} is out of stock here.")
            else:
                self.emit("Not enough cash.")
            return
        self.cash -= p * qty
        ship.cargo[good] += qty
        self._set_stock(ship.loc, good, self.stock[ship.loc][good] - qty)
        self.emit(f"{ship.name}: bought {qty} {good} at ${p:,.0f}.")

    def buy(self, good: str, want: int | None = None) -> None:
        self._buy_ship(self.focus_ship, good, want)

    def _sell_ship(self, ship: Ship, good: str, want: int | None = None) -> None:
        if self.over or not is_docked(ship):
            return
        have = ship.cargo[good]
        qty = have if want is None else min(want, have)
        if qty <= 0:
            self.emit(f"{ship.name} has no {good}.")
            return
        p = self.markets[ship.loc][good]
        self.cash += p * SELL_MARGIN * qty
        ship.cargo[good] -= qty
        self._set_stock(ship.loc, good, self.stock[ship.loc][good] + qty)
        self.emit(f"{ship.name}: sold {qty} {good} for ${p * SELL_MARGIN * qty:,.0f}.")

    def sell(self, good: str, want: int | None = None) -> None:
        self._sell_ship(self.focus_ship, good, want)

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
        c = board[index]
        if self.cash < c.deposit:
            self.emit(f"Bond ${c.deposit:,.0f} required to accept.")
            return

        board.pop(index)
        self.cash -= c.deposit

        loads = max(1, math.ceil(c.qty / self.best_cap()))
        days = (DELIVERY_BASE_DAYS
                + loads * DELIVERY_DAYS_PER_TRIP
                + self.rng.uniform(0.0, DELIVERY_JITTER_DAYS))
        days *= CONTRACT_KINDS.get(c.kind, CONTRACT_KINDS["standard"])["days"]
        days = max(CONTRACT_MIN_DAYS, days)
        c.due_t = self.t + days * DAY_SECONDS
        c.accepted_t = self.t
        c.delivered = 0
        self.active.append(c)

        if len(board) < self.contract_slots():
            board.append(self._contract(ship.loc))

        self.emit(f"Accepted {c.kind}: {c.qty} {c.good} -> {c.dest} "
                  f"({loads} loads, {days:.0f} days, bond ${c.deposit:,.0f}).")

    def abandon(self, index: int) -> None:
        if self.over:
            return
        if 0 <= index < len(self.active):
            c = self.active.pop(index)
            self._add_rep(c.dest, CONTRACT_FAIL_REP)
            self.emit(f"Dropped: {c.delivered}/{c.qty} {c.good} -> {c.dest} "
                      f"(bond lost).")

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

        self._set_stock(c.dest, c.good, self.stock[c.dest][c.good] + take)

        payout = round(c.pay * take / c.qty, 2)
        self.cash += payout
        c.delivered += take

        if c.complete:
            self.active.pop(index)
            self.cash += c.deposit
            self._add_rep(c.dest, +1)
            self.emit(f"Contract complete: {c.qty} {c.good} -> {c.dest}: "
                      f"+${payout:,.0f} (+${c.deposit:,.0f} bond).")
            self._maybe_chain(c)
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

            self._set_stock(c.dest, c.good, self.stock[c.dest][c.good] + take)

            payout = round(c.pay * take / c.qty, 2)
            self.cash += payout
            c.delivered += take
            total_paid += payout
            units += take

            if c.complete:
                self.active.remove(c)
                completed += 1
                self.cash += c.deposit
                self._add_rep(c.dest, +1)
                self._maybe_chain(c)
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

    def _maybe_chain(self, c) -> None:
        if c.chain >= CONTRACT_CHAIN_MAX:
            return
        if self.rng.random() >= CONTRACT_CHAIN_CHANCE:
            return
        candidates = [s for s in SYSTEMS if s != c.dest]
        if not candidates:
            return
        candidates.sort(key=lambda s: self.markets[s][c.good], reverse=True)
        dest = self.rng.choice(candidates[:2])
        qty = max(1, int(round(c.qty * CONTRACT_CHAIN_QTY)))
        pay = round(c.pay * CONTRACT_CHAIN_PAY, 2)
        days = self.rng.uniform(*OFFER_DAYS)
        follow = Contract(origin=c.dest, dest=dest, good=c.good, qty=qty,
                          pay=pay, due_t=self.t + days * DAY_SECONDS,
                          kind="standard",
                          deposit=round(pay * CONTRACT_DEPOSIT, 2),
                          chain=c.chain + 1)
        self.offers[c.dest].append(follow)
        self.emit(f"Follow-up at {c.dest}: {qty} {c.good} -> {dest}.")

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

    # ------------------------------------------------------------- refining
    def refine(self, out_qty: int | None = None) -> int:
        if self.over:
            return 0
        ship = self.focus_ship
        if not is_docked(ship):
            self.emit("Dock first to refine.")
            return 0
        rate = SYSTEMS[ship.loc].get("refinery", 0)
        if not rate:
            self.emit(f"No refinery at {ship.loc}.")
            return 0
        if any(j["system"] == ship.loc for j in self.refine_jobs):
            self.emit(f"Refinery at {ship.loc} is busy.")
            return 0
        max_out = ship.cargo[REFINE_IN] // REFINE_IN_QTY
        if out_qty is None:
            out_qty = max_out
        out_qty = min(int(out_qty), max_out)
        if out_qty <= 0:
            self.emit(f"Not enough {REFINE_IN} to refine.")
            return 0
        if self.cash < REFINE_FEE:
            self.emit(f"Refining fee is ${REFINE_FEE}.")
            return 0
        self.cash -= REFINE_FEE
        ship.cargo[REFINE_IN] -= out_qty * REFINE_IN_QTY
        days = max(REFINE_MIN_DAYS, out_qty / rate)
        self.refine_jobs.append({"system": ship.loc, "out_qty": out_qty,
                                 "ready_at": self.t + days * DAY_SECONDS,
                                 "started": self.t})
        self.emit(f"Batch started at {ship.loc}: {out_qty} {REFINE_OUT} "
                  f"ready in {days:.1f}d.")
        return out_qty

    def collect_refined(self) -> int:
        if self.over:
            return 0
        ship = self.focus_ship
        if not is_docked(ship):
            self.emit("Dock first to collect.")
            return 0
        available = self.warehouse.get(ship.loc, 0)
        if available <= 0:
            self.emit(f"Nothing waiting at {ship.loc}.")
            return 0
        space = ship.cap - shipped(ship)
        if space <= 0:
            self.emit("No cargo space.")
            return 0
        take = min(available, space)
        self.warehouse[ship.loc] -= take
        ship.cargo[REFINE_OUT] += take
        self.emit(f"Collected {take} {REFINE_OUT} at {ship.loc}.")
        return take

    # ------------------------------------------------------------- planning
    def add_plan_step(self, index: int, st: dict) -> None:
        ship = self.ships[index]
        ship.plan.append(st)
        ship.plan_blocked = ""

    def remove_plan_step(self, index: int, step_index: int) -> None:
        ship = self.ships[index]
        if not (0 <= step_index < len(ship.plan)):
            return
        ship.plan.pop(step_index)
        if step_index < ship.plan_i:
            ship.plan_i -= 1
        ship.plan_i = min(ship.plan_i, len(ship.plan))
        ship.plan_blocked = ""

    def clear_plan(self, index: int) -> None:
        ship = self.ships[index]
        ship.plan = []
        ship.plan_i = 0
        ship.plan_blocked = ""
        ship.plan_active = False

    def retry_plan(self, index: int) -> None:
        self.ships[index].plan_blocked = ""

    def start_plan(self, index: int) -> None:
        ship = self.ships[index]
        if not ship.plan:
            return
        if ship.plan_i >= len(ship.plan):
            ship.plan_i = 0
        ship.plan_blocked = ""
        ship.plan_active = True
        self.emit(f"{ship.name}: route enacted.")

    def stop_plan(self, index: int) -> None:
        ship = self.ships[index]
        ship.plan_active = False
        self.emit(f"{ship.name}: route stopped.")

    def plan_fuel_estimate(self, index: int) -> dict:
        ship = self.ships[index]
        loc, fuel = ship.loc, ship.fuel
        total = 0
        ok = True
        offlane = 0
        for st in ship.plan:
            if st.get("kind") == "go":
                dest = st.get("arg", "")
                if dest == loc:
                    continue
                c = self.jump_cost(loc, dest)
                total += c
                if frozenset((loc, dest)) not in LANE_PAIRS:
                    offlane += 1
                fuel -= c
                if fuel < 0:
                    ok = False
                loc = dest
            elif st.get("kind") == "refuel":
                fuel = ship.tank
        return {"total": total, "current": ship.fuel, "ok": ok,
                "offlane": offlane}

    def _advance_plan(self, ship: Ship) -> None:
        ship.plan_i += 1
        if ship.plan_i >= len(ship.plan):
            ship.plan_active = False
            self.emit(f"{ship.name}: route complete.")

    def _block_plan(self, ship: Ship, reason: str) -> None:
        if ship.plan_blocked != reason:
            ship.plan_blocked = reason
            self.emit(f"{ship.name}: plan blocked - {reason}")

    def _run_plans(self) -> None:
        if self.over:
            return
        for i, ship in enumerate(self.ships):
            if (not ship.plan or not ship.plan_active or ship.plan_blocked
                    or ship.plan_i >= len(ship.plan)):
                continue
            guard = 0
            while (not ship.travel and not ship.plan_blocked
                   and ship.plan_i < len(ship.plan) and guard < 12
                   and not self.over):
                guard += 1
                if not self._run_plan_step(i):
                    break

    def _run_plan_step(self, i: int) -> bool:
        ship = self.ships[i]
        st = ship.plan[ship.plan_i]
        kind = st.get("kind")
        arg = st.get("arg", "")
        qty = int(st.get("qty", 0) or 0)

        if kind == "go":
            if ship.loc == arg:
                self._advance_plan(ship)
                return True
            cost = self.jump_cost(ship.loc, arg)
            if ship.fuel < cost:
                self._block_plan(ship, f"needs {cost} fuel to reach {arg} "
                                       f"- add a refuel step")
                return False
            self.send(i, arg)
            return False

        if kind == "buy":
            before = ship.cargo.get(arg, 0)
            self._buy_ship(ship, arg, qty or None)
            if ship.cargo.get(arg, 0) > before:
                self._advance_plan(ship)
                return True
            self._block_plan(ship, f"could not buy {arg} at {ship.loc}")
            return False

        if kind == "sell":
            before = ship.cargo.get(arg, 0)
            self._sell_ship(ship, arg, qty or None)
            if ship.cargo.get(arg, 0) < before:
                self._advance_plan(ship)
                return True
            self._block_plan(ship, f"could not sell {arg} at {ship.loc}")
            return False

        if kind == "deliver":
            if self.deliver_all(dest=ship.loc) > 0:
                self._advance_plan(ship)
                return True
            self._block_plan(ship, f"nothing to deliver at {ship.loc}")
            return False

        if kind == "refuel":
            if ship.fuel >= ship.tank:
                self._advance_plan(ship)
                return True
            before = ship.fuel
            self.refuel(i)
            if ship.fuel > before:
                self._advance_plan(ship)
                return True
            self._block_plan(ship, "no cash to refuel")
            return False

        if kind == "refine":
            if self.refine(qty or None) > 0:
                self._advance_plan(ship)
                return True
            self._block_plan(ship, f"could not refine at {ship.loc}")
            return False

        self._advance_plan(ship)
        return True
