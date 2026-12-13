# Star Freighter

A real-time space trading simulation. Buy low, fly, sell high across a small
star cluster — or take on **long-term hauling contracts** that pay out over
several trips.

Originally a single-file Kivy prototype, now split into a headless simulation
core with two interchangeable front-ends: a **PySide6 desktop app** and the
original **Kivy** UI for mobile/Pydroid.

---

## Features

- **Live economy** — 5 systems, 4 goods, prices drift every 1.5 s and respond
  to your own trades.
- **Long-term contracts** — standing orders for 24–48 units, delivered in
  2–3 loads, paid proportionally as you unload. Multi-day deadlines that scale
  with the number of trips required.
- **Fleet management** — multiple haulers, per-ship cargo and fuel, crew hiring.
- **Real-time clock** — pause freely or run at x1 / x2 / x4.
- **Two UIs** — PySide6 tabbed desktop (Fleet / Cargo / Market / Contracts /
  Map) and the Kivy mobile UI.
- **Charts** — native Qt price history with per-system lines.
- **Save slots** — three named slots, RNG state included, so a reloaded run
  continues on the exact same market path.
- **Seeded runs** — `--seed 42` reproduces a game exactly, for balancing and
  bug reports.
- **Run summary** — net worth, rank, cash, cargo value, seed, replay option.

---

## Requirements

- **Python 3.10+** (3.11 or 3.12 recommended)
- **PySide6 ≥ 6.6** for the desktop UI (includes QtCharts)
- **Kivy ≥ 2.3** only if you want the mobile UI

---

## Install & run

```bash
git clone <your-repo-url> starfreighter
cd starfreighter

python -m venv .venv
# Windows:        .venv\Scripts\activate
# Linux / macOS:  source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

### Command-line flags

| Flag | Meaning |
| --- | --- |
| `--ui qt` | PySide6 desktop UI (default) |
| `--ui kivy` | Kivy UI (mobile / Pydroid) |
| `--seed N` | Start a reproducible run from seed `N` |
| `--load PATH` | Load a save file at startup |

If PySide6 is missing, `--ui qt` falls back to Kivy automatically.

### Running on Android (Pydroid 3)

1. Install **Pydroid 3** plus the **Pydroid repository plugin**.
2. `pip install kivy`
3. Run `main.py` with `--ui kivy`.

---

## Controls (desktop UI)

| Key | Action |
| --- | --- |
| `Space` | Pause / resume |
| `1` / `2` / `3` | Speed x1 / x2 / x4 |
| `J` | Jump dialog for the focused ship |
| `R` | Refuel the focused ship |
| `B` | Buy a hauler |
| `H` | Hire crew |
| `Ctrl+S` | Save (slot picker) |
| `Ctrl+O` | Load (slot picker) |
| `Ctrl+N` | New run |
| `Ctrl+Q` | Quit |
| `Esc` | Close the current dialog |

The **Log** panel can be shown/hidden from the **View** menu.

---

## The tabs

| Tab | What it does |
| --- | --- |
| **Fleet** | One card per ship: location or travel ETA, fuel, cargo manifest, capacity. `Select` focuses a ship; the Cargo / Contracts / Map tabs all follow the focus. |
| **Cargo** | Load and unload the focused ship at its current system: buy/sell price table, good + quantity controls, space left, cash. |
| **Market** | Cross-system price grid (green = cheapest, red = dearest, `?` = uncharted) plus a price-history chart per good. |
| **Contracts** | Offers board and active contracts. Shows `Done` progress, `Ready` state, and a hint telling you exactly what is missing to unload. Double-click a row to accept or unload. |
| **Map** | Charted space. Click a system to dispatch the focused ship; hover a system for its prices. |

---

## How the game works

### Trading
Each system has a demand multiplier per good. Prices drift toward
`base_price × demand` with noise every 1.5 seconds. Buying pushes the local
price up; selling pushes it down, so dumping cargo hurts your own margin. You
sell at **90 %** of the listed price.

### Contracts (long-term)
A contract is a standing order, not a single trip:

- **Tonnage:** 24–48 units total.
- **Loads:** `ceil(qty / largest ship capacity)` — typically 2–3 trips.
- **Deadline:** `4 + 3 × loads + jitter` game-days from acceptance.
- **Payment:** proportional. Unloading 10 of 40 units pays 25 % of the total;
  the final unload closes the contract.
- **Unloading:** any docked ship at the destination carrying the right good can
  contribute. You buy the cargo yourself at whatever station is cheap.
- **Offers refresh** every 2–4.5 game-days, and a new offer is posted when you
  accept one, so boards stay stocked.

### Fleet & upkeep
- A new hauler costs `$1,500`; crew costs `$200` each.
- Every game-day you pay `$6 per crew member` plus `$4 per docked ship`.
- Cash below `-$1,500` ends the run; so does reaching **Day 60**
  (60 days × 30 s = 30 minutes at x1).

---

## Project layout

```
starfreighter/
├── main.py                 # entry point, picks the UI backend
├── requirements.txt
├── data/
│   └── systems.json        # systems, goods, map layout, lanes, colours
├── core/                   # headless simulation — no Kivy/Qt imports
│   ├── config.py           # constants + loads data/systems.json
│   ├── models.py           # Ship, Contract dataclasses + helpers
│   ├── economy.py          # market drift, contract generation, net worth
│   ├── game.py             # Game class: state, step(), actions, events
│   └── save.py             # JSON save/load incl. RNG state
├── ui_qt/                  # PySide6 desktop front-end
│   ├── app.py              # QApplication bootstrap
│   ├── theme.py            # dark stylesheet
│   ├── models.py           # Qt table models over Game
│   ├── tabs.py             # Fleet / Cargo / Market / Contracts / Map tabs
│   ├── starmap.py          # painted star map widget
│   ├── chart.py            # QtCharts price history
│   ├── dialogs.py          # save slots, run summary
│   └── main_window.py      # window, toolbar, timer, log dock
├── ui_kivy/                # original Kivy front-end (mobile)
│   ├── app.py
│   └── widgets.py
└── tests/
    ├── conftest.py
    ├── test_sim.py
    └── test_save.py
