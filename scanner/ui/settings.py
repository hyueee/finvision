"""FinVision UI — settings (split from app.py)."""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import os
import sys
from datetime import datetime
from app.shared.outputs import save_scanner_outputs, load_latest
from app.shared.universe import get_universe, get_universe_breakdown
from app.intraday.config import MODES as INTRADAY_MODES, DEFAULT_MODE as INTRADAY_DEFAULT, MODE_DESCRIPTIONS as INTRADAY_MODE_DESC
from app.intraday.outputs import save_outputs as save_intraday_outputs, load_latest as load_intraday_latest
from app.swing.config import MODES as SWING_MODES, DEFAULT_MODE as SWING_DEFAULT, MODE_DESCRIPTIONS as SWING_MODE_DESC
from app.swing.outputs import save_outputs as save_swing_outputs, load_latest as load_swing_latest
from app.longterm.config import MODES as LONGTERM_MODES, DEFAULT_MODE as LONGTERM_DEFAULT, MODE_DESCRIPTIONS as LONGTERM_MODE_DESC
from app.options.config import MODES as OPTIONS_MODES, DEFAULT_MODE as OPTIONS_DEFAULT
from app.options.outputs import save_outputs as save_options_outputs, load_latest as load_options_latest
from app.longterm.outputs import save_outputs as save_longterm_outputs, load_latest as load_longterm_latest
from ui.common import SCANNER_DIR, load_watchlist, save_watchlist


