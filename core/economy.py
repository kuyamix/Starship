from __future__ import annotations

import math

from .config import (SYSTEMS, GOODS, FACTIONS, DAY_SECONDS,
                     CONTRACT_QTY_MIN, CONTRACT_QTY_MAX,
                     CONTRACT_PAY_MIN, CONTRACT_PAY_MAX, OFFER_DAYS,
                     REP_PAY_PER_POINT, REP_MIN, REP_MAX,
                     STOCK_TARGET, STOCK_EXP, STOCK_MIN_FACTOR,
                     STOCK_MAX_FACTOR, STOCK_REGEN_DAY, STOCK_NOISE,
                     MARKET_EVERY, CONTRACT_KINDS, CONTRACT_DEPOSIT,
                     rep_tier_index)
from .models import Contract


def price_from_stock(system: str, good: str, stock: float) -> float:
    base = GOODS[good] * SYSTEMS[system]["demand"][good]
    factor = (STOCK_TARGET / max(stock, 1.0)) ** STOCK_EXP
    factor = max(STOCK_MIN_FACTOR, min(STOCK_MAX_FACTOR, factor))
    return round(base * factor, 2)


def new_stock(rng):
    return {s: {g: round(STOCK_TARGET * rng.uniform(0.92, 1.08), 1)
                for g in GOODS}
            for s in SYSTEMS}


def drift_stock(stock, rng):
    frac = MARKET_EVERY / DAY_SECONDS
    for s in SYSTEMS:
        for g in GOODS:
            st = stock[s][g]
            st += (STOCK_TARGET - st) * STOCK_REGEN_DAY * frac
            st += rng.gauss(0.0, STOCK_NOISE * STOCK_TARGET) * math.sqrt(frac)
            stock[s][g] = max(1.0, round(st, 1))


def make_contract(system, markets, explored, crew, now_t, rng, rep=None) -> Contract:
    good = rng.choice(list(GOODS))

    candidates = [s for s in SYSTEMS if s != system]
    candidates.sort(key=lambda s: markets[s][good], reverse=True)
    dest = rng.choice(candidates[:2])

    faction = FACTIONS.get(dest)
    level = max(REP_MIN, min(REP_MAX, (rep or {}).get(faction, 0)))
    tier = rep_tier_index(level)

    allowed = [name for name, spec in CONTRACT_KINDS.items()
               if tier >= spec["min_tier"]]
    weights = [CONTRACT_KINDS[name]["chance"] for name in allowed]
    kind = rng.choices(allowed, weights=weights, k=1)[0]
    kspec = CONTRACT_KINDS[kind]

    qty = max(1, int(round(rng.randint(CONTRACT_QTY_MIN, CONTRACT_QTY_MAX)
                          * kspec["qty"])))
    ref = markets[dest][good]
    known = [markets[s][good] for s in explored]
    if known:
        ref = max(ref, min(known))

    bonus = 1.0 + REP_PAY_PER_POINT * level
    if tier >= 2:
        bonus += 0.10

    pay = round(qty * ref * rng.uniform(CONTRACT_PAY_MIN, CONTRACT_PAY_MAX)
                * kspec["pay"] * bonus + crew * 12, 2)
    days = rng.uniform(*OFFER_DAYS) * kspec["days"]
    return Contract(origin=system, dest=dest, good=good, qty=qty, pay=pay,
                    due_t=now_t + days * DAY_SECONDS, kind=kind,
                    deposit=round(pay * CONTRACT_DEPOSIT, 2))


def net_worth(cash, ships, markets) -> float:
    total = cash
    for s in ships:
        m = markets[s.loc]
        total += sum(s.cargo[g] * m[g] for g in GOODS)
    return total