```

---

## Architecture

The important rule: **`core/` never imports a UI library.**

- `Game` owns all state (`cash`, `markets`, `ships`, `offers`, `active`) and
  exposes actions (`buy`, `sell`, `send`, `accept`, `deliver`, `hire`, …).
- The simulation advances in fixed `SIM_TICK` (1/20 s) steps via
  `Game.step()`; UIs call `Game.advance(real_dt, time_scale)`.
- Gameplay messages are pushed to `Game.events`; each UI drains that queue into
  its own log widget.
- UIs are thin adapters: Qt table models read from `Game`, and every user action
  calls a `Game` method then refreshes.

This is what makes it possible to swap front-ends without touching the rules,
and to test the whole simulation with no display attached.

### Adding a system or good

Edit `data/systems.json`:

- add an entry under `systems` with a `demand` map and a `fuel` cost,
- add a position under `layout` (normalised 0–1 coordinates),
- add the system to `lanes` for map lanes,
- add a colour under `colors`.

Goods live under `goods` with a base price. No code changes needed.

---

## Save files

- Desktop save slots: `~/.starfreighter/saves/slot1.json` … `slot3.json`
- Kivy quicksave (`Ctrl+S`): `~/.starfreighter/quicksave.json`

Saves contain the full game state **plus the RNG state**, so loading resumes
the same market drift rather than rerolling it. `Contract.delivered` defaults
to `0`, so pre-change saves load cleanly.

---

## Tuning

Most balance lives in `core/config.py`:

| Constant | Effect |
| --- | --- |
| `START_CASH` | Starting capital |
| `DAYS`, `DAY_SECONDS` | Run length and real-time per game-day |
| `SELL_MARGIN` | Fraction of listed price you receive when selling |
| `TRADE_IMPACT` | How much your own trades move prices |
| `SHIP_COST`, `SHIP_CAP` | Hauler price and cargo capacity |
| `CREW_COST`, `CREW_WAGE` | Crew hiring and daily wages |
| `BANKRUPT` | Cash level that ends the run |
| `CONTRACT_QTY_MIN/MAX` | Total tonnage per contract |
| `CONTRACT_PAY_MIN/MAX` | Payout multiplier vs destination price |
| `OFFER_DAYS` | How long a board offer sits before refreshing |
| `DELIVERY_BASE_DAYS`, `DELIVERY_DAYS_PER_TRIP`, `DELIVERY_JITTER_DAYS` | Accepted-contract deadline |

---

## Tests

The simulation is fully headless, so the suite runs without a display:

```bash
pip install pytest
pytest -q
```

Covers: default setup, seed reproducibility, trading and price impact,
dispatch and arrival, fuel limits, contract accept/partial delivery/completion,
daily upkeep, bankruptcy, and save/load round-trips including RNG state.

---

## Packaging (optional)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name StarFreighter \
    --add-data "data:data" main.py
```

Build the Windows `.exe` on Windows; build Linux/macOS binaries on their own
platforms. `--windowed` hides the console for the Qt UI.

---

## Roadmap

- **Phase 3** — ship classes (hauler / fast / heavy), upgrades, faction
  reputation affecting contract payouts, random events.
- **Phase 4** — larger map (10–12 systems, 6–8 goods), lane travel times,
  deeper fog-of-war.
- **Phase 5** — packaging as a desktop build, options menu, chart performance
  for long runs.

---

## License

TBD — add a `LICENSE` file before distributing. Note that PySide6 is LGPLv3 and
Kivy is MIT; both are fine for source distribution and typical desktop apps.
