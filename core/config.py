from __future__ import annotations
import json
import sys
from pathlib import Path

START_CASH    = 2500
DAYS          = 60
DAY_SECONDS   = 120.0
RUN_SECONDS   = DAYS * DAY_SECONDS
SIM_TICK      = 1 / 20.0
MARKET_EVERY  = 1.5
HISTORY_EVERY = DAY_SECONDS / 8
UI_HZ         = 4.0

TANK          = 100
FUEL_PRICE    = 1.0
CREW_COST     = 200
CREW_WAGE     = 6.0
DOCK_FEE      = 4.0
SHIP_COST     = 1500
SHIP_CAP      = 20
SELL_MARGIN   = 0.9
BANKRUPT      = -1500
DRIFT_PULL    = 0.05
DRIFT_SIGMA   = 0.02
TRADE_IMPACT  = 0.004

# --- ships -----------------------------------------------------------
SHIP_CLASSES = {
    "hauler":    {"name": "Hauler",    "cap": 20, "tank": 100, "speed": 1.00, "cost": 1500},
    "runner":    {"name": "Runner",    "cap": 12, "tank": 80,  "speed": 1.60, "cost": 1200},
    "freighter": {"name": "Freighter", "cap": 40, "tank": 140, "speed": 0.75, "cost": 3200},
}

UPGRADES = {
    "pod":    {"name": "Cargo pod",  "cap": 8,      "cost": 700, "max": 3},
    "tank":   {"name": "Fuel tanks", "tank": 30,    "cost": 450, "max": 3},
    "engine": {"name": "Engine",     "speed": 0.15, "cost": 850, "max": 3},
}

# --- contracts -------------------------------------------------------
CONTRACT_QTY_MIN      = 24
CONTRACT_QTY_MAX      = 48
CONTRACT_PAY_MIN      = 1.15
CONTRACT_PAY_MAX      = 1.35
OFFER_DAYS            = (2.0, 4.5)
DELIVERY_BASE_DAYS    = 4.0
DELIVERY_DAYS_PER_TRIP = 3.0
DELIVERY_JITTER_DAYS  = 3.0

# --- events ----------------------------------------------------------
EVENT_FIRST_DAY      = 5
EVENT_INTERVAL_DAYS  = (4, 8)
REP_PAY_PER_POINT    = 0.05
REP_MIN, REP_MAX     = -10, 20


def data_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "data"
    return Path(__file__).resolve().parent.parent / "data"


with open(data_dir() / "systems.json", encoding="utf-8") as _f:
    _DATA = json.load(_f)

SYSTEMS        = _DATA["systems"]
GOODS          = _DATA["goods"]
LAYOUT         = {k: tuple(v) for k, v in _DATA["layout"].items()}
LANES          = [tuple(x) for x in _DATA["lanes"]]
SYSTEM_COLORS  = {k: tuple(v) for k, v in _DATA["colors"].items()}

FACTIONS       = {s: cfg.get("faction", "Independent") for s, cfg in SYSTEMS.items()}
FACTION_NAMES  = sorted(set(FACTIONS.values()))

# --- trade lanes -----------------------------------------------------
LANE_DISCOUNT   = 0.25   # 25% off fuel for jumping along a charted lane
OFFLANE_PENALTY = 0.50   # +50% for a direct jump through uncharted space
LANE_PAIRS = {frozenset(p) for p in LANES}

# --- travel time ------------------------------------------------------
TRAVEL_BASE_SECONDS = 40.0   # was hard-coded 8.0
TRAVEL_PER_FUEL     = 0.15   # was hard-coded 0.08

# --- supply / stock ----------------------------------------------------
STOCK_TARGET      = 120
STOCK_EXP         = 0.45
STOCK_MIN_FACTOR  = 0.55
STOCK_MAX_FACTOR  = 1.75
STOCK_REGEN_DAY   = 0.20
STOCK_NOISE       = 0.04

# --- refining ----------------------------------------------------------
REFINE_IN        = "ore"
REFINE_IN_QTY    = 2
REFINE_OUT       = "metal"
REFINE_OUT_QTY   = 1
REFINE_FEE       = 25
REFINE_MIN_DAYS  = 0.25

# --- contract kinds / bonds / tiers -----------------------------------
CONTRACT_KINDS = {
    "standard": {"chance": 0.55, "pay": 1.00, "qty": 1.00, "days": 1.00, "min_tier": 0},
    "rush":     {"chance": 0.20, "pay": 1.60, "qty": 0.75, "days": 0.55, "min_tier": 1},
    "priority": {"chance": 0.10, "pay": 1.80, "qty": 1.25, "days": 1.00, "min_tier": 2},
    "bulk":     {"chance": 0.15, "pay": 1.20, "qty": 2.00, "days": 1.00, "min_tier": 3},
}
CONTRACT_DEPOSIT      = 0.10    # bond = pay * this, escrowed on accept
CONTRACT_FAIL_REP     = -2      # rep change on drop / expiry
CONTRACT_MIN_DAYS     = 2.5
CONTRACT_CHAIN_CHANCE = 0.35
CONTRACT_CHAIN_MAX    = 2
CONTRACT_CHAIN_QTY    = 1.3
CONTRACT_CHAIN_PAY    = 1.4

REP_TIER_AT    = (0, 5, 12, 20)
REP_TIER_NAMES = ("Neutral", "Known", "Trusted", "Partner")


def rep_tier_index(level: int) -> int:
    idx = 0
    for i, at in enumerate(REP_TIER_AT):
        if level >= at:
            idx = i
    return idx


def rep_tier(level: int) -> str:
    return REP_TIER_NAMES[rep_tier_index(level)]

# goods that are never sold on the market - only made by refining
MANUFACTURED = {REFINE_OUT}              # {"metal"}