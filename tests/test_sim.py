import pytest
from core.game import Game
from core.config import (START_CASH, DAY_SECONDS, SYSTEMS)


def test_defaults():
    g = Game(seed=1)
    assert g.cash == START_CASH
    assert len(g.ships) == 1 and g.ships[0].name == "Hauler-1"
    assert g.crew == 2
    assert g.explored == {"Sol"}
    assert not g.over
    for s in SYSTEMS:
        assert len(g.offers[s]) == g.contract_slots()
    assert g.history["Sol"]["food"]          # one sample recorded


def test_same_seed_is_reproducible():
    a, b = Game(seed=42), Game(seed=42)
    assert a.markets == b.markets
    assert [c.pay for c in a.offers["Sol"]] == [c.pay for c in b.offers["Sol"]]


def test_buy_then_sell():
    g = Game(seed=3)
    ship = g.focus_ship
    p0 = g.markets["Sol"]["food"]
    cash0 = g.cash
    g.buy("food", 1)
    assert ship.cargo["food"] == 1
    assert g.cash == pytest.approx(cash0 - p0)
    assert g.markets["Sol"]["food"] >= p0      # trade impact pushes price up
    g.sell("food")
    assert ship.cargo["food"] == 0
    assert g.cash < cash0                      # SELL_MARGIN < 1


def test_no_cargo_space():
    g = Game(seed=3)
    g.focus_ship.cargo["food"] = g.focus_ship.cap
    g.buy("food", 1)
    assert g.focus_ship.cargo["food"] == g.focus_ship.cap


def test_send_consumes_fuel_and_arrives():
    g = Game(seed=5)
    ship = g.focus_ship
    fuel0 = ship.fuel
    cost = SYSTEMS["Alpha"]["fuel"]
    g.send(0, "Alpha")
    assert ship.fuel == fuel0 - cost
    assert ship.travel is not None
    g.run_for(60)                              # ~11.6s flight
    assert ship.travel is None
    assert ship.loc == "Alpha"
    assert "Alpha" in g.explored


def test_insufficient_fuel_blocks_jump():
    g = Game(seed=5)
    g.focus_ship.fuel = 0
    g.send(0, "Vega")
    assert g.focus_ship.travel is None


def test_accept_moves_offer_to_active():
    g = Game(seed=9)
    n_offers, n_active = len(g.offers["Sol"]), len(g.active)
    g.accept(0)
    assert len(g.offers["Sol"]) == n_offers - 1
    assert len(g.active) == n_active + 1
    assert g.active[0].accepted_t is not None


def test_deliver_pays_out():
    g = Game(seed=9)
    g.accept(0)
    c = g.active[0]
    ship = g.focus_ship
    ship.loc, ship.travel = c.dest, None
    ship.cargo[c.good] = c.qty
    cash0 = g.cash
    g.deliver(0)
    assert g.cash == pytest.approx(cash0 + c.pay)
    assert ship.cargo[c.good] == 0
    assert c not in g.active


def test_daily_upkeep_deducts():
    g = Game(seed=11)
    cash0 = g.cash
    g.run_for(DAY_SECONDS + 1)
    assert g.cash < cash0                      # only upkeep can move cash here


def test_bankrupt_ends_run():
    g = Game(seed=13)
    g.cash = -2000
    g.run_for(DAY_SECONDS + 1)
    assert g.over and "Creditors" in g.reason
