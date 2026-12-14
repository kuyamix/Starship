# Star Freighter

A real-time space trading simulation. Buy low, fly, sell high across a small
star cluster — or take on **long-term hauling contracts** that pay out over
several trips, then put a route on autopilot.

Originally a single-file Kivy prototype, now a headless simulation core with
two front-ends: a **PySide6 desktop app** and a **Kivy UI** for mobile/Pydroid.

---

## Highlights

- **Live economy** — 5 systems, 4 goods, prices drift every 1.5 s and react to
  your own trades.
- **Long-term contracts** — 24–48 unit standing orders, delivered in 2–3
  loads over days, paid proportionally as you unload.
- **Ship classes & upgrades** — Hauler / Runner / Freighter, plus cargo pods,
  fuel tanks and engine upgrades.
- **Faction reputation** — completing contracts to a faction raises its
  payout bonus; dropping or expiring one hurts it.
- **Trade lanes** — lane jumps are 25 % cheaper in fuel; direct "uncharted"
  jumps cost +50 %.
- **Route planner** — script `go → buy → deliver → refuel → …`, see the fuel
  bill, then **Enact route** and let the ship run.
- **Random events** — demand surges, gluts and pirate tolls.
- **Two UIs** — PySide6 tabbed desktop and a parity Kivy UI.
- **Save slots** — three slots (Qt), quicksave (Kivy); RNG state is saved, so
  a reloaded run continues on the same market path.
- **Seeded runs** — `--seed 42` reproduces a game exactly.

---

## Requirements

- **Python 3.10+**
- **PySide6 ≥ 6.6** for the desktop UI (includes QtCharts)
- **Kivy ≥ 2.3** for the mobile UI (Pydroid)

---

## Install & run

```bash
git clone <your-repo-url> starfreighter
cd starfreighter

python -m venv .venv
# Windows:        .venv\Scripts\activate
# Linux / macOS:  source .venv/bin/activate

pip install -r requirements.txt
python main.py                  # PySide6 desktop UI (default)
python main.py --ui kivy        # Kivy UI
python main.py --seed 42        # reproducible run
python main.py --load path/to/slot1.json
```

If PySide6 is unavailable, `--ui qt` falls back to Kivy automatically.

### Command-line flags

| Flag | Meaning |
|---|---|
| `--ui qt` | PySide6 desktop UI (default) |
| `--ui kivy` | Kivy UI (mobile / Pydroid) |
| `--seed N` | Start a reproducible run from seed `N` |
| `--load PATH` | Load a save file at startup |

### Android / Pydroid 3

