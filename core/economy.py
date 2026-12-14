from __future__ import annotations
from .config import (SYSTEMS, GOODS, FACTIONS, DRIFT_PULL, DRIFT_SIGMA,
                     DAY_SECONDS, CONTRACT_QTY_MIN, CONTRACT_QTY_MAX,
                     CONTRACT_PAY_MIN, CONTRACT_PAY_MAX, OFFER_DAYS,
                     REP_PAY_PER_POINT, REP_MIN, REP_MAX)
from .models import Contract


def new_market(system: str, rng) -> dict:
    d = SYSTEMS[system]["demand"]
    return {g: round(GOODS[g] * d[g] * rng.uniform(0.95, 1.05), 2) for g in GOODS}


def drift_markets(markets: dict, rng) -> None:
    for s in SYSTEMS:
        for g in GOODS:
            target = GOODS[g] * SYSTEMS[s]["demand"][g]
            p = markets[s][g]
            p += (target - p) * DRIFT_PULL + rng.gauss(0.0, target * DRIFT_SIGMA)
            p = min(target * 1.4, max(target * 0.6, p))
            markets[s][g] = round(p, 2)


def make_contract(system, markets, explored, crew, now_t, rng, rep=None) -> Contract:
    good = rng.choice(list(GOODS))

    # Destination = a system that actually wants this good: pick from the two
    # most expensive markets for it (never the cheapest) so you can't just
    # buy at the destination and deliver on the spot.
    candidates = [s for s in SYSTEMS if s != system]
    candidates.sort(key=lambda s: markets[s][good], reverse=True)
    dest = rng.choice(candidates[:2])

    qty = rng.randint(CONTRACT_QTY_MIN, CONTRACT_QTY_MAX)
    ref = markets[dest][good]
    known = [markets[s][good] for s in explored]
    if known:
        ref = max(ref, min(known))

    faction = FACTIONS.get(dest)
    level = max(REP_MIN, min(REP_MAX, (rep or {}).get(faction, 0)))
    bonus = 1.0 + REP_PAY_PER_POINT * level

    pay = round(qty * ref * rng.uniform(CONTRACT_PAY_MIN, CONTRACT_PAY_MAX)
                * bonus + crew * 12, 2)
    days = rng.uniform(*OFFER_DAYS)
    return Contract(origin=system, dest=dest, good=good, qty=qty, pay=pay,
                    due_t=now_t + days * DAY_SECONDS)


def net_worth(cash, ships, markets) -> float:
    total = cash
    for s in ships:
        m = markets[s.loc]
        total += sum(s.cargo[g] * m[g] for g in GOODS)
    return total
