from __future__ import annotations

import json
import time
from pathlib import Path

from core.config import (SYSTEMS, GOODS, SHIP_CLASSES, UPGRADES, SELL_MARGIN,
                         DAYS, DAY_SECONDS, LANE_PAIRS, STOCK_TARGET,
                         REFINE_FEE, REFINE_IN, REFINE_IN_QTY, REFINE_OUT,
                         MANUFACTURED, LAYOUT, LANES, SYSTEM_COLORS,
                         FACTION_NAMES, rep_tier)
from core.game import Game
from core.models import is_docked, shipped
from core.routes import step, go_steps
from core import save as savemod

GAME = Game()
PAUSED = False
TIME_SCALE = 1.0
LOG: list[str] = []
LAST = time.time()

SAVE_DIR = Path.home() / ".starfreighter" / "saves"
SLOT_COUNT = 3


def _step_text(st):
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
    if k == "refine":
        return f"Refine {qty or 'max'}"
    return str(st)


def slot_path(i: int) -> Path:
    return SAVE_DIR / f"slot{i}.json"


def slot_info():
    out = []
    for i in range(1, SLOT_COUNT + 1):
        p = slot_path(i)
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                day = min(1 + int(d["t"] // DAY_SECONDS), DAYS)
                desc = (f"Day {day} · ${d['cash']:,.0f} · "
                        f"{time.strftime('%m-%d %H:%M', time.localtime(p.stat().st_mtime))}")
            except Exception:
                desc = "unreadable"
            out.append({"n": i, "exists": True, "desc": desc})
        else:
            out.append({"n": i, "exists": False, "desc": "empty"})
    return out


def drain():
    if GAME.events:
        day, clock = GAME.clock_text()
        for msg in GAME.events:
            LOG.append(f"[{day:>2} {clock}] {msg}")
        GAME.events.clear()
        if len(LOG) > 200:
            del LOG[:-200]


def tick():
    global LAST
    now = time.time()
    dt = min(now - LAST, 5.0)
    LAST = now
    if PAUSED or GAME.over:
        drain()
        return
    remaining = dt
    while remaining > 0 and not GAME.over:
        chunk = min(0.25, remaining)
        GAME.advance(chunk, TIME_SCALE)
        remaining -= chunk
    drain()


def snapshot() -> dict:
    g = GAME
    day, clock = g.clock_text()
    fs = g.focus_ship
    docked = is_docked(fs)
    here = fs.loc if docked else None

    ships = []
    for i, s in enumerate(g.ships):
        tr = s.travel
        if tr:
            f = min(1.0, max(0.0, (g.t - tr["start_t"]) / tr["dur"]))
            travel = {"dest": tr["dest"], "pct": int(round(f * 100)),
                      "eta": round(max(0.0, tr["arrive_t"] - g.t), 1)}
        else:
            travel = None
        ships.append({
            "i": i, "name": s.name, "cls": s.cls, "class_name": s.class_name,
            "cap": s.cap, "tank": s.tank, "fuel": round(s.fuel, 1),
            "speed": round(s.speed, 2), "loc": s.loc, "travel": travel,
            "cargo": {k: int(v) for k, v in s.cargo.items()},
            "shipped": shipped(s), "upgrades": dict(s.upgrades),
            "focus": i == g.focus, "docked": is_docked(s),
        })

    market = []
    m = g.markets[fs.loc]
    for gd in GOODS:
        market.append({"good": gd, "buy": round(m[gd], 1),
                       "sell": round(m[gd] * SELL_MARGIN, 1),
                       "aboard": int(fs.cargo[gd])})

    offers = []
    if here:
        for i, c in enumerate(g.offers.get(here, [])):
            offers.append({"i": i, "qty": c.qty, "good": c.good,
                           "dest": c.dest, "pay": round(c.pay),
                           "days": round(max(0.0, (c.due_t - g.t) / DAY_SECONDS), 1),
                           "kind": c.kind, "deposit": round(c.deposit),
                           "chain": c.chain})

    active = []
    for i, c in enumerate(g.active):
        active.append({"i": i, "good": c.good, "qty": c.qty,
                       "dest": c.dest, "delivered": c.delivered,
                       "pay": round(c.pay),
                       "days": round(max(0.0, (c.due_t - g.t) / DAY_SECONDS), 1),
                       "ready": g.ship_for_contract(c) is not None,
                       "kind": c.kind, "deposit": round(c.deposit),
                       "chain": c.chain})

    grid = {}
    for s in SYSTEMS:
        grid[s] = {gd: (round(g.markets[s][gd], 1) if s in g.explored else None)
                   for gd in GOODS}
    stock_grid = {s: {gd: round(g.stock[s][gd], 1) for gd in GOODS}
                  for s in SYSTEMS}

    upg = []
    for key, spec in UPGRADES.items():
        lvl = fs.upgrades.get(key, 0)
        upg.append({"key": key, "name": spec["name"], "level": lvl,
                    "max": spec["max"], "cost": spec["cost"],
                    "can": (lvl < spec["max"] and g.cash >= spec["cost"]
                            and not g.over)})

    classes = []
    for key, spec in SHIP_CLASSES.items():
        classes.append({"key": key, "name": spec["name"], "cap": spec["cap"],
                        "tank": spec["tank"], "speed": spec["speed"],
                        "cost": spec["cost"],
                        "can": g.cash >= spec["cost"] and not g.over})

    plan = []
    for i, st in enumerate(fs.plan):
        if i < fs.plan_i:
            stat = "done"
        elif i == fs.plan_i:
            stat = "blocked" if fs.plan_blocked else "next"
        else:
            stat = ""
        plan.append({"i": i, "text": _step_text(st), "status": stat})

    if not fs.plan:
        pstate = "no steps"
    elif fs.plan_blocked:
        pstate = "BLOCKED"
    elif fs.plan_active:
        pstate = "running"
    elif fs.plan_i >= len(fs.plan):
        pstate = "complete"
    else:
        pstate = "ready - press Enact route"

    est = g.plan_fuel_estimate(g.focus)

    jumps = []
    if docked:
        for s in SYSTEMS:
            if s == fs.loc:
                continue
            cost = g.jump_cost(fs.loc, s)
            jumps.append({"dest": s, "cost": cost,
                          "dur": int(round(g.travel_time(cost, fs.speed))),
                          "lane": frozenset((fs.loc, s)) in LANE_PAIRS})

    ref = {
        "rate": SYSTEMS[fs.loc].get("refinery", 0),
        "fee": REFINE_FEE,
        "busy": any(j["system"] == fs.loc for j in g.refine_jobs),
        "warehouse": g.warehouse.get(fs.loc, 0),
        "max_out": fs.cargo.get(REFINE_IN, 0) // REFINE_IN_QTY,
        "jobs": [{"system": j["system"], "out_qty": j["out_qty"],
                  "days": round(max(0.0, (j["ready_at"] - g.t) / DAY_SECONDS), 1)}
                 for j in g.refine_jobs],
    }

    return {
        "day": day, "days_total": DAYS, "clock": clock,
        "cash": round(g.cash, 2), "nw": round(g.net_worth(), 2),
        "crew": g.crew, "focus": g.focus, "over": g.over,
        "reason": g.reason, "paused": PAUSED, "time_scale": TIME_SCALE,
        "rep": dict(g.rep),
        "rep_tiers": {n: rep_tier(g.rep.get(n, 0)) for n in FACTION_NAMES},
        "ships": ships,
        "focus_ship": {"name": fs.name, "loc": fs.loc, "docked": docked,
                       "cap": fs.cap, "tank": fs.tank,
                       "fuel": round(fs.fuel, 1), "speed": round(fs.speed, 2),
                       "shipped": shipped(fs)},
        "market": market, "offers": offers, "active": active,
        "grid": grid, "stock_grid": stock_grid, "stock_target": STOCK_TARGET,
        "manufactured": sorted(MANUFACTURED),
        "systems": list(SYSTEMS), "goods": list(GOODS),
        "explored": sorted(g.explored),
        "layout": {k: list(v) for k, v in LAYOUT.items()},
        "lanes": [list(x) for x in LANES],
        "colors": {k: list(v) for k, v in SYSTEM_COLORS.items()},
        "upgrades": upg, "classes": classes,
        "plan": plan, "plan_state": pstate,
        "plan_i": fs.plan_i, "plan_blocked": fs.plan_blocked,
        "plan_active": fs.plan_active,
        "est": est, "jumps": jumps, "refinery": ref,
        "log": LOG[-12:],
    }


def apply_action(data: dict) -> str | None:
    """Apply a UI action. Returns an error message, or None on success."""
    global GAME, PAUSED, TIME_SCALE, LAST
    a = data.get("action")
    g = GAME

    if a == "pause":
        PAUSED = not PAUSED
    elif a == "speed":
        TIME_SCALE = float(data.get("value", 1.0))
    elif a == "new":
        GAME = Game()
        LOG.clear()
    elif a == "restart":
        g.reset(g.seed)
        LOG.clear()
    elif a == "focus":
        g.set_focus(int(data["index"]))
    elif a == "refuel":
        g.refuel(int(data["index"]))
    elif a == "send":
        g.send(int(data["index"]), data["dest"])
    elif a == "buy":
        g.buy(data["good"], data.get("qty"))
    elif a == "sell":
        g.sell(data["good"], data.get("qty"))
    elif a == "accept":
        g.accept(int(data["index"]))
    elif a == "deliver":
        g.deliver(int(data["index"]))
    elif a == "drop":
        g.abandon(int(data["index"]))
    elif a == "deliver_all":
        g.deliver_all()
    elif a == "buy_ship":
        g.buy_ship(data["cls"])
    elif a == "buy_upgrade":
        g.buy_upgrade(g.focus, data["key"])
    elif a == "refine":
        g.refine(int(data.get("qty", 0)) or None)
    elif a == "collect_refined":
        g.collect_refined()
    elif a == "plan_add":
        g.add_plan_step(g.focus, {"kind": data["kind"],
                                  "arg": data.get("arg", ""),
                                  "qty": int(data.get("qty", 0))})
    elif a == "plan_go":
        fs = g.focus_ship
        dest = data["dest"]
        if data.get("lanes", True) and dest != fs.loc:
            for st in go_steps(fs.loc, dest, True):
                g.add_plan_step(g.focus, st)
        else:
            g.add_plan_step(g.focus, step("go", dest))
    elif a == "plan_remove":
        g.remove_plan_step(g.focus, int(data["index"]))
    elif a == "plan_remove_last":
        fs = g.focus_ship
        if fs.plan:
            fs.plan.pop()
            fs.plan_i = min(fs.plan_i, len(fs.plan))
            fs.plan_blocked = ""
    elif a == "plan_clear":
        g.clear_plan(g.focus)
    elif a == "plan_retry":
        g.retry_plan(g.focus)
    elif a == "plan_start":
        g.start_plan(g.focus)
    elif a == "plan_stop":
        g.stop_plan(g.focus)
    elif a == "save":
        slot = int(data.get("slot", 1))
        try:
            SAVE_DIR.mkdir(parents=True, exist_ok=True)
            savemod.save(g, slot_path(slot))
            LOG.append(f"Saved to slot {slot}.")
        except Exception as e:
            return f"Save failed: {e}"
    elif a == "load":
        slot = int(data.get("slot", 1))
        p = slot_path(slot)
        if not p.exists():
            return f"Slot {slot} is empty."
        try:
            GAME = savemod.load(p)
        except Exception as e:
            return f"Load failed: {e}"
        LAST = time.time()
        LOG.append(f"Loaded slot {slot}.")
    return None
