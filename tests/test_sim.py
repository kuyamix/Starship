"""Headless tests for the Star Freighter simulation core."""

import random

import pytest

from core.game import Game
from core.config import (START_CASH, DAYS, DAY_SECONDS, SYSTEMS, GOODS,
                         FACTIONS, FACTION_NAMES, LANE_PAIRS,
                         CONTRACT_QTY_MIN, CONTRACT_QTY_MAX)
from core.economy import make_contract
from core.routes import lane_path, go_steps
from core.save import save, load


# ------------------------------------------------------------- setup

def test_defaults():
    g = Game(seed=1)
    assert g.cash == START_CASH
    assert len(g.ships) == 1
    assert g.ships[0].name == "Hauler-1"
    assert g.ships[0].cls == "hauler"
    assert g.ships[0].cap == 20
    assert g.crew == 2
    assert g.explored == {"Sol"}
    assert not g.over
    assert set(g.rep) == set(FACTION_NAMES)
    assert all(v == 0 for v in g.rep.values())
    for s in SYSTEMS:
        assert len(g.offers[s]) == g.contract_slots()
    assert g.history["Sol"]["food"]


def test_same_seed_is_reproducible():
    a, b = Game(seed=42), Game(seed=42)
    assert a.markets == b.markets
    assert [c.pay for c in a.offers["Sol"]] == [c.pay for c in b.offers["Sol"]]


# --------------------------------------------------------- contracts

def test_contract_dest_is_a_wanted_system():
    g = Game(seed=1)
    for s in SYSTEMS:
        for c in g.offers[s]:
            assert c.dest != s
            prices = {x: g.markets[x][c.good] for x in SYSTEMS if x != s}
            top2 = sorted(prices, key=prices.get, reverse=True)[:2]
            assert c.dest in top2
            assert c.dest != min(prices, key=prices.get)
            assert CONTRACT_QTY_MIN <= c.qty <= CONTRACT_QTY_MAX


def test_accept_adds_active_and_refills_board():
    g = Game(seed=9)
    n_offers = len(g.offers["Sol"])
    g.accept(0)
    assert len(g.active) == 1
    assert len(g.offers["Sol"]) == n_offers          # board topped up
    assert g.active[0].accepted_t is not None
    assert g.active[0].delivered == 0
    assert g.active[0].due_t - g.t > 5 * DAY_SECONDS


def test_partial_delivery_keeps_contract():
    g = Game(seed=9)
    g.accept(0)
    c = g.active[0]
    ship = g.focus_ship
    ship.loc, ship.travel = c.dest, None
    ship.cargo[c.good] = 5
    cash0 = g.cash
    g.deliver(0)
    assert c.delivered == 5
    assert c in g.active
    assert g.cash == pytest.approx(cash0 + round(c.pay * 5 / c.qty, 2))


def test_deliver_completes_contract_and_rep():
    g = Game(seed=9)
    g.accept(0)
    c = g.active[0]
    ship = g.focus_ship
    ship.loc, ship.travel = c.dest, None
    ship.cargo[c.good] = c.qty
    cash0 = g.cash
    g.deliver(0)
    assert c not in g.active
    assert g.cash == pytest.approx(cash0 + c.pay)
    assert g.rep[FACTIONS[c.dest]] == 1


def test_deliver_all_batch():
    g = Game(seed=9)
    g.accept(0)
    g.accept(0)
    c1, c2 = g.active[0], g.active[1]
    for c in (c1, c2):
        c.dest, c.good, c.qty, c.delivered = "Vega", "food", 10, 0
    ship = g.focus_ship
    ship.loc, ship.travel = "Vega", None
    ship.cargo["food"] = 20
    paid = g.deliver_all()
    assert c1.complete and c2.complete
    assert g.active == []
    assert ship.cargo["food"] == 0
    assert paid == pytest.approx(c1.pay + c2.pay)