1. Install **Pydroid 3** and the **Pydroid repository plugin**.
2. `pip install kivy` (via Pydroid's Pip screen).
3. Run `main.py` with `--ui kivy`.

---

## Controls (desktop UI)

| Key | Action |
|---|---|
| `Space` | Pause / resume |
| `1` / `2` / `3` | Speed x1 / x2 / x4 |
| `J` | Jump dialog for the focused ship |
| `R` | Refuel the focused ship |
| `U` | Unload all here |
| `B` | Open the Shipyard tab |
| `H` | Hire crew |
| `Ctrl+S` | Save (slot picker) |
| `Ctrl+O` | Load (slot picker) |
| `Ctrl+N` | New run |
| `Ctrl+Q` | Quit |
| `Esc` | Close the current dialog |

The **Log** dock is toggled from the **View** menu.

---

## The tabs

| Tab | What it does |
|---|---|
| **Fleet** | One card per ship: class, location/travel ETA, fuel, cargo manifest, capacity, upgrades. `Select` sets the focused ship; other tabs follow it. |
| **Cargo** | Load/unload the focused ship at its current system: price table, good/qty controls, space left, cash. |
| **Market** | Cross-system price grid (green cheapest, red dearest, `?` uncharted) plus a price-history chart per good. |
| **Contracts** | Offers board and active contracts: `Done` progress, `Ready` state, hints, **Unload all here**, Reputation line. |
| **Map** | Charted space; click a system to dispatch the focused ship. |
| **Shipyard** | Buy a ship class and install upgrades for the focused ship. |
| **Route** | Build a step list, inspect the fuel estimate, **Enact route** / **Stop route**. |

---

## How the game works

### Trading
Each system has a per-good demand multiplier. Prices drift toward
`base_price × demand` with noise every 1.5 s. Buying pushes the local price
up, selling pushes it down. You sell at **90 %** of the listed price.

### Contracts (long-term)
A contract is a standing order, not a single trip:

- **Tonnage:** 24–48 units total.
- **Loads:** `ceil(qty / largest ship cap)` — typically 2–3 trips.
- **Deadline:** `4 + 3 × loads + jitter` game-days from acceptance.
- **Payment:** proportional — unloading 10 of 40 pays 25 %, the final unload
  closes the contract.
- **Unloading:** any docked ship at the destination carrying the good can
  contribute; `Unload all here` drains every deliverable contract.
- **Destination:** chosen from the **two most expensive markets for that
  good** (never the cheapest) — so a contract is never a free buy-at-dest loop.
- **Offers refresh** every 2–4.5 game-days; accepting one posts a replacement
  so boards stay stocked.

### Trade lanes & fuel
Every jump costs fuel based on its destination, then the route decides the
multiplier:

- **Lane jump** (pair listed in `LANES`): `−25 %` fuel.
- **Direct jump** to a non-adjacent system: `+50 %` fuel (uncharted space).

The route planner's **via lanes** option expands a destination into cheap lane
hops (shortest path via BFS).

### Travel time
```
duration = (TRAVEL_BASE_SECONDS + cost × TRAVEL_PER_FUEL) / ship.speed
```
Both constants live in `core/config.py` (`TRAVEL_BASE_SECONDS`,
`TRAVEL_PER_FUEL`). Ship speed multipliers (Runner x1.6, Freighter x0.75, plus
engines) divide the result.

### Ship classes
| Class | Capacity | Tank | Speed | Cost |
|---|---|---|---|---|
| Hauler | 20 | 100 | x1.00 | $1,500 |
| Runner | 12 | 80 | x1.60 | $1,200 |
| Freighter | 40 | 140 | x0.75 | $3,200 |

### Upgrades (per ship, max level 3)
| Upgrade | Effect | Cost |
|---|---|---|
| Cargo pod | +8 capacity | $700 |
| Fuel tanks | +30 tank | $450 |
| Engine | +15 % speed | $850 |

### Reputation
Each system belongs to a **faction** (`Federation`, `Guild`, `Frontier`).
Contract pay scales **+5 % per reputation point** with the destination
faction (clamped −10 … +20). Completing a contract: +1; dropping or letting
one expire: −1.

### Events
Every 4–8 game-days (first at day 5) one fires:

- **Demand surge** — a good in a system +35 %.
- **Glut** — a good in a system −30 %.
- **Pirate toll** — lose $80–200.

### Fleet & upkeep
- Crew: $200 to hire; every game-day you pay **$6 per crew member** plus
  **$4 per docked ship**.
- Crew count also raises contract slots per board (`min(5, 1 + crew)`).
- Cash below **−$1,500** ends the run; so does **Day 60** (60 × 30 s = 30 min
  at x1).
- Rank at the end: Deckhand < $3,000 < Trader < $6,000 < Merchant < $12,000
  < Fleet Owner (net worth).

---

## Route planner

The **Route** tab is a scripted sequence of steps for the focused ship:

| Step | Meaning |
|---|---|
| `go <system>` | Fly there (lane jumps are cheap; use "Go lane" to auto-expand). |
| `buy <good> <qty>` | Buy qty (0 = buy max) at the current system. |
| `sell <good> <qty>` | Sell qty (0 = sell all). |
| `deliver` | Unload all deliverable contracts at the current system. |
| `refuel` | Fill the tank (costs cash). |

- Steps are **not automatic**: build the list, then press **Enact route**
  (**Stop** pauses after the current jump). A finished route disarms itself.
- The fuel line shows `fuel / plan needs / off-lane jumps`. If the plan can't
  pay for a `go`, it stops on a **BLOCKED** reason (e.g. "add a refuel step").
- Edit freely: **Remove selected** (the X on a row), Remove last, Clear,
  Retry.
- After a route finishes, the ship idles until you give another command.

---

## Project layout

```
starfreighter/
├── main.py                 # entry point, picks the UI backend
├── requirements.txt
├── .gitignore
├── data/
│   └── systems.json        # systems, goods, map layout, lanes, colours, factions
├── core/                   # headless simulation — no Kivy/Qt imports
│   ├── config.py           # constants + loads data/systems.json
│   ├── models.py           # Ship, Contract dataclasses + helpers
│   ├── economy.py          # market drift, contract generation, net worth
│   ├── routes.py           # lane_path(), go_steps(), step()
│   ├── game.py             # Game: state, step(), actions, plans, events
│   └── save.py             # JSON save/load incl. RNG state
├── ui_qt/                  # PySide6 desktop front-end
│   ├── app.py / theme.py / models.py / dialogs.py
│   ├── tabs.py             # Fleet / Cargo / Market / Contracts / Map / Shipyard
│   ├── plan_tab.py         # Route tab
│   ├── starmap.py / chart.py
│   └── main_window.py      # window, toolbar, timer, log dock
├── ui_kivy/                # Kivy front-end (parity, for Pydroid)
│   ├── widgets.py          # StarMap, LineChart, labels
│   └── app.py              # the seven tabs
└── tests/
    ├── conftest.py
    └── test_sim.py
```

### Adding a system or good

Edit `data/systems.json`:

- add a system under `systems` with its `demand` map, `fuel` cost and `faction`,
- add a position under `layout` (normalised 0–1),
- add the system to `lanes` for map lanes,
- add a colour under `colors`.

Goods live under `goods` with a base price. No code changes needed.

---

## Architecture

The rule: **`core/` never imports a UI library.**

- `Game` owns all state and exposes actions (`buy`, `sell`, `send`, `accept`,
  `deliver`, `deliver_all`, `start_plan`, `buy_ship`, `buy_upgrade`, …).
- The sim advances in fixed `SIM_TICK` (1/20 s) steps via `Game.step()`;
  UIs call `Game.advance(real_dt, time_scale)`.
- Gameplay messages go to `Game.events`; each UI drains that queue.
- UIs are thin adapters — Qt models/tabs and Kivy widgets both only read
  `Game` and call its methods.
- Seeded RNG state is stored in saves (`rng.getstate()`), making runs exactly
  reproducible.

---

## Saves

- Qt desktop slots: `~/.starfreighter/saves/slot1.json` … `slot3.json`
- Kivy quicksave: `~/.starfreighter/quicksave.json`

Saves contain full game state plus RNG state. `Contract.delivered` and the
newer `Ship` fields default cleanly, so older saves still load.

---

## Tuning (`core/config.py`)

| Constant | Effect |
|---|---|
| `START_CASH`, `BANKRUPT` | Starting capital / ruin threshold |
| `DAYS`, `DAY_SECONDS` | Run length and real seconds per game-day |
| `SELL_MARGIN`, `TRADE_IMPACT` | Sale fraction; how much your trades move prices |
| `SHIP_CLASSES`, `UPGRADES` | Ship class stats/costs; upgrade effects/costs |
| `CREW_COST`, `CREW_WAGE`, `DOCK_FEE` | Hiring and daily upkeep |
| `CONTRACT_QTY_MIN/MAX`, `CONTRACT_PAY_MIN/MAX` | Contract size and multiplier |
| `OFFER_DAYS`, `DELIVERY_BASE_DAYS`, `DELIVERY_DAYS_PER_TRIP`, `DELIVERY_JITTER_DAYS` | Offer lifetime and accepted deadline |
| `LANE_DISCOUNT`, `OFFLANE_PENALTY` | Trade-lane fuel rule |
| `TRAVEL_BASE_SECONDS`, `TRAVEL_PER_FUEL` | Travel duration formula |
| `EVENT_FIRST_DAY`, `EVENT_INTERVAL_DAYS` | Event cadence |
| `REP_PAY_PER_POINT`, `REP_MIN`, `REP_MAX` | Reputation payout curve |

---

## Tests

The simulation is headless — the suite runs without a display:

```bash
pip install pytest
pytest -q
```

Covers: defaults, seed reproducibility, contract destination rule, long-term
contracts (partial/completion/batch), reputation pay, trading, lane fuel
discounts, travel time, upkeep/bankruptcy, events, ship classes, upgrades,
route planner (enact block removal), lane path helpers, and save/load
round-trips including RNG state.

---

## Packaging (optional)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name StarFreighter \
    --add-data "data:data" main.py
```

Build the Windows `.exe` on Windows; build Linux/macOS binaries per platform.

---

## Roadmap

- **Phase 4** — larger map (10–12 systems, 6–8 goods), deeper fog-of-war,
  route-planner improvements.
- **Phase 5** — packaging, options menu, chart performance for long runs.

---

## License

TBD — add a `LICENSE` before distributing. PySide6 is LGPLv3, Kivy is MIT.
