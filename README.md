# FinVision

FinVision is a local financial-research dashboard for US equities (Bursa Malaysia optional). It is a **Python + Streamlit** application that retrieves market data through `yfinance` and provides intraday, swing, long-term, options, market, valuation, and research tools, chart-first, with optional AI summaries and Telegram/Discord/email alerts.

> Research and educational use only; it is not financial advice.

## Requirements

- Python 3.10 or later (Python 3.11 is a good default)
- An internet connection for live market data

No API key is required for the scanners. AI summaries and alerts are optional and configured in `.env` (see below).

## Quick start on Windows

Double-click **`Start FinVision.bat`**. The first run creates the Python environment and installs packages (about 5 minutes). Every start after that pulls the latest version from GitHub and opens **FinVision OPS** at http://localhost:8600. The **Classic** dashboard runs alongside it at http://localhost:8501. Close the black window to stop both.

## 🤖 AI Trading Desk (live paper trading)

Claude's bot trades a **paper account only** with its own budget (default **$5,000**; the bot keeps its own books even if the broker's paper balance is larger) during US market hours (9:30–16:00 New York), and studies after the close. There is no code path to a real-money account.

- **Brokers:** Moomoo OpenAPI via OpenD (simulated environment, stocks + options), Webull OpenAPI sandbox (paper keys; production hosts are refused), Alpaca paper, or the built-in simulator on live Yahoo prices. Broker SDKs install from `scanner/requirements-brokers.txt` and are optional. `FINVISION_BROKER=auto` picks the first one that connects.
- **Playbooks:** opening-range breakout on 5-minute bars (calls when relative volume is extreme), breakdowns via puts when SPY is red, and swing entries from the Swing scanner. Intraday trades close before the bell.
- **Every decision explained:** each buy, sell, skip, stop adjustment and rule change is logged with the reasons and the plan (entry, stop, target, $ at risk, exit rule).
- **Risk:** pattern-day-trader guard under $25k (3 day trades per 5 sessions), per-trade risk, max positions, max % per name, daily loss limit (halts and flattens intraday trades), and protect mode once the daily target is banked (stops to breakeven, no new intraday trades).
- **Options:** call/put debit spreads first (cheaper, max loss = debit), single options near 0.6 delta if no spread fits; swing setups as 30–60-day call spreads; skipped when implied vol > 1.5× realised vol or earnings fall before expiry; delta from Moomoo Greeks when connected, else Black-Scholes; fills modelled at mid ± 25% of the bid/ask spread; budget 5% of equity per trade, max 2 open.
- **Learning after every trade:** each closed trade updates that strategy's record (shares/calls/puts/spreads per playbook). Losing strategies get half size or a 5-session pause, working ones +25% size, and the minimum relative volume rises if weak-volume trades keep losing. All bounded and logged.
- **Self-tuning:** each evening the bot replays ~55 sessions of 5-minute bars. It adopts a new parameter set only if it beats the current rules on held-out sessions, within fixed bounds. Risk steps up at most 25% at a time. The AI reviews the day, and its suggestions go through the same test.
- **Live data:** real-time candlesticks (lightweight-charts) with VWAP, and a quote stream (`/api/stream`).

Setup for Moomoo: install **moomoo OpenD**, log in, leave it on port 11111, then start FinVision. No trade password is needed for paper. See `.env.example` for the options.

## 🎯 FinVision game client

A dark tactical-ops front end built with React and three.js, served by `scanner/game_server.py` (FastAPI). It looks like a game, but every Classic tool is reachable from inside it.

| Screen | What it does |
| --- | --- |
| HQ | Market tape (S&P 500, Nasdaq 100, Russell 2000, Dow, VIX), ARIA's market brief, daily objectives, priority targets |
| Ops | Run the Swing, Intraday and Long-term scanners; results as tier cards or a sortable table |
| Intel | Full stock research: score radar, price chart, thesis, fundamentals, risk flags, SWOT, optional AI summary |
| Arena | You vs Claude's bot with paper money, live scoreboard against the S&P 500, plus 60-day walk-forward replays |
| Supply drop | Daily random pick from your latest ops, and your vault of collected tickers |
| Career | Rank, XP, streak and medals |
| Armory | Every Classic page (valuation lab, options, quant lab, confluence, predictive, earnings, news, portfolio…) embedded in the game |
| Loadout | Scan universe and liquidity filters |

