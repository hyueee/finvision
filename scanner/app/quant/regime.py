"""
Market Regime Detection — classify current market environment.

Regime drives which strategies to deploy:
  BULL    → momentum + breakout strategies
  CHOPPY  → mean-reversion + pairs trading
  BEAR    → avoid longs, reduce size, focus on shorts / hedges
  CRISIS  → cash is king, nothing works

Uses: SPY trend, VIX level, market breadth, SPY 20d return.
"""
import pandas as pd
import numpy as np
from app.shared.data_sources import get_daily_history
from app.shared.utils import safe_float

REGIME_COLORS = {
    "BULL":   "#22c55e",
    "CHOPPY": "#f59e0b",
    "BEAR":   "#ef4444",
    "CRISIS": "#7f1d1d",
    "UNKNOWN": "#888888",
}

REGIME_ADVICE = {
    "BULL": (
        "Market in uptrend with healthy breadth.",
        "Deploy: Breakout + Momentum strategies. Use SEPA/CAN SLIM filters. "
        "Full position sizes. Buy dips to key MAs.",
    ),
    "CHOPPY": (
        "Mixed signals — no clear trend. Breadth diverging from index.",
        "Deploy: Mean-reversion + Pairs trading. Reduce momentum exposure. "
        "Half position sizes. Tighten stops. Prefer quality over momentum.",
    ),
    "BEAR": (
        "Market in confirmed downtrend. Most stocks below SMA200.",
        "Avoid new longs. Hold only highest RS names. Use defined-risk options. "
        "Cash is a valid position. Short the weakest sectors.",
    ),
    "CRISIS": (
        "High fear (VIX > 35). Indiscriminate selling. Correlations go to 1.",
        "Stop all systematic strategies. Raise cash to 80%+. "
        "Crisis = opportunity later — build watchlist now, buy when VIX reverts.",
    ),
}

REGIME_STRATEGY_WEIGHTS = {
    "BULL":   {"momentum": 1.3, "breakout": 1.2, "reversal": 0.7, "pairs": 0.8},
    "CHOPPY": {"momentum": 0.7, "breakout": 0.8, "reversal": 1.3, "pairs": 1.4},
    "BEAR":   {"momentum": 0.4, "breakout": 0.5, "reversal": 1.0, "pairs": 1.2},
    "CRISIS": {"momentum": 0.2, "breakout": 0.2, "reversal": 0.5, "pairs": 0.5},
}


def detect_regime(breadth_pct_above_50: float = None) -> dict:
    """
    Detect current market regime using SPY + VIX data.
    breadth_pct_above_50: optional — from market breadth scan if already computed.
    Returns regime dict with: regime, color, summary, advice, strategy_weights.
    """
    try:
        spy_df  = get_daily_history("SPY",  period="1y")
        vix_df  = get_daily_history("^VIX", period="60d")
        qqq_df  = get_daily_history("QQQ",  period="60d")
        iwm_df  = get_daily_history("IWM",  period="60d")
    except Exception:
        return _unknown_regime()

    if spy_df.empty or len(spy_df) < 50:
        return _unknown_regime()

    spy_close = spy_df["Close"]
    spy_last  = safe_float(spy_close.iloc[-1])
    spy_sma50 = safe_float(spy_close.rolling(50).mean().iloc[-1])
    spy_sma200= safe_float(spy_close.rolling(200).mean().iloc[-1]) if len(spy_close) >= 200 else 0
    spy_20d   = round((spy_last / safe_float(spy_close.iloc[-21]) - 1) * 100, 2) if len(spy_close) >= 21 else 0
    spy_above_50  = spy_last > spy_sma50  if spy_sma50  > 0 else True
    spy_above_200 = spy_last > spy_sma200 if spy_sma200 > 0 else True

    vix_last = safe_float(vix_df["Close"].iloc[-1]) if not vix_df.empty else 18.0
    vix_20d_avg = safe_float(vix_df["Close"].rolling(20).mean().iloc[-1]) if len(vix_df) >= 20 else vix_last

    # QQQ and IWM trend
    qqq_last = safe_float(qqq_df["Close"].iloc[-1])  if not qqq_df.empty else 0
    qqq_sma50= safe_float(qqq_df["Close"].rolling(50).mean().iloc[-1]) if len(qqq_df) >= 50 else qqq_last
    iwm_last = safe_float(iwm_df["Close"].iloc[-1])  if not iwm_df.empty else 0
    iwm_sma50= safe_float(iwm_df["Close"].rolling(50).mean().iloc[-1]) if len(iwm_df) >= 50 else iwm_last

    breadth = breadth_pct_above_50 if breadth_pct_above_50 is not None else (70 if spy_above_50 else 35)

    # ── Regime Classification ─────────────────────────────────────────────────
    if vix_last >= 35:
        regime = "CRISIS"
    elif not spy_above_50 and not spy_above_200 and breadth < 35:
        regime = "BEAR"
    elif spy_above_50 and spy_above_200 and breadth >= 55 and vix_last < 25:
        regime = "BULL"
    else:
        regime = "CHOPPY"

    # Historical regime sequence (last 60 days, sampled weekly)
    history = []
    if len(spy_close) >= 60:
        for i in range(-60, 0, 5):
            sp = safe_float(spy_close.iloc[i])
            s50 = safe_float(spy_close.rolling(50).mean().iloc[i]) if abs(i) < len(spy_close) - 50 else sp
            ret = safe_float(spy_close.iloc[i] / spy_close.iloc[i-20] - 1) * 100 if abs(i) < len(spy_close) - 20 else 0
            h_regime = "BULL" if (sp > s50 and ret > 0) else "BEAR" if (sp < s50 and ret < -5) else "CHOPPY"
            history.append(h_regime)

    advice_short, advice_full = REGIME_ADVICE.get(regime, ("", ""))

    return {
        "regime":           regime,
        "color":            REGIME_COLORS[regime],
        "summary":          advice_short,
        "advice":           advice_full,
        "strategy_weights": REGIME_STRATEGY_WEIGHTS.get(regime, {}),
        "history":          history,
        # Raw metrics
        "spy_last":    round(spy_last, 2),
        "spy_sma50":   round(spy_sma50, 2),
        "spy_sma200":  round(spy_sma200, 2) if spy_sma200 else None,
        "spy_20d_pct": spy_20d,
        "spy_above_50":  spy_above_50,
        "spy_above_200": spy_above_200,
        "vix":         round(vix_last, 1),
        "vix_20d_avg": round(vix_20d_avg, 1),
        "breadth_pct": round(breadth, 1),
        "qqq_above_50": qqq_last > qqq_sma50 if qqq_sma50 > 0 else None,
        "iwm_above_50": iwm_last > iwm_sma50 if iwm_sma50 > 0 else None,
    }


def _unknown_regime() -> dict:
    return {
        "regime": "UNKNOWN", "color": "#888888",
        "summary": "Could not fetch market data.",
        "advice": "Check internet connection.",
        "strategy_weights": {}, "history": [],
        "spy_last": 0, "vix": 0, "breadth_pct": 50,
    }
