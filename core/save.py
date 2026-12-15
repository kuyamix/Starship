from __future__ import annotations
import json
import random

from .config import EVENT_FIRST_DAY, STOCK_TARGET, SYSTEMS, GOODS
from .game import Game
from .models import Ship, Contract

VERSION = 3


def to_dict(g: Game) -> dict:
    st = g.rng.getstate()
    return {
        "version": VERSION,
        "seed": g.seed, "cash": g.cash, "t": g.t, "crew": g.crew,
        "focus": g.focus, "over": g.over, "reason": g.reason,
        "upkeep_day": g.upkeep_day,
        "rep": g.rep, "next_event_day": g.next_event_day,
        "stock": g.stock,
        "refine_jobs": g.refine_jobs,
        "warehouse": g.warehouse,
        "sim_acc": g.sim_acc, "market_acc": g.market_acc,
        "history_acc": g.history_acc,
        "markets": g.markets,
        "explored": sorted(g.explored),
        "history": {s: {gd: [list(p) for p in pts] for gd, pts in row.items()}
                    for s, row in g.history.items()},
        "offers": {s: [c.__dict__ for c in board] for s, board in g.offers.items()},
        "active": [c.__dict__ for c in g.active],
        "ships": [s.__dict__ for s in g.ships],
        "rng": [st[0], list(st[1]), st[2]],
    }


def from_dict(d: dict) -> Game:
    g = Game.__new__(Game)
    g.seed = d.get("seed")
    g.cash = d["cash"]; g.t = d["t"]; g.crew = d["crew"]; g.focus = d["focus"]
    g.over = d["over"]; g.reason = d["reason"]; g.upkeep_day = d["upkeep_day"]
    g.rep = d.get("rep", {})
    g.next_event_day = d.get("next_event_day", EVENT_FIRST_DAY)
    g.stock = d.get("stock") or {s: {gd: float(STOCK_TARGET) for gd in GOODS}
                                  for s in SYSTEMS}
    g.refine_jobs = d.get("refine_jobs", [])
    g.warehouse = d.get("warehouse") or {s: 0 for s in SYSTEMS}
    g.sim_acc = d.get("sim_acc", 0.0)
    g.market_acc = d.get("market_acc", 0.0)
    g.history_acc = d.get("history_acc", 0.0)
    g.markets = {s: {k: float(v) for k, v in row.items()}
                 for s, row in d["markets"].items()}
    g.explored = set(d["explored"])
    g.history = {s: {k: [tuple(p) for p in pts] for k, pts in row.items()}
                 for s, row in d["history"].items()}
    g.offers = {s: [Contract(**c) for c in board]
                for s, board in d["offers"].items()}
    g.active = [Contract(**c) for c in d["active"]]
    g.ships = [Ship(**sd) for sd in d["ships"]]
    g.events = []
    r = d["rng"]
    g.rng = random.Random()
    g.rng.setstate((r[0], tuple(r[1]), r[2]))
    return g


def save(g: Game, path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(to_dict(g), f, indent=1)


def load(path) -> Game:
    with open(path, encoding="utf-8") as f:
        return from_dict(json.load(f))
