# Trading Journal

A local Flask-based trading journal tailored for Interactive Brokers (IBKR) traders, with FIFO trade-campaign tracking, interactive candlestick charts, Finviz market-group & economic-calendar integration, trade journaling, and Obsidian Markdown export.

## Features

- **Dashboard (`/`)**: Strategy KPIs (win rate, breakeven thresholds, profit factor, expectancy, avg trade return vs. capital-weighted return, Avg R), sizing quality correlation, open positions & open risk, monthly goal progress, risk alerts (including cached Finviz high-impact macro alerts), position size calculator with 1R/2R/3R targets, clickable 90-day daily P&L heatmap, and Equity / Drawdown % curve toggle.
- **Trades (`/v3/trades`)**: Automatic lifecycle campaign grouping for trims and re-adds, filters by ticker/setup/tag, status, direction (Long/Short), outcome (Win/Loss), year, and day, sortable columns, filtered summary KPIs, manual trade entry, and per-fill drilldown (`/v3/trades?raw=1`).
- **Interactive Trade Charts & Journal (`/v3/chart`)**: TradingView Lightweight Charts with daily (EMA10/21, SMA50/200) and intraday (VWAP, EMA6/20) overlays, log/linear toggle, Entry/Exit/Stop/Target price lines, previous/next trade navigation (`←`/`→`), and a full **Trade Journal** editor (setup, emotion, market, stop loss, take profit, plan adherence, 1–5 star rating, tags, and live Markdown preview) with optional **Obsidian export** (`obsidian_notes/`).
- **Analytics (`/analytics`)**: Chronological performance histogram (P&L, Return %, R-Multiple) with click-to-inspect bars, worst trades by capital impact, and breakdowns by month, direction (Long vs Short), ticker, setup, emotion, market, day of week, hour, and plan discipline.
- **Calendar (`/calendar`)**: Monthly P&L grid with weekly totals, month KPIs (trading days, green/red day win rate, best/worst day), and Finviz high-impact macro event indicators (`⚡`).
- **Market Groups (`/market-groups`)**: Finviz industry performance scanner across 1D/1W/1M/3M/6M/1Y/YTD, concurrent Top-10 performer popups with peer clustering, and ticker lookup modal with GAAP EPS & Sales trends.
- **IBKR Importer (`/v3/import` & CLI)**: Import via IBKR Flex Web Service XML or Activity Statement HTML with direction-aware FIFO matching for longs, shorts, trims, and flips. Also supports IBKR cash interest & withholding import (`/import`, `/interest-history`), CSV export (`/export.csv`), and full `.zip` backup (`/backup.zip`).

## Setup & Run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open [http://localhost:5000](http://localhost:5000).

## CLI Tools

Import IBKR trades from the command line:

```bash
python v3_import_ibkr_trades.py --html-file /path/to/statement.htm
python v3_import_ibkr_trades.py --token <FLEX_TOKEN> --query-id <QUERY_ID>
```

Run capital-impact sizing analysis:

```bash
python script.py --top 10
```

## Keyboard Shortcuts

- `g` then `d` / `m` / `t` / `a` / `c` / `i` / `s` — Navigate to Dashboard / Market Groups / Trades / Analytics / Calendar / IBKR Import / Settings
- `/` — Focus search input
- `n` — Open New Manual Trade modal (on Trades page)
- `←` / `→` — Previous / Next trade (on Chart page)
- `?` — Show shortcuts help

## Running Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