def test_rep_bonus_increases_pay():
    g = Game(seed=1)
    r1, r2 = random.Random(123), random.Random(123)
    c1 = make_contract("Sol", g.markets, g.explored, 2, 0.0, r1, rep={})
    c2 = make_contract("Sol", g.markets, g.explored, 2, 0.0, r2,
                       rep={FACTIONS[c1.dest]: 10})
    assert c1.dest == c2.dest
    assert c2.pay > c1.pay


# -------------------------------------------------------------- trade

def test_buy_then_sell():
    g = Game(seed=3)
    ship = g.focus_ship
    p0 = g.markets["Sol"]["food"]
    cash0 = g.cash
    g.buy("food", 1)
    assert ship.cargo["food"] == 1
    assert g.cash == pytest.approx(cash0 - p0)
    assert g.markets["Sol"]["food"] >= p0
    g.sell("food")
    assert ship.cargo["food"] == 0
    assert g.cash < cash0                            # SELL_MARGIN < 1


def test_no_cargo_space():
    g = Game(seed=3)
    g.focus_ship.cargo["food"] = g.focus_ship.cap
    g.buy("food", 1)
    assert g.focus_ship.cargo["food"] == g.focus_ship.cap


def test_send_consumes_fuel_and_arrives():
    g = Game(seed=5)
    ship = g.focus_ship
    fuel0 = ship.fuel
    cost = g.jump_cost("Sol", "Alpha")
    g.send(0, "Alpha")
    assert ship.fuel == fuel0 - cost
    assert ship.travel is not None
    g.run_for(ship.travel["dur"] + 1)        # whatever the config says
    assert ship.travel is None
    assert ship.loc == "Alpha"
    assert "Alpha" in g.explored

def test_insufficient_fuel_blocks_jump():
    g = Game(seed=5)
    g.focus_ship.fuel = 0
    g.send(0, "Vega")
    assert g.focus_ship.travel is None


def test_lane_discount_and_offlane_penalty():
    g = Game(seed=1)
    assert g.jump_cost("Sol", "Alpha") < SYSTEMS["Alpha"]["fuel"]
    assert g.jump_cost("Sol", "Vega") > SYSTEMS["Vega"]["fuel"]
    assert frozenset(("Sol", "Alpha")) in LANE_PAIRS


def test_travel_time_scales_with_speed():
    g = Game(seed=1)
    t1 = g.travel_time(40, 1.0)
    assert g.travel_time(40, 2.0) == pytest.approx(t1 / 2)


# ----------------------------------------------------------- upkeep etc.

def test_daily_upkeep_deducts():
    g = Game(seed=11)
    cash0 = g.cash
    g.run_for(DAY_SECONDS + 1)
    assert g.cash < cash0


def test_bankrupt_ends_run():
    g = Game(seed=13)
    g.cash = -2000
    g.run_for(1)
    assert g.over and "Creditors" in g.reason


def test_event_fires_by_day_six():
    g = Game(seed=2)
    g.run_for(6 * DAY_SECONDS + 1)
    text = " | ".join(g.events)
    assert ("Demand surge" in text or "Glut" in text or "Pirate toll" in text)


# ---------------------------------------------------- shipyard/upgrades

def test_buy_ship_classes():
    g = Game(seed=4)
    g.cash = 10000
    g.buy_ship("runner")
    runner = g.ships[-1]
    assert runner.cls == "runner"
    assert runner.cap == 12
    assert runner.speed > 1.0


def test_upgrade_raises_capacity():
    g = Game(seed=4)
    g.cash = 10000
    cap0 = g.focus_ship.cap
    g.buy_upgrade(0, "pod")
    assert g.focus_ship.cap == cap0 + 8
    assert g.focus_ship.upgrades["pod"] == 1


# ------------------------------------------------------------- plans

def test_plan_requires_enact():
    g = Game(seed=1)
    g.add_plan_step(0, {"kind": "go", "arg": "Alpha", "qty": 0})
    g.run_for(1)
    assert g.ships[0].loc == "Sol"                   # not active yet
    g.start_plan(0)
    wait = g.travel_time(g.jump_cost("Sol", "Alpha"), g.ships[0].speed)
    g.run_for(wait + 2)
    assert g.ships[0].loc == "Alpha"
    assert g.ships[0].plan_i == 1
    assert g.ships[0].plan_active is False           # complete -> disarmed


