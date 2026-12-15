"""
Predictive Scanner — 11 forward-looking signals to identify stocks likely to
move in the next 2-5 days. Each signal is scored 0-100 (normalized sum).

Setup types: BREAKING_OUT / PRE_BREAKOUT / MOMENTUM / BOUNCE / ACCUMULATION / WATCHLIST
"""
import pandas as pd
import numpy as np
from app.shared.utils import safe_float
from app.shared.data_sources import get_daily_history
from app.shared.universe import get_us_all_universe

# ─── Ticker Universes ────────────────────────────────────────────────────────

# Curated quick-scan: 30 highest-momentum, most-watched US names + sector ETFs
PREDICTIVE_TICKERS = [
    "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "META", "AMD", "GOOGL",
    "NFLX", "JPM", "V", "MA", "BAC", "CRM", "PLTR", "UBER",
    "COIN", "PYPL", "DIS", "INTC", "ORCL", "SHOP", "ARM", "QQQ",
    "XLK", "XLF", "XLE", "XLV", "LLY", "AVGO",
]

# Sector-organized universes — comprehensive S&P 500 sector coverage
SECTOR_UNIVERSES = {
    "Technology": [
        "AAPL", "MSFT", "NVDA", "AMD", "GOOGL", "META", "AVGO", "INTC", "QCOM", "TXN",
        "CRM", "NOW", "ADBE", "ORCL", "IBM", "CSCO", "ACN", "CTSH", "AMAT", "LRCX",
        "KLAC", "ADI", "MCHP", "SNPS", "CDNS", "ANSS", "PTC", "KEYS", "TEL", "APH",
        "CRWD", "PANW", "FTNT", "ZS", "DDOG", "NET", "SNOW", "PLTR", "SPLK",
        "HPQ", "HPE", "DELL", "CDW", "NTAP", "WDC", "STX",
        "SHOP", "MELI", "UBER", "ARM", "MSTR", "APP",
        "GPN", "FISV", "FIS", "PAYX", "ADP", "IT", "GDDY", "TYL",
    ],
    "Financials": [
        "JPM", "BAC", "WFC", "GS", "MS", "C", "USB", "PNC", "TFC", "KEY",
        "BLK", "SPGI", "MCO", "CME", "ICE", "CBOE", "NDAQ",
        "V", "MA", "AXP", "COF", "SYF", "DFS", "SCHW",
        "BRK-B", "CB", "AON", "MMC", "TRV", "PRU", "MET", "AFL",
        "ALL", "PGR", "AIG", "HIG", "LNC", "UNM", "CINF",
        "BX", "KKR", "APO", "CG", "ARES",
        "COIN", "SQ", "PYPL", "HOOD", "SOFI",
        "FITB", "HBAN", "MTB", "STT", "BK", "NTRS", "ZION", "CFG",
        "TROW", "RJF", "FDS", "MORN",
    ],
    "Consumer Discretionary": [
        "AMZN", "TSLA", "HD", "LOW", "TJX", "NKE", "LULU",
        "MCD", "SBUX", "YUM", "CMG", "DPZ", "QSR",
        "BKNG", "ORLY", "AZO", "ROST", "BBY", "DG", "DLTR", "TSCO",
        "NVR", "PHM", "DHI", "LEN", "TOL",
        "GRMN", "HAS", "MAT", "VFC", "RL", "TPR", "ULTA", "PVH",
        "MAR", "HLT", "H", "RCL", "CCL", "NCLH",
        "GM", "F", "APTV", "LKQ",
        "EBAY", "ETSY", "CVNA",
    ],
    "Consumer Staples": [
        "PG", "KO", "PEP", "WMT", "COST", "MDLZ", "MO", "PM",
        "EL", "CL", "KR", "SYY", "TSN", "ADM", "BG",
        "GIS", "KHC", "STZ", "MKC", "K", "CHD", "CLX", "KMB",
        "CAG", "SJM", "HRL", "CPB", "TAP", "MNST", "HSY", "WBA",
    ],
    "Healthcare": [
        "LLY", "JNJ", "UNH", "ABT", "TMO", "DHR", "MRK", "PFE",
        "BMY", "AMGN", "ABBV", "GILD", "REGN", "VRTX",
        "CI", "CVS", "ELV", "HCA", "HUM", "MOH", "CNC",
        "MDT", "SYK", "BSX", "ISRG", "EW", "ZTS",
        "IDXX", "RMD", "DXCM", "HOLX", "ALGN", "MTD", "WAT",
        "BDX", "BIIB", "MRNA", "BNTX", "NVAX",
        "IQV", "MCK", "CAH", "ABC", "BAX", "STE", "DGX", "LH",
        "PODD", "NTRA", "ILMN", "GEHC", "DVA", "HSIC",
        "INCY", "ALNY", "NBIX", "JAZZ", "VTRS", "OGN",
    ],
    "Industrials & Defense": [
        "CAT", "DE", "HON", "MMM", "GE", "RTX", "LMT", "BA", "NOC", "GD", "HII", "LHX",
        "UNP", "CSX", "NSC", "UPS", "FDX", "ODFL", "JBHT", "XPO", "CHRW", "EXPD", "KNX",
        "WM", "RSG", "CTAS", "VRSK", "CPRT",
        "ITW", "EMR", "ROK", "PH", "XYL", "CARR", "OTIS", "ROP", "GNRC", "IR", "AME",
        "TDG", "WAB", "FAST", "NDSN", "MAS", "SWK", "PNR", "GWW", "AOS", "RRX", "HEI",
        "AXON", "TRMB", "EFX", "LDOS", "SAIC", "BAH", "CACI", "FTV", "PCAR",
    ],
    "Energy": [
        "XOM", "CVX", "COP", "EOG", "PSX", "VLO", "MPC", "OXY", "SLB", "HAL",
        "DVN", "PXD", "FANG", "MRO", "APA", "HES",
        "KMI", "WMB", "OKE", "LNG", "BKR", "NOV", "CTRA", "EQT", "TPL",
        "GLD", "SLV", "GDX", "GDXJ",
    ],
    "Materials": [
        "LIN", "APD", "ECL", "SHW", "PPG", "NEM", "FCX", "NUE", "STLD",
        "CLF", "X", "AA", "MOS", "CF", "NTR", "FMC",
        "LYB", "DOW", "DD", "CE", "EMN", "IFF", "RPM", "AVY",
        "PKG", "IP", "WRK", "SEE", "SON", "MLM", "VMC",
    ],
    "Real Estate": [
        "AMT", "PLD", "EQIX", "SPG", "O", "PSA", "DLR", "WELL", "EXR",
        "AVB", "EQR", "ESS", "UDR", "CPT",
        "VNO", "SLG", "BXP", "CUZ",
        "VICI", "IRM", "SBAC", "CCI",
        "GLPI", "WPC", "NNN", "ARE", "BRX", "KIM", "REG",
        "HST", "CUBE", "LSI", "NSA", "REXR", "FR",
    ],
    "Utilities": [
        "NEE", "DUK", "SO", "AEP", "EXC", "XEL", "PEG", "WEC", "ED", "ES",
        "PPL", "FE", "EIX", "PCG", "ETR", "AEE", "AES", "LNT", "CMS",
        "NI", "EVRG", "PNW", "NRG", "AWK", "SRE", "D", "ATO", "CNP",
    ],
    "Communication & Media": [
        "NFLX", "DIS", "CMCSA", "VZ", "T", "TMUS",
        "CHTR", "WBD", "PARA", "FOXA", "FOX", "NWSA", "NWS",
        "OMC", "IPG", "LYV", "EA", "TTWO", "MTCH", "SPOT",
    ],
    "ETFs & Indices": [
        "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO",
        "XLK", "XLF", "XLE", "XLV", "XLI", "XLB", "XLP", "XLU", "XLRE", "XLC",
        "GLD", "SLV", "TLT", "HYG", "LQD", "GDX",
        "ARKK", "ARKG", "SOXX", "SMH", "VGT",
    ],
}