**Tiers** label the 0-100 score: S (Legendary) 85+, A (Epic) 75-84, B (Rare) 65-74, C (Uncommon) 50-64, D (Common) below 50. Setups become roles (Breakout = Breacher, Momentum = Striker, Pullback = Sniper, Quality = Sentinel…). A tier is a score bucket, not a buy signal.

### Faster scans

- **Universe:** S&P 500 constituents (bundled snapshot, refreshed weekly) plus ~65 liquid ETFs. Malaysian stocks are excluded in US focus.
- **Bulk download:** daily prices for the whole universe come from a few batched `yf.download` calls instead of one request per stock.
- **Liquidity prescreen (Loadout):** min price (default $5), min 20-day average dollar volume (default $20M), optional min relative volume (e.g. 1.5× for stocks in play). Illiquid names are dropped before scoring.
- **Earnings lookups** only for the top 80 swing candidates (an upcoming report can only lower a score).
- **Day-long disk cache** for fundamentals and earnings dates in `scanner/data/cache`; Intel runs its network calls in parallel.

The built client is committed in `game-client/dist`, so you don't need Node. To change the client: `cd game-client && npm install && npm run dev` (proxies the API on :8600), then `npm run build`.

## Run locally (Windows PowerShell)

From the project directory:

```powershell
cd path\to\finvision

# Create an isolated Python environment (first time only)
py -m venv .venv

# Activate it
.\.venv\Scripts\Activate.ps1

# Install dependencies (first time only, or after dependencies change)
python -m pip install --upgrade pip
python -m pip install -r scanner\requirements.txt

# Start the dashboard
python -m streamlit run scanner\app.py
```