def test_plan_blocks_without_fuel():
    g = Game(seed=1)
    g.ships[0].fuel = 0
    g.add_plan_step(0, {"kind": "go", "arg": "Alpha", "qty": 0})
    g.start_plan(0)
    g.run_for(1)
    assert "fuel" in g.ships[0].plan_blocked
    assert g.ships[0].loc == "Sol"


def test_remove_plan_step_adjusts_pointer():
    g = Game(seed=1)
    ship = g.ships[0]
    ship.plan = [{"kind": "go", "arg": "Alpha", "qty": 0},
                 {"kind": "go", "arg": "Vega", "qty": 0},
                 {"kind": "go", "arg": "Rigel", "qty": 0}]
    ship.plan_i = 2
    g.remove_plan_step(0, 0)
    assert ship.plan_i == 1
    assert len(ship.plan) == 2


def test_remove_plan_step_clears_block():
    g = Game(seed=1)
    g.ships[0].fuel = 0
    g.add_plan_step(0, {"kind": "go", "arg": "Alpha", "qty": 0})
    g.start_plan(0)
    g.run_for(1)
    assert g.ships[0].plan_blocked
    g.remove_plan_step(0, 0)
    assert g.ships[0].plan_blocked == ""


def test_plan_fuel_estimate():
    g = Game(seed=1)
    g.add_plan_step(0, {"kind": "go", "arg": "Alpha", "qty": 0})
    est = g.plan_fuel_estimate(0)
    assert est["total"] == g.jump_cost("Sol", "Alpha")
    assert est["ok"] is True
    assert est["offlane"] == 0

    g.run_for(0)  # no-op, keep structure
    g.ships[0].fuel = 0
    assert g.plan_fuel_estimate(0)["ok"] is False


def test_lane_path_and_go_steps():
    path = lane_path("Sol", "Cygnus")
    assert path[0] == "Sol" and path[-1] == "Cygnus"
    for a, b in zip(path, path[1:]):
        assert frozenset((a, b)) in LANE_PAIRS

    steps = go_steps("Sol", "Cygnus", via_lanes=True)
    assert len(steps) == len(path) - 1
    assert all(st["kind"] == "go" for st in steps)


# ------------------------------------------------------------- save

def test_save_load_roundtrip(tmp_path):
    g = Game(seed=21)
    g.buy("food", 3)
    g.send(0, "Vega")
    g.run_for(2.0)

    path = tmp_path / "s.json"
    save(g, path)
    h = load(path)

    assert h.cash == g.cash
    assert h.t == pytest.approx(g.t)
    assert h.ships[0].cargo == g.ships[0].cargo
    assert h.ships[0].travel == g.ships[0].travel
    assert h.markets == g.markets
    assert h.explored == g.explored
    assert h.rep == g.rep
    assert [h.rng.random() for _ in range(5)] == [g.rng.random() for _ in range(5)]
    
def test_stock_trade_moves_price():
    g = Game(seed=3)
    p0 = g.markets["Sol"]["food"]
    st0 = g.stock["Sol"]["food"]
    g.buy("food", 10)
    assert g.stock["Sol"]["food"] < st0
    assert g.markets["Sol"]["food"] > p0


def test_stock_caps_buy():
    g = Game(seed=3)
    g._set_stock("Sol", "food", 3)
    g.buy("food", 10)
    assert g.focus_ship.cargo["food"] == 3
    assert g.stock["Sol"]["food"] == 0


def test_refine_batch_and_collect():
    g = Game(seed=1)                 # starts at Sol, refinery rate 60/day
    ship = g.focus_ship
    ship.cargo["ore"] = 20
    cash0 = g.cash
    assert g.refine(5) == 5          # 5 metal from 10 ore
    assert ship.cargo["ore"] == 10
    assert g.cash == cash0 - 25      # flat fee
    g.run_for(10)                    # 0.25d = 7.5s
    assert g.warehouse["Sol"] == 5
    g.collect_refined()
    assert ship.cargo["metal"] == 5