# Full US market: S&P 500 + high-liquidity growth names (~550 stocks)
FULL_US_UNIVERSE = get_us_all_universe()

BENCHMARK = "SPY"
HISTORY_PERIOD = "6mo"  # 6 months ≈ 126 trading days — enough for all indicators

# ─── Indicator Helpers ────────────────────────────────────────────────────────

def _ema(s, period):
    return s.ewm(span=period, adjust=False).mean()

def _sma(s, period):
    return s.rolling(period).mean()

def _rsi(s, period=14):
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(com=period-1, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(com=period-1, adjust=False).mean()
    return 100 - (100 / (1 + gain / loss.replace(0, np.nan)))

def _macd(s, fast=12, slow=26, sig=9):
    macd = _ema(s, fast) - _ema(s, slow)
    signal = macd.ewm(span=sig, adjust=False).mean()
    return macd, signal

def _bb(s, period=20, std=2.0):
    mid = _sma(s, period)
    sd  = s.rolling(period).std(ddof=0)
    return mid + std * sd, mid, mid - std * sd

def _atr(df, period=14):
    pc = df["Close"].shift(1)
    tr = pd.concat([df["High"]-df["Low"], (df["High"]-pc).abs(), (df["Low"]-pc).abs()], axis=1).max(axis=1)
    return tr.ewm(com=period-1, adjust=False).mean()

def _adx(df, period=14):
    high, low, close = df["High"], df["Low"], df["Close"]
    pc = close.shift(1)
    tr = pd.concat([high-low, (high-pc).abs(), (low-pc).abs()], axis=1).max(axis=1)
    up, dn = high.diff(), -low.diff()
    pdm = pd.Series(np.where((up>dn)&(up>0), up, 0.0), index=high.index)
    mdm = pd.Series(np.where((dn>up)&(dn>0), dn, 0.0), index=high.index)
    atr_s = tr.ewm(com=period-1, adjust=False).mean()
    pdi = (pdm.ewm(com=period-1, adjust=False).mean() / atr_s.replace(0, np.nan) * 100).fillna(0)
    mdi = (mdm.ewm(com=period-1, adjust=False).mean() / atr_s.replace(0, np.nan) * 100).fillna(0)
    dx  = ((pdi-mdi).abs() / (pdi+mdi).replace(0, np.nan) * 100).fillna(0)
    adx = dx.ewm(com=period-1, adjust=False).mean()
    return adx, pdi, mdi

def _obv(df):
    d = df["Close"].diff().apply(lambda x: 1 if x>0 else (-1 if x<0 else 0))
    return (d * df["Volume"]).cumsum()

def _stoch(df, k=14, d=3):
    ll = df["Low"].rolling(k).min()
    hh = df["High"].rolling(k).max()
    pct_k = ((df["Close"] - ll) / (hh - ll + 1e-10) * 100).fillna(50)
    pct_d = pct_k.rolling(d).mean()
    return pct_k, pct_d

# ─── Signal Detection (all check last 3 bars unless noted) ───────────────────

def _cross_up(fast, slow, lookback=3):
    """Did fast cross above slow within last `lookback` bars?"""
    for i in range(1, lookback + 1):
        try:
            if fast.iloc[-i] > slow.iloc[-i] and fast.iloc[-i-1] <= slow.iloc[-i-1]:
                return True, i - 1
        except Exception:
            pass
    return False, -1

def _cross_down(fast, slow, lookback=3):
    for i in range(1, lookback + 1):
        try:
            if fast.iloc[-i] < slow.iloc[-i] and fast.iloc[-i-1] >= slow.iloc[-i-1]:
                return True, i - 1
        except Exception:
            pass
    return False, -1

# ─── Score One Symbol ─────────────────────────────────────────────────────────

def score_symbol(symbol: str, df: pd.DataFrame, spy_20d_return: float) -> dict | None:
    if df.empty or len(df) < 40:
        return None

    close  = df["Close"]
    volume = df["Volume"]
    n      = len(close)

    # Indicators
    ema9  = _ema(close, 9)
    ema21 = _ema(close, 21)
    sma20 = _sma(close, 20)
    sma50 = _sma(close, 50)
    rsi   = _rsi(close)
    macd, macd_sig = _macd(close)
    bb_up, bb_mid, bb_lo = _bb(close)
    atr_s = _atr(df)
    adx, pdi, mdi = _adx(df)
    obv = _obv(df)
    stoch_k, stoch_d = _stoch(df)

    # Rolling metrics
    vol20   = volume.iloc[-20:]
    avg_vol = safe_float(vol20.mean()) if len(vol20) > 0 else 1
    high20d = safe_float(close.iloc[-20:].max())
    cur     = safe_float(close.iloc[-1])
    prev    = safe_float(close.iloc[-2])
    change  = (cur / prev - 1) * 100 if prev > 0 else 0

    r20     = (cur / safe_float(close.iloc[-21]) - 1) * 100 if n >= 21 else 0
    rs_vs_spy = r20 - spy_20d_return

    cur_rsi  = safe_float(rsi.iloc[-1], 50)
    cur_adx  = safe_float(adx.iloc[-1])
    cur_vol  = safe_float(volume.iloc[-1])
    vol_ratio = cur_vol / avg_vol if avg_vol > 0 else 1.0

    # BB width
    bbw_series = ((bb_up - bb_lo) / bb_mid.replace(0, np.nan) * 100).fillna(10)
    cur_bbw   = safe_float(bbw_series.iloc[-1])

    # ── 11 Signal Detectors ───────────────────────────────────────────────────

    # 1. EMA Cross — EMA9 crossed above EMA21 within last 3 bars
    ema_cross, ema_bars = _cross_up(ema9, ema21, lookback=3)

    # 2. MACD Bullish Cross — MACD crossed above signal within last 3 bars
    macd_cross, macd_bars = _cross_up(macd, macd_sig, lookback=3)

    # 3. Volume Surge — today 2× average AND price near 20d high
    vol_surge = vol_ratio >= 2.0 and cur >= high20d * 0.97

    # 4. BB Squeeze Breakout — was tight (<9%), now expanding and price up
    recent5 = bbw_series.iloc[-5:].mean() if len(bbw_series) >= 5 else cur_bbw
    prior10 = bbw_series.iloc[-15:-5].mean() if len(bbw_series) >= 15 else cur_bbw
    bb_squeezing  = recent5 < 8
    bb_breakout   = (prior10 < 9) and (recent5 > prior10 * 1.25) and (cur > prev)

    # 5. ADX DI Cross — +DI crossed above -DI with ADX > 20
    adx_cross, adx_bars = _cross_up(pdi, mdi, lookback=3)
    adx_cross = adx_cross and cur_adx > 20

    # 6. RS Leader — outperforming SPY by 3%+ over 20 days
    rs_leader = rs_vs_spy > 3

    # 7. OBV Accumulation — OBV rising while price flat/slightly down
    obv_acc = False
    if n >= 15:
        pr_chg  = (cur / safe_float(close.iloc[-15]) - 1) if safe_float(close.iloc[-15]) > 0 else 0
        obv_d   = safe_float(obv.iloc[-1]) - safe_float(obv.iloc[-15])
        obv_acc = obv_d > 0 and pr_chg < 0.02

    # 8. RSI Recovery — RSI was below 35 recently, now above
    rsi_rec, rsi_bars = False, -1
    if cur_rsi >= 35:
        for i in range(1, 8):
            try:
                if safe_float(rsi.iloc[-1-i]) < 35:
                    rsi_rec, rsi_bars = True, i; break
            except Exception:
                pass

    # 9. Support Bounce — price touched SMA20 or SMA50 then bounced 0.5%+
    sup_bounce = False
    for i in range(1, 4):
        try:
            pc = safe_float(close.iloc[-i-1])
            cc = safe_float(close.iloc[-i])
            s20v = safe_float(sma20.iloc[-i-1])
            s50v = safe_float(sma50.iloc[-i-1])
            bounced = cc > pc * 1.005
            if s20v > 0 and pc <= s20v * 1.01 and pc >= s20v * 0.97 and bounced: sup_bounce = True; break
            if s50v > 0 and pc <= s50v * 1.01 and pc >= s50v * 0.97 and bounced: sup_bounce = True; break
        except Exception:
            pass

    # 10. Stochastic Cross Up — %K crossed above %D from oversold zone (<40)
    stoch_cross, stoch_bars = False, -1
    for i in range(1, 4):
        try:
            ki, di = safe_float(stoch_k.iloc[-i]), safe_float(stoch_d.iloc[-i])
            kp, dp = safe_float(stoch_k.iloc[-i-1]), safe_float(stoch_d.iloc[-i-1])
            if ki > di and kp <= dp and kp < 40:
                stoch_cross, stoch_bars = True, i - 1; break
        except Exception:
            pass

    # 11. BB Squeeze Setup — coiling (not yet breaking out)
    bb_setup = bb_squeezing and not bb_breakout

    # ── Signal List with Descriptions ────────────────────────────────────────

    def bars_tag(b):
        if b == 0: return " (today)"
        if b > 0:  return f" ({b}d ago)"
        return ""

    signals = [
        {"name": "EMA Cross",          "triggered": ema_cross,   "points": 20, "bars_ago": ema_bars,
         "description": f"9-day avg crossed above 21-day avg{bars_tag(ema_bars)} — earliest bullish momentum signal"},
        {"name": "MACD Cross",         "triggered": macd_cross,  "points": 15, "bars_ago": macd_bars,
         "description": f"MACD crossed above signal line{bars_tag(macd_bars)} — buying pressure building"},
        {"name": "Volume Surge",       "triggered": vol_surge,   "points": 15, "bars_ago": 0,
         "description": f"Volume {vol_ratio:.1f}× average near 20d high — large buyers stepping in"},
        {"name": "BB Squeeze Breakout","triggered": bb_breakout, "points": 12, "bars_ago": 0,
         "description": "Tight range expanding upward — energy released from compression"},
        {"name": "ADX DI Cross",       "triggered": adx_cross,   "points": 10, "bars_ago": adx_bars if adx_cross else -1,
         "description": f"+DI crossed above -DI with ADX {cur_adx:.0f} — trend direction turning bullish"},
        {"name": "RS Leader",          "triggered": rs_leader,   "points": 10, "bars_ago": -1,
         "description": f"Outperforming SPY by {rs_vs_spy:+.1f}% over 20 days — market leader"},
        {"name": "OBV Accumulation",   "triggered": obv_acc,     "points": 10, "bars_ago": -1,
         "description": "Volume flow rising while price is flat — smart money quietly buying"},
        {"name": "RSI Recovery",       "triggered": rsi_rec,     "points":  8, "bars_ago": rsi_bars,
         "description": f"RSI bounced back from oversold zone{bars_tag(rsi_bars)} — selling exhausted"},
        {"name": "Support Bounce",     "triggered": sup_bounce,  "points":  8, "bars_ago": -1,
         "description": "Price touched 20 or 50-day average and bounced — key support holding"},
        {"name": "Stoch Cross Up",     "triggered": stoch_cross, "points":  5, "bars_ago": stoch_bars,
         "description": f"Stochastic crossed up from oversold zone{bars_tag(stoch_bars)} — short-term momentum reversing"},
        {"name": "BB Squeeze Setup",   "triggered": bb_setup,    "points":  3, "bars_ago": -1,
         "description": "Bands very narrow — price coiling, energy building for breakout direction"},
    ]

    # Correlated indicators are grouped and capped. EMA/MACD/ADX should confirm
    # one trend thesis, not count as three independent forecasts.
    trend_pts = min(25, (20 if ema_cross else 0) + (15 if macd_cross else 0) + (10 if adx_cross else 0))
    participation_pts = min(20, (15 if vol_surge else 0) + (10 if obv_acc else 0))
    structure_pts = min(15, (12 if bb_breakout else 0) + (8 if sup_bounce else 0) + (3 if bb_setup else 0))
    reversal_pts = min(10, (8 if rsi_rec else 0) + (5 if stoch_cross else 0))
    relative_pts = 10 if rs_leader else 0
    total_pts = trend_pts + participation_pts + structure_pts + reversal_pts + relative_pts
    pred_score = min(100, round(total_pts / 80 * 100))
    triggered  = [s for s in signals if s["triggered"]]

    # ── Setup Type ────────────────────────────────────────────────────────────
    if vol_surge and cur >= high20d * 0.99:
        setup = "BREAKING_OUT"
    elif bb_squeezing and not bb_breakout and (ema_cross or macd_cross):
        setup = "PRE_BREAKOUT"
    elif ema_cross or (macd_cross and rs_leader):
        setup = "MOMENTUM"
    elif rsi_rec or sup_bounce or stoch_cross:
        setup = "BOUNCE"
    elif obv_acc:
        setup = "ACCUMULATION"
    else:
        setup = "WATCHLIST"

    entry_hints = {
        "BREAKING_OUT":  "Research trigger: verify volume holds into the close",
        "PRE_BREAKOUT":  "Research trigger: price clears resistance on volume",
        "MOMENTUM":      "Study a controlled pullback toward EMA9",
        "BOUNCE":        "Research confirmation: a close above support",
        "ACCUMULATION":  "Wait for a breakout confirmation (EMA cross or volume surge)",
        "WATCHLIST":     "Monitor — no strong setup confirmation yet",
    }

    # ── Trade Setup (1.5× ATR) ─────────────────────────────────────────────────
    cur_atr  = safe_float(atr_s.iloc[-1])
    stop_loss = round(cur - 1.5 * cur_atr, 2)
    target_1r = round(cur + 1.5 * cur_atr, 2)
    target_2r = round(cur + 3.0 * cur_atr, 2)

    return {
        "symbol":          symbol,
        "price":           round(cur, 2),
        "change_pct":      round(change, 2),
        "setup_type":      setup,
        "predictive_score": pred_score,
        "score_type":      "SETUP_EVIDENCE_INDEX",
        "triggered_count": len(triggered),
        "signals":         signals,
        "rsi":             round(cur_rsi, 1),
        "volume_ratio":    round(vol_ratio, 2),
        "adx":             round(cur_adx, 1),
        "bb_width_pct":    round(cur_bbw, 1),
        "return_20d":      round(r20, 2),
        "rs_vs_spy":       round(rs_vs_spy, 2),
        "stop_loss":       stop_loss,
        "target_1r":       target_1r,
        "target_2r":       target_2r,
        "entry_hint":      entry_hints[setup],
    }


# ─── Run Full Predictive Scan ─────────────────────────────────────────────────

def run_predictive_scan(tickers=None, progress_cb=None) -> dict:
    """
    Fetch 6 months of daily data for all tickers + SPY benchmark.
    Return ranked dict with signals list and benchmark returns.
    """
    watch = tickers or PREDICTIVE_TICKERS

    # Benchmark
    spy_df = get_daily_history(BENCHMARK, period=HISTORY_PERIOD)
    spy_20d = 0.0
    if not spy_df.empty and len(spy_df) >= 21:
        spy_20d = (safe_float(spy_df["Close"].iloc[-1]) / safe_float(spy_df["Close"].iloc[-21]) - 1) * 100

    qqq_df = get_daily_history("QQQ", period=HISTORY_PERIOD)
    qqq_20d = 0.0
    if not qqq_df.empty and len(qqq_df) >= 21:
        qqq_20d = (safe_float(qqq_df["Close"].iloc[-1]) / safe_float(qqq_df["Close"].iloc[-21]) - 1) * 100

    results = []
    for i, sym in enumerate(watch):
        if progress_cb:
            progress_cb(i, len(watch), sym)
        try:
            df = get_daily_history(sym, period=HISTORY_PERIOD)
            result = score_symbol(sym, df, spy_20d)
            if result:
                results.append(result)
        except Exception as e:
            print(f"  [WARN predictive] {sym}: {e}")

    results.sort(key=lambda x: x["predictive_score"], reverse=True)

    return {
        "signals":       results,
        "spy_20d":       round(spy_20d, 2),
        "qqq_20d":       round(qqq_20d, 2),
        "total_scanned": len(results),
    }