def _watchlist_settings_tab():
    st.header("⚙️ Settings & Complete Guide")
    st.caption("Configure your watchlist · understand every signal · learn how to use each scanner")

    # ── Market focus ──────────────────────────────────────────────────────────
    from app.shared.prefs import MARKETS, market_focus, save_prefs
    st.subheader("🌐 Market Focus")
    current = market_focus()
    labels = {"US": "🇺🇸 US only", "MY": "🇲🇾 Bursa Malaysia only", "ALL": "🌏 US + Malaysia"}
    choice = st.radio("Default universe and tabs", MARKETS, index=MARKETS.index(current),
                      format_func=labels.get, horizontal=True, key="pref_market_focus")
    if choice != current:
        save_prefs(market_focus=choice)
        st.success(f"Market focus set to {labels[choice]}. Reloading…")
        st.rerun()
    st.caption("Sets the default scan universe for every scanner and hides the Malaysia-only tabs when US is selected.")

    # ── Loadout: universe + liquidity prescreen ───────────────────────────────
    from app.shared.marketdata import filters, universe
    st.subheader("🎯 Scan universe & filters")
    f = filters()
    unis = ["sp500_etf", "sp500", "etf", "watchlist"]
    names = {u: f"{n} ({len(universe(u))})" for u, n in
             zip(unis, ["S&P 500 + ETFs", "S&P 500 only", "ETFs only", "My watchlist"])}
    with st.form("loadout"):
        u = st.radio("Universe", unis, index=unis.index(f["universe"]) if f["universe"] in unis else 0,
                     format_func=names.get, horizontal=True)
        c1, c2, c3 = st.columns(3)
        mp = c1.number_input("Min price ($)", 0.0, 1000.0, float(f["min_price"]), 1.0)
        dv = c2.number_input("Min avg daily $ volume ($M)", 0.0, 5000.0, float(f["min_dollar_vol_m"]), 5.0)
        rv = c3.number_input("Min relative volume (× 20-day avg, 0 = off)", 0.0, 10.0, float(f["min_rel_vol"]), 0.1)
        if st.form_submit_button("Save filters", type="primary"):
            from app.shared.prefs import save_prefs as _sp
            _sp(universe=u, min_price=mp, min_dollar_vol_m=dv, min_rel_vol=rv)
            st.success("Saved. The next scan uses these filters.")
    st.caption("Prices for the whole list download in one batch, then names failing the filters are skipped "
               "before scoring. $20M+ daily dollar volume keeps spreads tight; 1.5× relative volume finds "
               "stocks in play today (best for intraday).")

    # ── Watchlist Management ──────────────────────────────────────────────────
    st.subheader("📋 Your Watchlist")
    wl = load_watchlist()
    if wl:
        st.success(f"✅ Custom watchlist active — **{len(wl)} symbols**. All scanners will use this list instead of the default universe.")
    else:
        st.info("📡 No custom watchlist set. All scanners are automatically scanning their **built-in market universe** (hundreds of stocks). Add your own tickers below to focus only on stocks you care about.")

    from app.shared.universe import get_universe_breakdown
    id_bd = get_universe_breakdown("intraday")
    sw_bd = get_universe_breakdown("swing")
    lt_bd = get_universe_breakdown("longterm")
    from app.options_workstation.config import get_options_universe
    options_universe_count = len(get_options_universe())

    st.markdown("**Default universe size per scanner (when no custom watchlist is set):**")
    st.markdown(f"""
| Scanner | What it scans by default | US Stocks | MY (Bursa) | Total |
|---|---|---|---|---|
| ⚡ Intraday | Liquid large-caps + KLCI blue chips (active movers) | {id_bd['US']} | {id_bd['MY (Bursa)']} | **{id_bd['Total']}** |
| 📈 Swing | US growth + value names + liquid Malaysian stocks | {sw_bd['US']} | {sw_bd['MY (Bursa)']} | **{sw_bd['Total']}** |
| 💼 Long-Term | Full S&P 500 sectors + quality MY blue chips | {lt_bd['US']} | {lt_bd['MY (Bursa)']} | **{lt_bd['Total']}** |
| 🎯 Options | Full available US-listed universe; non-optionable/illiquid names are filtered out | {options_universe_count} | 0 | **{options_universe_count}** |
| 🔮 Predictive | Full built-in US universe by default; sector, curated, and custom scopes remain available | — | — | — |
    """)

    st.markdown("**Custom Watchlist** — override the defaults with your own list:")
    raw = st.text_area(
        "One ticker per line (US: AAPL, MY: 1155.KL). Leave empty to use market universe.",
        value="\n".join(wl),
        height=160,
        placeholder="AAPL\nMSFT\nNVDA\n1155.KL\n1023.KL",
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("💾 Save Watchlist", type="primary"):
            new_wl = [s.strip().upper() for s in raw.splitlines() if s.strip()]
            save_watchlist(new_wl)
            st.success(f"Saved {len(new_wl)} symbols." if new_wl else "Watchlist cleared — scanners will use market universe.")
    with c2:
        if st.button("🔄 Reload from File"):
            st.rerun()
    with c3:
        if st.button("🗑️ Clear Watchlist"):
            save_watchlist([])
            st.success("Cleared. Scanners will use market universe.")

    # ── Price Alerts ──────────────────────────────────────────────────────────
    st.divider()
    st.subheader("🔔 Price Alerts")
    st.caption("Set price levels to watch — flagged automatically on next scan run")

    alerts_file = os.path.join(SCANNER_DIR, "alerts.json")
    def _load_alerts():
        try:
            with open(alerts_file) as f: return json.load(f)
        except Exception: return {}
    def _save_alerts(a):
        with open(alerts_file, "w") as f: json.dump(a, f, indent=2)

    alerts = _load_alerts()

    al1, al2, al3, al4 = st.columns([2, 1, 1, 1])
    with al1: alert_sym   = st.text_input("Ticker", placeholder="AAPL", key="alert_sym")
    with al2: alert_price = st.number_input("Price ($)", min_value=0.0, step=0.5, key="alert_price")
    with al3: alert_cond  = st.selectbox("Condition", ["above", "below"], key="alert_cond")
    with al4:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("➕ Add Alert", key="add_alert"):
            if alert_sym.strip():
                alerts[alert_sym.strip().upper()] = {"price": alert_price, "condition": alert_cond}
                _save_alerts(alerts)
                st.success(f"Alert set: {alert_sym.upper()} {alert_cond} ${alert_price:.2f}")

    if alerts:
        st.markdown("**Active Alerts:**")
        to_remove = []
        for sym, cfg in alerts.items():
            col_s, col_c, col_r = st.columns([3, 4, 1])
            col_s.markdown(f"**{sym}**")
            col_c.markdown(f"Notify when price goes **{cfg['condition']}** ${cfg['price']:.2f}")
            if col_r.button("🗑️", key=f"del_alert_{sym}"):
                to_remove.append(sym)
        for sym in to_remove:
            del alerts[sym]
            _save_alerts(alerts)
            st.rerun()
    else:
        st.caption("No alerts set yet.")

    # ── Notifications ─────────────────────────────────────────────────────────
    st.divider()
    st.subheader("📣 Notifications")
    from app.shared.notify import configured_channels, notify
    from app.shared.price_alerts import check_price_alerts, format_fired
    channels = configured_channels()
    n1, n2, n3 = st.columns(3)
    for col, (name, label) in zip((n1, n2, n3), (("telegram", "Telegram"), ("discord", "Discord"), ("email", "Email"))):
        col.metric(label, "✅ configured" if channels[name] else "— not set")
    if not any(channels.values()):
        st.info("Add Telegram, Discord or SMTP details to a `.env` file in the project folder "
                "(copy `.env.example`), then restart the app. See README → Alerts.")
    b1, b2 = st.columns(2)
    if b1.button("📨 Send test message", key="notify_test", disabled=not any(channels.values())):
        results = notify("✅ FinVision test message — alerts are working.", subject="FinVision test")
        for ch, (ok, detail) in results.items():
            (st.success if ok else st.error)(f"{ch}: {detail}")
    if b2.button("🔔 Check price alerts now", key="alerts_check_now"):
        with st.spinner("Checking latest prices..."):
            fired = check_price_alerts()
        if fired:
            st.warning(format_fired(fired))
            if any(channels.values()):
                notify("Price alerts\n" + format_fired(fired), subject="FinVision price alert")
        else:
            st.success("No price alerts triggered.")
    st.caption("For automatic alerts, schedule `python scanner/daily_scan.py` (daily digest) or "
               "`python scanner/daily_scan.py --alerts-only` (every 30 min). See README → Scheduling.")

    # ── Watchlist Groups ──────────────────────────────────────────────────────
    st.divider()
    st.subheader("📂 Watchlist Groups")
    st.caption("Organize your watchlist into named groups using `# [Group Name]` headers")

    group_example = """# [Tech Longs]
AAPL
MSFT
NVDA

# [Earnings Watch]
META
GOOGL

# [MY Positions]
1155.KL
5347.KL"""

    st.markdown("**Group format example:**")
    st.code(group_example, language="text")
    st.caption("All scanners will use all groups combined. Group names are for your reference only.")

    st.divider()
    st.subheader("💾 Last Saved Scan Results")
    for scanner_type, load_fn in [
        ("⚡ Intraday", load_intraday_latest),
        ("📈 Swing", load_swing_latest),
        ("💼 Long-Term", load_longterm_latest),
        ("🎯 Options", load_options_latest),
    ]:
        try:
            df = load_fn()
            if df is not None and not df.empty:
                st.markdown(f"**{scanner_type}**: {len(df)} results from last scan")
            else:
                st.markdown(f"**{scanner_type}**: no saved results yet — run a scan first")
        except Exception:
            st.markdown(f"**{scanner_type}**: no saved results yet")

    st.divider()

    # ── COMPLETE GUIDE ────────────────────────────────────────────────────────
    st.header("📖 Complete Guide — FinVision in Plain English")
    st.caption("No finance background required. Read what interests you.")

    # ── WHAT IS THIS ───────────────────────────────────────────────────────
    with st.expander("🔍 What is FinVision and what does it do?", expanded=True):
        st.markdown("""
FinVision is a **personal stock and options research platform**. It automatically scans
the full universe available to each scanner, runs stocks through scoring models, and surfaces
the most interesting ones — so you spend your time studying the best candidates instead
of scrolling through hundreds of tickers manually.

**It does NOT buy or sell anything for you.** Everything here is read-only research.
**It does NOT predict the future.** All outputs are starting points for your own analysis.

---

### The tabs — what each one does

| Tab | What it's for | Best for | Time horizon |
|---|---|---|---|
| ⚡ **Intraday** | Today's price movers — 5-minute charts | Active day traders | Minutes to hours |
| 📈 **Swing** | Multi-day setups with RS rank, stage, chart patterns | Short-term traders | 2 days – 3 weeks |
| 💼 **Long-Term** | Business quality, ROIC, Piotroski health score | Value/growth investors | 6 months – 3 years |
| 🎯 **Options** | Options contract screening — IV, liquidity | Options traders | Depends on DTE |
| 🇺🇸 **US Scanner** | Full US market scan (568+ stocks) | All users | Any timeframe |
| 🇲🇾 **MY Scanner** | Full Bursa Malaysia scan | Malaysian investors | Any timeframe |
| 📊 **Market Pulse** | Breadth %, sector rotation, macro ETFs | All users | Daily context |
| 📅 **Earnings** | Upcoming earnings calendar + beat/miss history | All traders | Next 30 days |
| 📰 **Latest News** | Current US/Malaysia business and ticker headlines with original sources | All users | Intraday to weekly |
| 💼 **Portfolio** | Holdings analysis — sector exposure, correlation, beta | Investors | Current |
| 🔬 **Stock Analysis** | Deep-dive on one stock with AI coach | Learning & research | Any timeframe |
| 🔮 **Predictive** | 11 forward-looking signals, CAN SLIM / SEPA presets | All traders | 2-5 trading days |
| 🧮 **Quant Lab** | Factor ranking, rolling signal validation, pairs trading, ML classifier, Kelly, regime, PEAD, squeeze | Advanced traders | All timeframes |
| ⚙️ **Settings** | Watchlist, alerts, groups, complete guide | Everyone | — |

> **Data comes from Yahoo Finance (free, may be delayed up to 15 minutes).
> Always verify with your broker before acting on any result.**
        """)

    with st.expander("🛡️ Risk Radar — Avoid for Now, alerts, history, and safer peers"):
        st.markdown("""
### What it does
Risk Radar appears in the **Today** tab and combines caution evidence from the latest
Intraday, Swing, Long-Term, Options Workstation, and US/MY Market Scanner results.
It is designed to answer: **“Which stocks need extra caution before I spend more time on them?”**

**Avoid for Now is not a sell signal or permanent blacklist.** A warning can disappear
when a later scan shows that liquidity, fundamentals, trend, event risk, or the overall
score has improved.

### Evidence that can trigger a warning

| Evidence | Why it matters |
|---|---|
| Explicit `AVOID`, `VALUE_TRAP_RISK`, or high-risk classification | A scanner has already identified a defined failure condition |
| Very low total score or D/IGNORE grade | Too few positive factors currently align |
| Poor option-chain liquidity or wide bid-ask spreads | Entry and exit prices may be unreliable or expensive |
| Negative profit margin or free cash flow | The business is currently consuming value or cash |
| Excessive debt outside financial companies | Balance-sheet stress can amplify downside |
| Earnings within seven days | A near event can invalidate normal price and volatility assumptions |
| Bearish trend | Adds supporting risk evidence, but never triggers Avoid for Now by itself |

Multiple scanners flagging the same ticker slightly increases its Risk Radar score.
This rewards corroboration without treating repeated data as separate proof.

### Severity
- **High** — strong or explicit avoid evidence; investigate before any new position.
- **Elevated** — multiple meaningful cautions are present.
- **Watch** — early caution evidence; monitor rather than treat as a hard exclusion.

### Risk alerts and history
FinVision saves one Risk Radar snapshot per day under `data/outputs/risk_radar/history.csv`.
The Today tab highlights newly warned stocks and names whose heuristic Caution Index worsened materially
versus the most recent earlier snapshot. After at least two daily snapshots, a history chart
shows how the number of High, Elevated, and Watch warnings changes over time.

### Safer same-sector comparison
Select any flagged ticker to see higher-scoring, currently unflagged companies from the
same sector and saved scan data. These are **research alternatives**, not automatic buys;
            compare valuation, business quality, liquidity, and upcoming events before deciding.
        """)

    with st.expander("🧪 Point-in-time and cost-aware validation — what is now recorded?"):
        st.markdown("""
### The purpose
A historical result is useful only if FinVision can show **what data was known, which code ran,
what assumptions were used, and whether the apparent profit survives realistic trading costs**.

### What FinVision now stores

| Record | Why it matters |
|---|---|
| Immutable scanner and option-chain snapshots | Preserves exactly what the app saw at capture time |
| `as_of_utc` and `available_at_utc` | Prevents a test from loading information before it was available |
| Content SHA-256 | Detects any changed snapshot contents |
| Validation universe and exact Close/Volume inputs | Makes a rolling validation run reproducible |
| Code fingerprint and full configuration | Identifies the implementation and assumptions behind a result |
| Trade and rejected-fill logs | Makes each simulated decision auditable |
| Experiment ID | Links all of the above into one registered run |

The local registry is stored under `data/validation/`. Quant Lab shows its latest experiments
and snapshots beneath Rolling Signal Validation.

### Cost and fill model
The result shown as **Avg Return** is net of configurable commission, half-spread, slippage,
and market impact on both entry and exit. Impact increases with the square root of the order's
share of average daily dollar volume (ADV). An order above the selected ADV participation limit
is rejected and logged instead of receiving an unrealistic fill. Annual borrow cost is supported
for short-side simulations.

### Honest limitation
`CAPTURED_AS_OF` means FinVision preserves the dataset **from the moment this version captures it**.
Yahoo does not provide certified reconstructed historical fundamentals, past index constituents,
delisted-stock universes, or historical option chains here. Therefore this foundation improves
reproducibility and prevents future leakage, but it does not by itself make the research
institutionally validated. That later step requires licensed point-in-time data, independent
model validation, broker/exchange execution calibration, and monitored paper/live trading.
        """)

    # ── SIGNAL QUALITY ─────────────────────────────────────────────────────
    with st.expander("📰 Latest News — sources, filters, and safe use"):
        st.markdown("""
### What it does
The Latest News tab combines current **US and Malaysia business headlines** with optional
news for your watchlist or up to 40 custom tickers. You can search by topic, select a
freshness window, and filter the loaded results by publisher or ticker.

### Sources and storage

| Feature | Behaviour |
|---|---|
| Broad market coverage | Google News Business RSS for the selected region |
| Ticker coverage | Yahoo ticker news plus a Google News ticker RSS search |
| Deduplication | Repeated article IDs and normalized duplicate headlines are removed |
| Failure isolation | One unavailable source is reported without discarding other feeds |
| Local output | Latest result is saved to `data/outputs/news/latest_news.csv` |
| Audit history | Every non-empty refresh is stored as a `CAPTURED_AS_OF` immutable snapshot |

FinVision retains only feed-provided headline metadata and short summaries. Use **Open original
article** to read the publisher's version. It does not copy full articles.

### How to use it professionally
Do not treat a headline as a trading signal. Verify the original publication time, identify
whether the information came from the company, a regulator, or commentary, and check whether
price already reacted. Rumours, syndicated duplicates, sponsored content, and old stories
republished with a new headline all require extra caution. The tab deliberately avoids automatic
bullish/bearish scoring because headline-only sentiment is too context-sensitive.
        """)

    with st.expander("⭐ What do Signal Quality A / B / C / D mean?"):
        st.markdown("""
Every stock gets a **score from 0 to 100**. The letter is a shortcut for that score.

| Grade | Score | Plain meaning |
|---|---|---|
| **A** | 80–100 | Multiple signals aligned. Worth serious research. |
| **B** | 65–79 | Most signals positive. A solid candidate. |
| **C** | 50–64 | Mixed — something is interesting but not everything lines up. |
| **D** | 0–49 | Too many weak signals. Skip for now. |

Think of it like a restaurant hygiene grade. **A grade does NOT mean the stock will go up.**
It means the data picture looks relatively clean compared to others in the scan.

Importantly, the score is **sector-calibrated**. A bank scoring 11% ROE is judged
differently from a software company scoring 11% ROE — because 11% ROE is excellent
for a bank but mediocre for software. The system knows the difference.
        """)

    # ── INTRADAY ───────────────────────────────────────────────────────────
    with st.expander("⚡ Intraday Scanner — how it works"):
        st.markdown("""
### What it does
The intraday scanner looks at **today's price action** across US and Bursa Malaysia stocks.
It identifies which stocks are making meaningful moves right now — gaps, volume spikes,
VWAP reclaims, and momentum breaks.

> ⚠️ **Important:** Yahoo Finance 5-minute data has a 15–20 minute delay and
> inconsistent volume accuracy. Use this tab for directional research,
> not live trading execution.

---

### The 8 setup types it finds

| Setup | What it means |
|---|---|
| **Opening Momentum** | Strong gap at open with early volume surge |
| **Gap and Go** | Gapping up with a catalyst — continuation expected |
| **Intraday Breakout** | Breaking above the intraday high or pre-market range with volume |
| **VWAP Reclaim** | Dipped below VWAP, now reclaiming it — potential long area |
| **Pullback Buy** | Healthy pullback to EMA9/EMA20 within an intraday uptrend |
| **Unusual Volume** | Relative volume spike — watch for direction |
| **Gap Fade Watch** | Gapping into resistance — potential short/fade candidate |
| **Event Driven** | Earnings or news today — elevated volatility expected |

---

### Key indicators explained

**Gap %** — How much the stock opened above or below yesterday's close.
A positive gap means the stock opened higher than it closed yesterday.
A large gap with volume often signals strong intent from buyers or sellers.

**Session return %** — The move from today's first intraday open to the latest
available 5-minute price. It is separate from Gap %, so the opening gap is not counted twice.

**Relative Volume (RV)** — Today's volume compared to the average.
RV of 2.0 means twice the normal number of shares are trading today.
High RV = more people are paying attention. Low RV = quiet, inconclusive.

**VWAP** — The average price of every trade today, weighted by how many shares.
Think of it as the "fair price" for the day.
Stocks above VWAP tend to attract more buyers. Below VWAP = sellers in control.

**RSI** — A momentum gauge from 0 to 100.
Above 70 = stock has moved a lot recently and may be stretched.
Below 30 = stock has dropped a lot and may bounce.
Around 50 = neutral.

---

### Scan modes
- **Balanced** — all setup types equally considered
- **Scalp** — ultra-short moves, tight signals, high relative volume priority
- **Momentum** — strong trend + high volume priority
- **Breakout** — intraday highs and gap continuation focus
        """)

    # ── SWING ──────────────────────────────────────────────────────────────
    with st.expander("📈 Swing Scanner — how it works"):
        st.markdown("""
### What it does
The swing scanner looks at **daily charts** across US and Bursa Malaysia stocks
to find setups for moves lasting 2 days to 3 weeks.
It combines trend analysis with volume confirmation and entry timing.

---

### The 6 setup types it finds

| Setup | What it means |
|---|---|
| **Breakout** | Price breaking above a multi-day high with volume — showing new strength |
| **Pullback** | Strong stock dipping to a moving average — potential better entry point |
| **Trend Continuation** | Already trending stock showing signs it will keep going |
| **Momentum** | Strongest recent performers with elevated volume |
| **Reversal Watch** | Stock that has been weak but is starting to stabilise |
| **Event Driven** | Earnings within 14 days — volatility expansion window |

---

### How the scoring works (6 dimensions)

**Trend score** — Is the stock above its 20-, 50-, and 200-day moving averages?
The golden cross (50-day above 200-day) is a strong positive signal.
A stock below all its moving averages scores very low here.

**Momentum score** — How strong is the recent price move?
20-day return, 60-day return, and RSI position all contribute.
A stock that has already run hard scores lower — less room left.

**Volume score** — Is trading activity above average?
A price move on 2× normal volume is more convincing than on 0.8× volume.

**Structure score** — How close is the stock to a clean entry area?
Near a 20-day high in a breakout mode = high score.
Pulling back to EMA21 in pullback mode = high score.

**Risk/Reward score** — Is the ATR (average daily move) manageable?
Stocks with enormous daily swings score lower. Breakout mode rewards nearby upside
room; pullback/reversal modes reward proximity to support and the 20-day low.

**Event score** — Is there an upcoming earnings announcement?
8–21 days before earnings = slight positive (catalyst window).
3 days or fewer before earnings = penalty (gap risk is too high).

---

### Scan modes
- **Balanced** — neutral mix of all six dimensions
- **Trend-follow** — heavier weight on trend and momentum
- **Pullback** — favours stocks pulling back to key support levels
- **Breakout** — prioritises stocks near their multi-day highs with volume
- **Reversal** — looks for oversold stocks stabilising near lows
        """)

    # ── LONG-TERM ──────────────────────────────────────────────────────────
    with st.expander("💼 Long-Term Scanner — how it works"):
        st.markdown("""
### What it does
The long-term scanner ignores daily price moves entirely and focuses on the
**underlying business quality** — is this a good company at a reasonable price?

It scans US and Bursa Malaysia stocks across all sectors and classifies each into
an investment bucket based on fundamentals.

---

### Investment buckets

| Bucket | What it means |
|---|---|
| **Value** | Trading cheap relative to earnings or assets |
| **Quality** | High profitability, strong returns, durable business model |
| **GARP** | Growth at a Reasonable Price — growing fast but not overpriced |
| **Dividend Income** | Meaningful yield with sustainable payout |
| **Compounder** | Quality + growth + reasonable valuation — built to compound over years |
| **Turnaround Watch** | Weak now but showing early signs of recovery |
| **Overvalued Caution** | Price appears high relative to fundamentals |

---

### Key numbers explained

**P/E Ratio (Price to Earnings)**
How much you pay for every $1 the company earns per year.
P/E of 15 = you pay $15 for each $1 of profit. Lower = cheaper, but context matters.
*Important: a software company at P/E 40 may be fair value; a bank at P/E 40 is expensive.*

**ROE (Return on Equity)**
How well the company uses shareholders' money to generate profit.
ROE of 20% = for every $100 invested, the company earns $20.
*Context matters: a bank at 12% ROE is excellent; a tech company at 12% is mediocre.*

**Free Cash Flow (FCF)**
The real cash the business generates after paying all its bills.
Earnings can be massaged with accounting. FCF is much harder to fake.
Positive, growing FCF = the business is genuinely healthy.

**Gross Margin**
What percentage of sales revenue remains after the direct cost of making the product.
Software gross margin is typically 70–80%. Retailers may be 20–30%.
*The right number depends entirely on the industry.*

**Debt/Equity (D/E)**
How much the company has borrowed compared to what shareholders own.
*Banks structurally carry very high D/E — this is normal and not a warning sign.
Utilities also carry more debt than average. The scanner accounts for this.*

---

### Why "what's good" depends on the sector

The scanner uses **sector-specific thresholds** rather than one universal standard:

| Metric | SaaS/Software | Bank | Utility | REIT |
|---|---|---|---|---|
| ROE "good" | 25%+ | 10%+ | 8%+ | 8%+ |
| Revenue growth "good" | 18%+ | 6%+ | 3%+ | 4%+ |
| Main valuation metric | P/E or P/S | **P/B** | P/E | Dividend yield |
| High D/E treated as... | Warning | Normal | Normal | Normal |

A bank with ROE 11% and D/E 800% is a healthy bank.
A software company with the same numbers is weak. The scanner knows the difference.

---

### Scan modes
- **Balanced** — equal weight across quality, growth, valuation, balance sheet
- **Value** — extra weight on valuation and balance sheet
- **Quality** — extra weight on ROE, margins, FCF
- **Growth** — extra weight on revenue and earnings growth
- **Dividend** — extra weight on yield and payout sustainability
        """)

    # ── OPTIONS ────────────────────────────────────────────────────────────
    with st.expander("🎯 Options Scanner — how it works"):
        st.markdown("""
### What it does
The Options Opportunity Scanner starts with the **full available US-listed universe**.
It checks which symbols actually have usable option chains, filters for liquid and
tradeable contracts, and scores each candidate based on risk/reward. Symbols without
options or with insufficient liquidity remain excluded from the qualified results.

Every qualified candidate can be selected above the results table or opened from its
research card. The **Analyze** button routes directly to the Single Stock Options Analyzer
and pre-fills the selected stock symbol for a deeper review.

> ⚠️ **Data notice:** Open interest and volume data reflects the **previous session's close**.
> Always verify contract liquidity with your broker in real time before trading.

---

### Options basics (if you're new)

**What is an option?**
Instead of buying a stock, you buy the *right* to buy or sell it at a fixed price
before a fixed date. You pay a small fee (the premium) for this right.

**Call option** — the right to BUY at the strike price.
Profit if the stock goes UP above the strike.

**Put option** — the right to SELL at the strike price.
Profit if the stock goes DOWN below the strike.

---

### Key terms

| Term | Plain English |
|---|---|
| **Strike** | The fixed price in the contract |
| **Expiry / DTE** | When the contract expires. DTE = days left. |
| **Premium** | What you pay upfront to hold the option |
| **IV (Implied Volatility)** | How expensive the option is — based on expected future movement |
| **Bid / Ask Spread %** | Gap between buy and sell price. Smaller = more liquid |
| **Moneyness %** | How far strike is from current stock price. 0% = at-the-money |

---

### The two scanner buckets

**HIGH_IV_SELL** — Options are expensive right now (IV > 50%).
Strategies like selling credit spreads or covered calls tend to work well here.
You collect premium upfront and profit if the stock stays in a range.

**LOW_IV_BUY** — Options are cheap right now (IV < 25%).
Buying calls or puts is more affordable. You pay less for the right to profit
from a directional move.

---

### How the score is calculated

| Factor | Weight | What it rewards |
|---|---|---|
| Stock liquidity | 15% | Liquid underlying stock and adequate market size |
| Option liquidity | 30% | Contract volume and open interest only |
| Spread quality | 20% | Tight bid-ask spread — scored separately, not double-counted |
| IV environment | 10% | Absolute IV usability; this is **not** IV Rank or IV Percentile |
| Trend | 15% | Clear bullish, bearish, or range context without extension |
| Event safety | 5% | More distance from a near-term earnings gap |
| Risk safety | 5% | Independent beta and extreme-IV caution |

---

### Scan modes
- **Seller mode** — ranks HIGH_IV_SELL contracts first
- **Buyer mode** — ranks LOW_IV_BUY contracts first
- **Balanced** — neutral ranking by total score

### Full-universe behavior
- Default scanner runs use every symbol in that scanner's available universe; they no longer silently stop at the first 40, 50, or 100 names.
- Blank ticker fields in PEAD, Short Squeeze, Magic Formula, Graham Number, and Dividend Quality scans also use their full applicable US universe.
- A custom ticker list or custom watchlist is an intentional focused scan and therefore remains supported.
- Full-universe scans take longer and can encounter Yahoo Finance rate limits. Saved results and caches allow later review.
        """)

    # ── US / MY MARKET SCANNER ─────────────────────────────────────────────
    with st.expander("🇺🇸🇲🇾 US Scanner & MY Scanner — how they work"):
        st.markdown("""
### What they do
These two scanners run a **full market scan** — not just a watchlist —
across the entire US stock market or all of Bursa Malaysia.
They rank every stock, detect sector trends, and surface the most interesting names.

The two scanners are **completely independent**. Scanning one does not affect the other.

---

### Why two separate tabs?
Yahoo Finance fetches are slow. Scanning 200+ tickers takes 5–15 minutes.
By splitting US and MY into separate tabs, you can:
- Run only the market you care about
- See results faster
- Keep MY results visible while you re-run the US scan

---

### Scoring dimensions

The eight positive dimensions sum to 100%; the separate 10% risk term is a downside penalty.

| Dimension | Weight | What it measures |
|---|---|---|
| Quality | 20% | ROE, profit margin, free cash flow |
| Valuation | 20% | P/E, P/B, P/S, PEG — sector-calibrated |
| Growth | 15% | Revenue + earnings growth — lower bar for stable sectors |
| Trend | 15% | Price vs SMA50/200, RSI, 20-day return |
| Momentum | 10% | Short-term price strength, volume ratio, proximity to high |
| Dividend | 5% | Yield and payout sustainability |
| Sector Strength | 10% | How the whole sector is performing |
| Unusual Activity | 5% | Volume spikes and large moves; bearish moves get reduced positive credit |
| Risk (penalty) | 10% | Independent subtraction for overvaluation, overbought RSI, weak FCF |

---

### 8 alert categories

| Alert | What it means |
|---|---|
| **QUALITY_COMPOUNDER_WATCH** | High overall score — strong across most dimensions |
| **QUALITY_PULLBACK** | Quality stock that has pulled back to a better study area |
| **BREAKOUT_WATCH** | Moving above a recent range on elevated volume |
| **MOMENTUM_WATCH** | Strong recent price performance continuing |
| **VALUE_WATCH** | Looks cheap relative to quality fundamentals |
| **DIVIDEND_QUALITY_WATCH** | Meaningful yield with sustainable payout |
| **UNUSUAL_ACTIVITY** | Volume spike or large gap — something is happening |
| **VALUE_TRAP_RISK** | Looks cheap, but has fundamental problems — be careful |
| **CAUTION_ALERT** | Low score across multiple dimensions |

---

### Sector rotation
After the scan, the system groups stocks by sector and ranks which sectors are
strongest right now. A "LEADING" sector means most stocks in it are above their
50-day average and showing positive recent returns.
The scanner then performs a second scoring pass so the actual sector score—not a
neutral placeholder—is included in every final total.

---

### Data limitations for MY (Bursa) stocks
- Sector and industry data from Yahoo Finance is often incomplete for Malaysian stocks
- The scanner fills in missing sector information from a curated internal map
- Some Bursa stocks have limited coverage — treat MY alerts as lower-confidence than US
        """)

    # ── STOCK ANALYSIS ─────────────────────────────────────────────────────
    with st.expander("🔬 Stock Analysis — Learning Coach vs Professional Research"):
        st.markdown("""
### What it does
This tab lets you analyse **one stock at a time** in depth.
It has two modes — choose based on your experience level.

---

### 🎓 Learning Coach mode

**Who it's for:** Beginners, students, anyone building their first investing knowledge.

**What it does:**
For every section (business overview, price trend, financials, valuation),
the Coach explains:
1. **The raw data** — the actual numbers
2. **What it means** — in plain English with analogies
3. **Why it matters** — why investors care about this metric
4. **Coaching questions** — things to think about before going further

**Example — Profit Margin:**
> *"For every $100 this company earns in sales, it keeps $18 as profit.
> That means costs like salaries, rent, and materials take up $82.
> A company that keeps more profit usually has a stronger business model."*

**It never says "buy" or "sell."** It helps you ask better questions.

---

### 📑 Professional Research mode

**Who it's for:** Experienced investors who want a full structured write-up.

**What it does:**
Generates a sell-side style equity research note covering:

| Section | What's in it |
|---|---|
| Executive Summary | One-page overview of the investment case |
| Business Overview | What the company does and how it earns |
| Price & Trend | Technical analysis with indicators |
| Financial Review | Revenue, margins, growth, cash flow |
| Balance Sheet | Debt, liquidity, financial strength |
| Valuation | P/E, PEG, P/B, analyst targets |
| Peer Comparison | How it stacks up against competitors |
| SEC Filings | Links to latest 10-K, 10-Q, 8-K (US stocks only) |
| SWOT | Strengths, Weaknesses, Opportunities, Threats |
| Scenarios | Bull / Base / Bear case analysis |
| Conclusion | Research rating and recommended next action |

**Exports:** Markdown report, plain text, CSV snapshot — all saved locally.

---

### Research modes (Professional only)
- **Balanced** — equal weight across all dimensions
- **Value** — extra emphasis on cheap valuation and balance sheet
- **Quality** — extra emphasis on profitability and business resilience
- **Growth** — extra emphasis on revenue growth and scalability
- **Research** — most narrative-heavy, balanced explanation focus
        """)

    # ── PREDICTIVE SCANNER GUIDE ───────────────────────────────────────────
    with st.expander("🔮 Predictive Scanner — how it works"):
        st.markdown("""
### What it does
The Predictive Scanner looks for stocks that show early technical setup evidence.
It checks 11 indicators and gives each stock a **Setup Evidence Index** from 0–100.
Correlated signals are grouped and capped so they are not repeatedly counted.

It focuses on the **next 2–5 trading days** — not months, not years.

---

### The 6 Setup Types (what they mean)

| Setup | Plain English | What to do |
|---|---|---|
| 🚀 **Breaking Out** | Price just burst above resistance with high volume — buyers in control | Research whether volume holds into the close. |
| 🎯 **Pre-Breakout** | Price coiling in a tight range, momentum building — spring about to release | Wait for actual break with volume before entering. |
| 📈 **Momentum** | Moving averages aligned bullish, stock leading market | Enter on 1-2 day pullback to EMA9. |
| 🔄 **Bounce Setup** | Oversold and showing signs of recovery | Wait for next green candle above support to confirm. |
| 🤫 **Accumulation** | Smart money buying quietly while price is flat | Wait for breakout trigger. Don't rush. |
| 👁️ **Watchlist** | Not enough signals yet | Check back next day. |

---

### The 11 Signals (and what they actually mean)

**Technical indicators check specific mathematical conditions in the price and volume data.
Each one is worth different points. The total determines the score.**

1. **EMA Cross (20 pts)** — The 9-day moving average crossed above the 21-day average within the last 3 days. This is the earliest sign that short-term buyers are stronger than medium-term sellers.

2. **MACD Cross (15 pts)** — The MACD momentum line crossed above its signal line. Think of it like a car going from decelerating to accelerating — buying force is building.

3. **Volume Surge (15 pts)** — Today's volume is 2× or more the 20-day average, AND the price is near its recent high. Large buyers stepping in at resistance with conviction.

4. **BB Squeeze Breakout (12 pts)** — The Bollinger Bands (price range) were very narrow (stock coiling), and are now expanding upward. Compressed energy releasing.

5. **ADX DI Cross (10 pts)** — The buyers line (+DI) crossed above the sellers line (-DI) while the trend is meaningful (ADX > 20). Power balance shifting to buyers.

6. **RS Leader (10 pts)** — The stock gained 3%+ more than the S&P 500 (SPY) over the past 20 days. Leaders tend to keep leading.

7. **OBV Accumulation (10 pts)** — The On-Balance Volume (cumulative buy/sell volume) is rising while the price is flat. Quiet institutional buying.

8. **RSI Recovery (8 pts)** — RSI was below 35 (oversold) within the past week and is now recovering above it. Selling exhaustion turning to buying.

9. **Support Bounce (8 pts)** — Price touched the 20-day or 50-day moving average and bounced at least 0.5%. Key support level is being defended by buyers.

10. **Stoch Cross Up (5 pts)** — The Stochastic oscillator crossed upward from the oversold zone. Another oversold recovery signal, less powerful than RSI.

11. **BB Squeeze Setup (3 pts)** — Bands are still tight but haven't broken yet. A coiling spring — big move coming, direction not yet confirmed.

---

### How to use the Scan Scope selector

| Scope | Tickers | Time | Best for |
|---|---|---|---|
| Curated | 30 stocks | ~15 seconds | Quick daily check on most-watched names |
| By Sector | 20–65 per sector | ~1-2 minutes | Focused sector rotation analysis |
| Full US Market | ~570 stocks | ~20-30 minutes | Weekend deep scan — full S&P 500 + growth names |
| Custom | Your list | Varies | Your personal watchlist |

---

### Trade setup numbers

The stop loss and targets are calculated using **ATR (Average True Range)** — the average daily price movement.

- **Stop loss** = 1.5× ATR below your entry. Gives the stock room to breathe without cutting you on normal noise.
- **Target 1R** = 1.5× ATR above entry. Same distance above as the stop is below = 1:1 risk/reward.
- **Target 2R** = 3× ATR above entry = 2:1 risk/reward. This is the minimum recommended for swing trades.

> **Position sizing:** On a $10,000 account risking 1% per trade ($100), buy as many shares as you can while keeping your stop loss loss ≤ $100. The table shows this automatically.
        """)

    # ── STEP BY STEP GUIDE ─────────────────────────────────────────────────
    with st.expander("🚀 Step-by-step: How to use FinVision as a daily workflow"):
        st.markdown("""
### Suggested daily workflow (30 minutes or less)

---

#### Morning (before market open) — 10 minutes
**Goal:** Know what to watch before the day starts.

1. Open **🔮 Predictive** tab → Run a **Curated scan** (15 seconds)
2. Look for **Breaking Out** or **Pre-Breakout** setups with score above 50
3. Note the stop loss and target levels for your top 3 candidates
4. Cross-check: is the SPY 20-day return positive? (shown in benchmarks). If negative, be more selective.

---

#### Midweek (2-3x per week) — 15 minutes
**Goal:** Find swing setups for the next 3-10 days.

1. Open **📈 Swing** tab → Run in **Balanced** mode (or Breakout mode if market is trending)
2. Filter results to **Signal Quality A or B** only
3. Pick top 5 candidates, expand their setup cards to read thesis and trade note
4. Check if any have earnings in the next 7 days (Event Panel tab) — avoid those

---

#### Weekend (Sunday) — 20 minutes
**Goal:** Prepare for the week. Find the best stocks across the whole market.

1. Open **🔮 Predictive** tab → Run **Full US Market** scan
2. Look at which **sector** produces the most setups. This tells you where the market's momentum is.
3. Open **🇺🇸 US Scanner** → Run it for a full picture of quality + value names
4. Open **💼 Long-Term** tab → Run it once a month (or after earnings season) to update your investable universe

---

#### When you find an interesting stock — 5 minutes
**Goal:** Validate before committing money.

1. Go to **🔬 Stock Analysis** tab → Enter the ticker
2. If you're still learning: choose **Learning Coach** mode and read the explanations
3. If experienced: choose **Professional Research** mode for the full report
4. Check: is there an earnings date coming up within 14 days? If yes, wait or reduce size.
5. Set your stop loss (from the Predictive or Swing scanner) BEFORE entering the trade

---

### Common mistakes to avoid

❌ **Don't chase a score of 30 because there's nothing better** — 30 means weak signals. Wait for 50+.

❌ **Don't ignore the earnings date** — The biggest source of gap losses in swing trading is being long a stock that misses earnings. Check the Event Panel.

❌ **Don't skip the stop loss** — Every trade in this scanner comes with a pre-calculated stop. Use it.

❌ **Don't treat Signal A as a guaranteed winner** — A grade means the technical picture is clean. It doesn't mean the stock will go up.

❌ **Don't scan MY (Bursa) stocks expecting the same data quality as US** — Yahoo Finance coverage of Malaysian stocks is thinner. Treat MY signals as lower confidence.

✅ **Do use multiple scanners together** — A stock appearing in both the Predictive Scanner (short-term) and the Swing Scanner (medium-term) with a high score in both is much stronger than one that only appears in one.

✅ **Do look at the market context first** — If SPY is down 7% in 20 days, fewer long setups will work. Adjust your expectations.
        """)

    # ── SECTOR-AWARE SCORING ───────────────────────────────────────────────
    with st.expander("🏦 Why does the same score mean different things for different sectors?"):
        st.markdown("""
This is one of the most important concepts in the system.

**The problem with one-size-fits-all scoring:**
If you use the same thresholds for every company, you get absurd results:
- A bank with 11% ROE scores "mediocre" — but 11% ROE is actually excellent for a bank
- A utility growing at 4% per year scores "low growth" — but 4% is great for a regulated utility
- A REIT with 90% payout ratio gets flagged as "dangerous" — but REITs are legally required to pay out 90%+

**The fix: sector-specific thresholds**

The system uses 14 different scoring profiles, one for each sector type.
Here are the key differences:

| What changes | Why it changes |
|---|---|
| ROE threshold | Banks target 10–14% ROE; software companies target 25%+ |
| Revenue growth threshold | Utilities at 3% are healthy; SaaS at 3% is struggling |
| PE reference point | Software P/E 40 is fair; bank P/E 40 is expensive |
| Primary valuation metric | Banks use Price/Book; SaaS uses Price/Sales |
| D/E scoring | Banks/REITs skip D/E entirely — their leverage is structural |
| Dividend expectations | Utilities, REITs, Telecom: dividends are expected and rewarded more |
| Growth weight | Utilities weight growth at 40% of normal — slow growth is fine |
| Stability bonus | Utilities +10pts, REITs +8pts, Telecom +5pts — for reliability |
| Payout ratio | REITs: 95% payout is fine (they must by law). Others: 75% max |

**Result:** A utility scoring 60 is genuinely a better utility than one scoring 40.
A bank scoring 60 is genuinely a better bank than one scoring 40.
Comparing a bank's score to a software company's score is less meaningful.
        """)

    # ── SCORING EXPLAINED ──────────────────────────────────────────────────
    with st.expander("🧮 How are the scores calculated? (detailed)"):
        st.markdown("""
### Intraday Scanner — 6 dimensions

| Dimension | What it measures | Example |
|---|---|---|
| Momentum | Gap %, session return, RSI | Gap and open-to-latest move are measured separately |
| Volume | Relative volume vs 20-day average | 2.5× normal volume → high score |
| Structure | Position vs VWAP, intraday high | Stock near day high above VWAP → high |
| Trend | Above SMA20 and SMA50? | Both green → higher score |
| Execution | How close to an ideal entry area? | Near EMA9 support → high |
| Event | Days to next earnings | 5 days away → penalty |

---

### Swing Scanner — 6 dimensions

| Dimension | What it measures |
|---|---|
| Trend | Above SMA20, SMA50, SMA200? Golden cross? |
| Momentum | 20-day and 60-day returns, RSI |
| Volume | Volume ratio vs 20-day average |
| Structure | Distance from 20-day high, position vs SMA |
| Risk/Reward | ATR vs price, distance from 20-day low |
| Event | Days to earnings (8–21 days = positive; <3 days = penalty) |

---

### Long-Term Scanner — 6 dimensions

| Dimension | What it measures |
|---|---|
| Valuation | P/E, forward P/E, P/B, P/S, PEG, EV/EBITDA — sector-calibrated |
| Quality | ROE, operating margin, profit margin — sector-calibrated |
| Growth | Revenue growth and earnings growth only |
| Balance Sheet | D/E, current ratio, net cash position, FCF |
| Shareholder Return | Dividend yield and payout sustainability |
| Event | Earnings proximity |

---

### Options Scanner — 7 independent factors

| Factor | Weight |
|---|---|
| Stock liquidity | 15% |
| Option liquidity (volume + OI) | 30% |
| Bid-ask spread | 20% |
| Absolute IV environment | 10% |
| Trend context | 15% |
| Event safety | 5% |
| Risk safety | 5% |

---

### Market Scanner (US / MY) — 9 dimensions

| Dimension | Weight | Notes |
|---|---|---|
| Quality | 20% | Sector-calibrated ROE and margin thresholds |
| Valuation | 20% | Sector-calibrated PE, P/B, P/S |
| Growth | 15% | Adjusted by sector growth weight multiplier |
| Trend | 15% | Universal — chart is chart |
| Momentum | 10% | Short-term price and volume strength |
| Dividend | 5% | More credit for sectors where dividends are expected |
| Sector Strength | 10% | How the whole sector is doing |
| Unusual Activity | 5% | Volume spikes and large moves; downside activity is not rewarded equally |
| Risk | 10% | Subtracted from total — penalises stretched valuation, overbought RSI |

Scores with incomplete core data are pulled toward 50 and display a completeness/confidence label.
Missing fundamentals are neutral—not zero, cheap, safe, or a passed health check.

The **Today → Score Quality Diagnostics** panel audits saved results for missing scores,
weak dispersion, saturation near 0/100, low score resolution, and component correlations ≥ 0.85.
These are structural checks; historical usefulness must be assessed separately in Quant Lab.
        """)

    # ── GLOSSARY ───────────────────────────────────────────────────────────
    with st.expander("📚 Complete Glossary — every term explained"):
        st.markdown("""
**Price & Chart terms**

| Term | Plain English |
|---|---|
| **Ticker / Symbol** | Short code for a stock (AAPL = Apple, 1155.KL = Maybank) |
| **Bullish** | Expecting the price to go up |
| **Bearish** | Expecting the price to go down |
| **Breakout** | Price moving above a key resistance level — a sign of strength |
| **Pullback** | A temporary dip within an uptrend — can be a good entry area |
| **Volume** | How many shares traded. High volume = more conviction behind the move |
| **Relative Volume** | Today's volume vs the 20-day average. 2× = twice as busy as usual |
| **Gap** | When a stock opens significantly higher or lower than yesterday's close |
| **VWAP** | Volume Weighted Average Price — today's "fair value" line |
| **SMA / EMA** | Moving averages — smoothed price trend lines over N days |
| **Golden Cross** | 50-day SMA crosses above 200-day SMA — bullish long-term signal |
| **RSI** | Relative Strength Index — momentum gauge 0–100 |
| **ATR** | Average True Range — typical daily price movement size |
| **Support** | A price level where buyers tend to step in — acts like a floor |
| **Resistance** | A price level where sellers tend to appear — acts like a ceiling |

---

**Fundamental terms**

| Term | Plain English |
|---|---|
| **P/E** | Price divided by earnings — how expensive the stock is vs its profit |
| **Forward P/E** | P/E using next year's estimated earnings |
| **PEG** | P/E adjusted for growth rate. Under 1 = potentially good value |
| **P/B** | Price divided by book value. Most useful for banks |
| **P/S** | Price divided by revenue. Most useful for unprofitable growth companies |
| **EV/EBITDA** | Enterprise value vs operating earnings — useful for comparing leveraged companies |
| **ROE** | Return on Equity — how efficiently the company earns with shareholders' money |
| **ROA** | Return on Assets — similar to ROE but includes debt |
| **Gross Margin** | % of revenue remaining after direct production costs |
| **Operating Margin** | % of revenue after production AND operating costs |
| **Profit Margin** | % of revenue remaining as net profit |
| **FCF** | Free Cash Flow — real cash left after running the business |
| **D/E** | Debt-to-Equity — leverage ratio. High D/E = more borrowed money |
| **Current Ratio** | Short-term assets vs short-term liabilities. Above 1 = can pay near-term bills |
| **Dividend Yield** | Annual dividend as % of share price |
| **Payout Ratio** | % of earnings paid out as dividends |
| **EPS** | Earnings Per Share — profit divided by number of shares |

---

**Options terms**

| Term | Plain English |
|---|---|
| **Call** | Right to BUY at a fixed price — profits when stock rises |
| **Put** | Right to SELL at a fixed price — profits when stock falls |
| **Strike** | The fixed buy/sell price in the contract |
| **Expiry / DTE** | When the contract ends. DTE = Days To Expiration |
| **Premium** | The price you pay to buy an option |
| **IV** | Implied Volatility — how expensive options are based on expected movement |
| **IV Crush** | IV collapses after earnings — option buyers beware |
| **OI** | Open Interest — total outstanding contracts. Higher = more liquid |
| **Moneyness** | How far the strike is from the current stock price |
| **Spread %** | Gap between bid and ask as %. Smaller = tighter, better to trade |

---

**Research terms**

| Term | Plain English |
|---|---|
| **Setup** | A combination of signals that historically precedes a price move |
| **Signal Regime** | What type of market condition the scanner detected |
| **Thesis** | The reasoning behind why a stock looks interesting |
| **SWOT** | Strengths / Weaknesses / Opportunities / Threats — a structured analysis framework |
| **Sector Profile** | The scoring calibration applied based on the company's industry |
| **Alert Category** | The type of opportunity the scanner detected (breakout, pullback, value, etc.) |
| **Catalyst** | An event that could move the stock significantly (earnings, product launch, news) |
        """)

    # ── DATA LIMITATIONS ──────────────────────────────────────────────────
    with st.expander("⚠️ Data limitations — what you need to know"):
        st.markdown("""
All data in FinVision comes from **Yahoo Finance (yfinance)** — a free public data source.
This means there are real limitations you should understand before acting on anything.

---

**Delays**
- **Intraday data:** 15–20 minute delay. Never use for live order execution.
- **Daily prices:** Usually updated within minutes of market close.
- **Fundamental data (P/E, ROE, margins):** Updated quarterly. May be 1–3 months old.
- **Option chain data:** Reflects the previous session's close, not live.

---

**Accuracy issues**
- Earnings dates are approximate. Verify with the company's investor relations page or your broker.
- Some Bursa Malaysia (MY) stocks return incomplete fundamental data.
- Dividend data can be stale or missing for smaller companies.
- Free cash flow is not reported for banks — the scanner uses a neutral fallback.
- Option volume/OI can be slightly off due to settlement timing.

---

**What this means for you**
- Use FinVision to **identify candidates to research further** — not to make final decisions.
- Always cross-check any signal with your broker's live data.
- Always read the company's actual financial statements before investing.
- Nothing here is financial advice.

---

**Future improvements planned**
- Polygon.io or Alpaca integration for real-time US data
- Bursa Malaysia official data feed
- Broker API integration for live pricing
        """)

    # ── DISCLAIMER ─────────────────────────────────────────────────────────
    st.divider()
    st.warning(
        "**Disclaimer:** FinVision is a personal research and learning tool. "
        "All data is sourced from Yahoo Finance (free tier) and may be delayed, incomplete, or inaccurate. "
        "Nothing on this platform constitutes financial advice. "
        "Past performance of any indicator or signal does not guarantee future results. "
        "Always conduct your own independent research and consult a licensed financial adviser "
        "before making any investment decision."
    )