Streamlit will open the dashboard in your browser. If it does not, open the local URL shown in the terminal (normally <http://localhost:8501>).

To stop the server, return to the PowerShell window and press `Ctrl+C`.

### Later runs

Once dependencies are installed, only activate the environment and start Streamlit:

```powershell
cd path\to\finvision
.\.venv\Scripts\Activate.ps1
python -m streamlit run scanner\app.py
```

## macOS / Linux

```bash
cd /path/to/finvision
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r scanner/requirements.txt
python -m streamlit run scanner/app.py
```

## Using the dashboard

- Pages are grouped in the sidebar: **Start**, **Play**, **Scanners**, **Market** and **Tools**. Look up any stock from the search box under your level card.
- Each scanner's filters sit in a **🔍 Filter & sort results** panel on its own page.
- Light or dark follows your system setting, and the layout adapts to phone screens.
- Start on **Today**: index snapshot, top ideas across every scanner, setup mix, sector map, risk radar and an optional AI market brief.
- **Stock Analysis → Professional Research** shows score and data-confidence gauges, a factor radar, the 52-week range, and a price chart with support, resistance and the research entry zone, plus an optional AI summary.
- **Settings → Market Focus** picks **US only** (default), **Bursa Malaysia only** or **both**. It sets every scanner's default universe and hides the Malaysia tabs when US is selected.
- Use **Settings** to edit the watchlist; one ticker per line. Bursa Malaysia symbols use Yahoo's `.KL` suffix (for example, `1155.KL`).
- Default/blank scanner scopes cover the full locally available universe. Entering custom tickers or using a custom watchlist intentionally narrows that scope.
- In **Options → Opportunity Scanner**, select a candidate and click **Analyze**, or use the **Analyze** button in its research card, to route to the Single Stock Options Analyzer with the ticker prefilled.
- **Latest News** aggregates recent US/Malaysia business headlines and optional watchlist or custom-ticker news. It stores headline metadata and short feed summaries only, deduplicates syndicated stories, links to the original publisher, and preserves each refresh in the point-in-time registry.
- The **Today → Risk Radar** consolidates “Avoid for Now” warnings, daily risk changes, and safer same-sector comparisons from saved scanner results. It is a research caution tool, not a sell signal.
- Scans fetch tickers in parallel (8 at a time) and cache Yahoo responses for 2–60 minutes, so re-running a scan or switching tabs is near-instant. Each scan shows how many tickers succeeded and lists any that failed, with the reason.
- Results are saved locally under `scanner/data/outputs/` for later viewing, whichever folder you launch from. If you have older results in a top-level `data/` folder, move its contents into `scanner/data/`.

## 🎮 Game mode

FinVision tracks your progress like a game:

- **XP and levels** (Rookie → Legend) for scanning, researching, trading and checking in. Each action pays XP a limited number of times a day.
- **Daily streak 🔥** and **3 daily quests**, with bonus XP for finishing all three.
- **12 badges** on the **Achievements** page, such as Beat the Market, Beat Claude, Hot Hand and Unstoppable.
- **You vs Claude** in Paper Trading: trade $100,000 of fake money yourself and race Claude's bot and the S&P 500 on a live scoreboard.

Progress is saved in `scanner/data/player.json` and your account in `scanner/data/paper/you.json`.

## 🎮 Paper Trading (fake money)

A bot trades a $100,000 pretend account using the Swing scanner's signals. It buys high-scoring Breakout, Pullback, Trend Continuation and Momentum setups from market leaders (RS rank ≥ 50, RSI < 75, no earnings within 5 days, no HIGH Risk Radar flag). It risks 1% of equity per trade with a stop 2× ATR below entry, and exits on the stop, a 4× ATR target, a 2.5× ATR trailing stop, a falling score or after 20 days. Every setting is adjustable in the tab.

- **Replay (instant result):** re-scores 20–200 stocks day by day over the last 20–250 sessions and shows the equity curve against SPY, every trade, win rate, drawdown and profit factor. 80 stocks × 60 days takes about a minute.
- **Live account:** click **▶ Run today's step** after a Swing scan, or let `python scanner/daily_scan.py --paper` advance it every morning and include its P/L in the digest. Saved in `scanner/data/paper/account.json`.

## Accessing from your phone

Don't expose the app publicly without a password. Set `APP_PASSWORD` in `.env` first; the app then asks for it before showing anything.

| Option | Cost | Good | Watch out |
| --- | --- | --- | --- |
| **Tailscale** (recommended to start) | Free | Private network: only your devices can reach it, nothing is public. Install Tailscale on the laptop and phone, then open `http://<laptop-name>:8501`. | The laptop must be on and awake. |
| **Small VPS + Cloudflare Tunnel** | ~US$5/month | Always on, keeps the paper account and results, and cron runs the daily scan. Add Cloudflare Access for login. | You maintain the server. Yahoo sometimes rate-limits cloud IPs. |
| **Streamlit Community Cloud** | Free | Easiest deploy from GitHub. Put `.env` values in the app's Secrets. | Files reset on every restart (paper account, saved scans, alerts), there's no scheduler, and Yahoo often blocks its shared IPs. |

## AI summaries (optional)

Copy `.env.example` to `.env` in the project folder and set **one** key:

- `ANTHROPIC_API_KEY` (default model `claude-sonnet-5-5`), or
- `GEMINI_API_KEY` (default model `gemini-3.8-flash`).

Restart the app. **Stock Analysis** then shows a *Generate AI summary* button and **Today** an *AI market brief* button. The model only sees the numbers FinVision computed and is told not to give buy/sell instructions. Identical requests are cached for an hour.

## Alerts (optional)

Set any of these in `.env`, then use **Settings → Notifications → Send test message**:

| Channel | Variables |
| --- | --- |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (create a bot with @BotFather) |
| Discord | `DISCORD_WEBHOOK_URL` |
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` (Gmail: app password, `smtp.gmail.com`, 587) |

Price alerts you add in **Settings** are checked by the scheduled job below. Each one fires at most once per day.

## Scheduling the daily scan

`scanner/daily_scan.py` runs scans without the dashboard, saves results, checks price alerts and sends a digest to every configured channel. The digest lists the top ideas, stars new entries and flags earnings within 5 days.

```powershell
python scanner\daily_scan.py                          # swing scan + digest
python scanner\daily_scan.py --scanners swing,longterm --top 15
python scanner\daily_scan.py --alerts-only            # price alerts only (fast)
python scanner\daily_scan.py --no-send                # print instead of sending
python scanner\daily_scan.py --paper                  # also advance the paper-trading account
```

**Windows Task Scheduler** (run once in PowerShell from the project folder; times are Malaysia time):

```powershell
$py = "$PWD\.venv\Scripts\python.exe"
# Digest at 06:30 Tue-Sat, after each US close
schtasks /Create /TN "FinVision daily" /SC WEEKLY /D TUE,WED,THU,FRI,SAT /ST 06:30 /TR "`"$py`" `"$PWD\scanner\daily_scan.py`" --scanners swing,longterm --paper"
# Price alerts every 30 min, 21:30-05:00 MYT Mon-Fri (US hours: 22:30-05:00 Nov-Mar, 21:30-04:00 Mar-Nov)
schtasks /Create /TN "FinVision alerts" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 21:30 /RI 30 /DU 0007:30 /TR "`"$py`" `"$PWD\scanner\daily_scan.py`" --alerts-only"
```

**macOS / Linux (cron):** `30 6 * * 2-6 cd /path/to/finvision && .venv/bin/python scanner/daily_scan.py`

## Tuning

| Variable | Default | Effect |
| --- | --- | --- |
| `FINVISION_WORKERS` | 8 | Parallel Yahoo requests. Lower it to 3–4 if many tickers fail (rate limiting). |
| `FINVISION_CACHE_TTL` | per fetcher | Cache lifetime in seconds; `0` disables caching. |
| `FINVISION_MARKET` | Settings choice | `US`, `MY` or `ALL` for one run (useful for the scheduled job). |

### Scoring integrity

- Missing fundamentals remain neutral and reduce the displayed data-confidence/completeness level; they are never treated as zero debt, cheap valuation, or a passed health check.
- Market results use a two-pass process so final totals include measured sector strength. Negative unusual activity is still surfaced as an alert but receives reduced positive contribution.
- Options liquidity, bid-ask spread, event safety, and risk safety are independent dimensions. Absolute IV is labeled as an IV environment score, not IV Rank.
- Predictive and short-squeeze outputs are uncalibrated **setup-evidence indexes**, not probabilities or trade instructions.
- Today → Score Quality Diagnostics checks each saved scanner for weak dispersion, score saturation, missing scores, low resolution, and highly correlated components.
- Quant Lab rolling signal validation uses past-only indicator warm-up, non-overlapping same-stock positions, cost-adjusted unconditional baseline returns, minimum sample rules, and bootstrap confidence intervals. Its configurable execution model includes commission, bid-ask spread, slippage, square-root market impact, ADV capacity rejection, and short-borrow cost.
- Every validation run receives an experiment ID linked to immutable universe, price/volume input, and trade-log snapshots plus its assumptions and code fingerprint. Scanner and option-chain saves are also captured in the local point-in-time registry under `data/validation/`.
- A `CAPTURED_AS_OF` grade means FinVision can reproduce what it stored from that moment onward. Current Yahoo history is not licensed reconstructed point-in-time fundamentals, index membership, delisted securities, or option-chain history; institutional claims still require an appropriate vendor and independent review.
- Pair scanning evaluates the complete selected universe and labels statistically interesting divergences as research candidates rather than trade signals.
- ML training now uses the full selected universe, excludes bars without known forward outcomes, and evaluates on a forecast-horizon-purged chronological holdout. Its 0–100 output is an uncalibrated classifier score, not a probability.
- Regression checks run offline (Yahoo is mocked): `python -m unittest discover -s scanner/tests -v`.

## Troubleshooting

| Issue | What to do |
| --- | --- |
| `py` is not recognized | Install Python from [python.org](https://www.python.org/downloads/) and select **Add Python to PATH**, then open a new terminal. |
| PowerShell blocks activation | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then run the activation command again. This affects only the current terminal. |
| `ModuleNotFoundError` | Confirm `(.venv)` appears at the start of the prompt, then rerun `python -m pip install -r scanner\requirements.txt`. |
| Port 8501 is busy | Run `python -m streamlit run scanner\app.py --server.port 8502` and open the URL printed by Streamlit. |
| A scan returns incomplete data | Expand **Tickers without results** under the scan. Many errors at once usually means Yahoo rate limiting: retry later or set `FINVISION_WORKERS=4` in `.env`. |
| AI summary or alert not working | Check the keys in `.env`, restart the app, and use **Settings → Notifications → Send test message**; the error from the provider is shown. |

## Project layout

```text
.env.example          Template for AI keys and alert channels (copy to .env)
scanner/
  app.py              Streamlit entry point (page setup + tab list)
  daily_scan.py       Headless scan + alert digest for scheduling
  requirements.txt    Python dependencies
  watchlist.txt       Optional user watchlist (one ticker per line)
  ui/                 One module per dashboard tab, plus charts.py and ai_panel.py
  app/                Scanner, analysis, scoring, data and output modules
    shared/parallel.py  Parallel fetching, TTL cache, scan reports
    shared/notify.py    Telegram / Discord / email delivery
    shared/ai.py        Anthropic / Gemini summaries
    paper/              Paper-trading engine, live account and replay
  game_server.py      FinVision OPS API + static game client (port 8600)
game-client/          React + three.js game client (src/) and its build (dist/)
  tests/              Offline unit tests (no network needed)
  data/outputs/       Locally saved scan results (gitignored)
```
