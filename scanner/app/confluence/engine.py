"""
Confluence Scanner Engine — scenario-adaptive multi-signal stock ranking.

Takes raw ticker data (from batch_fetch) and produces a single 0-100
confluence score by applying scenario-specific weights across existing
sub-scores plus extra technical bonus signals.
"""
import pandas as pd
from app.market_scanner.scoring import compute_all_scores
from app.market_scanner.utils import safe_float, clamp


# ── Scenario registry ────────────────────────────────────────────────────────

SCENARIOS = {
    "auto":            "🔄 Auto (Regime Adaptive)",
    "bull_momentum":   "🚀 Bull Momentum",
    "bear_defense":    "🛡️ Bear Defense",
    "value_hunt":      "💎 Value Hunt",
    "quality_growth":  "📊 Quality Growth",
    "mean_reversion":  "📉 Mean Reversion",
    "dividend_income": "💰 Dividend Income",
    "rate_cut_play":   "✂️ Rate Cut Play",
}

SCENARIO_DESCRIPTIONS = {
    "auto":            "Regime detected automatically — weights shift with market environment.",
    "bull_momentum":   "Breakout leaders: strong trend + rising volume. Best in BULL markets.",
    "bear_defense":    "Defensive quality + dividend stocks with low beta. Best in BEAR/CRISIS.",
    "value_hunt":      "Cheap vs fundamentals: high quality at low valuation. Works any regime.",
    "quality_growth":  "High ROE + growing revenue at a reasonable price. Core long-term hold.",
    "mean_reversion":  "Oversold quality stocks near key support. Contrarian bounce setup.",
    "dividend_income": "Reliable yield backed by strong FCF. Good in sideways/bear markets.",
    "rate_cut_play":   "Growth + REIT + rate-sensitive names that re-rate when rates fall.",
}

# Regime → scenario mapping for auto mode
REGIME_SCENARIO = {
    "BULL":    "bull_momentum",
    "CHOPPY":  "quality_growth",
    "BEAR":    "bear_defense",
    "CRISIS":  "dividend_income",
    "UNKNOWN": "quality_growth",
}

# Scenario sub-score weights (must sum to 1.0 per scenario)
_WEIGHTS = {
    "bull_momentum": {
        "trend_score": 0.35, "momentum_score": 0.30, "growth_score": 0.20,
        "quality_score": 0.10, "valuation_score": 0.05, "dividend_score": 0.00,
    },
    "bear_defense": {
        "quality_score": 0.40, "dividend_score": 0.25, "valuation_score": 0.20,
        "trend_score": 0.10, "growth_score": 0.05, "momentum_score": 0.00,
    },
    "value_hunt": {
        "valuation_score": 0.40, "quality_score": 0.30, "growth_score": 0.20,
        "trend_score": 0.05, "momentum_score": 0.05, "dividend_score": 0.00,
    },
    "quality_growth": {
        "quality_score": 0.35, "growth_score": 0.35, "trend_score": 0.15,
        "momentum_score": 0.10, "valuation_score": 0.05, "dividend_score": 0.00,
    },
    "dividend_income": {
        "dividend_score": 0.40, "quality_score": 0.30, "valuation_score": 0.20,
        "trend_score": 0.05, "growth_score": 0.05, "momentum_score": 0.00,
    },
    "rate_cut_play": {
        "growth_score": 0.35, "trend_score": 0.25, "momentum_score": 0.20,
        "quality_score": 0.15, "valuation_score": 0.05, "dividend_score": 0.00,
    },
}

# Risk penalty multiplier per scenario
_RISK_MULT = {
    "bull_momentum":   0.8,
    "bear_defense":    1.5,
    "value_hunt":      1.0,
    "quality_growth":  1.0,
    "mean_reversion":  0.5,
    "dividend_income": 1.2,
    "rate_cut_play":   0.7,
}

SUB_SCORE_COLS = [
    "quality_score", "valuation_score", "growth_score",
    "trend_score", "momentum_score", "dividend_score",
]


# ── Scoring helpers ──────────────────────────────────────────────────────────

def _technical_bonus(data: dict, scenario: str) -> float:
    """
    Extra signals beyond existing sub-scores: RSI zone, SMA stack,
    volume confirmation, earnings safety. Returns 0-15 points.
    """
    bonus     = 0.0
    rsi       = safe_float(data.get("rsi_14"))
    pct200    = safe_float(data.get("pct_vs_sma200"))
    vr        = safe_float(data.get("volume_ratio"))
    days_earn = data.get("days_to_earnings")

    if scenario == "mean_reversion":
        if rsi is not None:
            if rsi < 30:   bonus += 6
            elif rsi < 38: bonus += 4
            elif rsi < 45: bonus += 2
        if pct200 is not None and -8 <= pct200 <= 5:
            bonus += 5
        if vr is not None and vr > 1.5:
            bonus += 4
    else:
        if rsi is not None:
            if 45 <= rsi <= 65:                       bonus += 5
            elif 35 <= rsi < 45 or 65 < rsi <= 75:   bonus += 2
        if pct200 is not None and pct200 > 0:
            bonus += 4
        if vr is not None and vr > 1.2:
            bonus += 3
        # Earnings safety: no event risk in next 14 days
        if days_earn is None or days_earn > 14 or days_earn < 0:
            bonus += 3

    return min(bonus, 15.0)


def _mean_reversion_score(scores: dict, data: dict) -> float:
    """Special score path for mean reversion — rewards oversold quality stocks."""
    quality = scores.get("quality_score", 0)
    rsi     = safe_float(data.get("rsi_14"))
    pct200  = safe_float(data.get("pct_vs_sma200"))
    ret20   = safe_float(data.get("return_20d_pct"))
    vr      = safe_float(data.get("volume_ratio"))

    s = quality * 0.40  # must be a quality company, not a broken one

    rsi_score = 0
    if rsi is not None:
        if rsi < 25:    rsi_score = 90
        elif rsi < 30:  rsi_score = 75
        elif rsi < 38:  rsi_score = 60
        elif rsi < 45:  rsi_score = 40
        elif rsi < 55:  rsi_score = 20
    s += rsi_score * 0.25

    pull_score = 0
    if ret20 is not None:
        if -20 <= ret20 <= -8:   pull_score = 80
        elif -30 <= ret20 < -20: pull_score = 55
        elif -8 <= ret20 <= -3:  pull_score = 45
        elif ret20 < -30:        pull_score = 20
    s += pull_score * 0.20

    sma_score = 0
    if pct200 is not None:
        if -5 <= pct200 <= 5:     sma_score = 80
        elif -10 <= pct200 < -5:  sma_score = 55
        elif -15 <= pct200 < -10: sma_score = 30
    s += sma_score * 0.10

    vol_score = 0
    if vr is not None:
        if vr > 2.5:    vol_score = 80
        elif vr > 1.8:  vol_score = 55
        elif vr > 1.3:  vol_score = 35
    s += vol_score * 0.05

    return clamp(s, 0, 100)


def _scenario_adjustment(data: dict, scenario: str) -> float:
    """Independent characteristics promised by scenario descriptions."""
    beta = safe_float(data.get("beta"))
    sector = str(data.get("sector") or "").lower()
    adjustment = 0.0
    if scenario == "bear_defense" and beta is not None:
        adjustment += 8 if beta <= 0.8 else 3 if beta <= 1.0 else -8 if beta >= 1.4 else 0
    elif scenario == "rate_cut_play":
        if any(name in sector for name in ("real estate", "reit", "utility", "technology")):
            adjustment += 7
        elif any(name in sector for name in ("energy", "financial")):
            adjustment -= 3
    return adjustment


def _setup_hint(scores: dict, data: dict, scenario: str) -> str:
    hints = []
    rsi    = safe_float(data.get("rsi_14"))
    pct200 = safe_float(data.get("pct_vs_sma200"))
    vr     = safe_float(data.get("volume_ratio"))
    ret5   = safe_float(data.get("return_5d_pct"))
    ret20  = safe_float(data.get("return_20d_pct"))
    divy   = safe_float(data.get("dividend_yield"))

    if scenario == "mean_reversion":
        if rsi and rsi < 38:          hints.append(f"RSI {rsi:.0f} oversold")
        if pct200 and abs(pct200) < 8: hints.append("Near SMA200")
        if vr and vr > 1.5:            hints.append(f"Vol {vr:.1f}x")
        if ret20:                      hints.append(f"{ret20:.0f}% pullback")
    elif scenario == "bull_momentum":
        if pct200 and pct200 > 5:     hints.append(f"+{pct200:.0f}% vs SMA200")
        if vr and vr > 1.3:            hints.append(f"Vol {vr:.1f}x")
        if ret5 and ret5 > 2:          hints.append(f"+{ret5:.1f}% 5d")
    elif scenario == "bear_defense":
        if divy and divy > 2:          hints.append(f"Yield {divy:.1f}%")
        if scores.get("quality_score", 0) > 70: hints.append("High quality")
        if data.get("beta") and data["beta"] < 0.8: hints.append(f"Beta {data['beta']:.1f}")
    elif scenario == "value_hunt":
        if scores.get("valuation_score", 0) > 70: hints.append("Cheap vs fundamentals")
        if data.get("peg_ratio") and data["peg_ratio"] < 1: hints.append(f"PEG {data['peg_ratio']:.1f}")
    elif scenario == "dividend_income":
        if divy:                       hints.append(f"Yield {divy:.1f}%")
        if scores.get("dividend_score", 0) > 70: hints.append("Sustainable dividend")
    elif scenario == "rate_cut_play":
        if scores.get("growth_score", 0) > 65: hints.append("High growth")
        if pct200 and pct200 > 0:     hints.append("Above SMA200")
    elif scenario == "quality_growth":
        if scores.get("quality_score", 0) > 70:  hints.append("High quality")
        if scores.get("growth_score", 0) > 65:   hints.append("Strong growth")

    return " · ".join(hints) if hints else scenario.replace("_", " ").title()


# ── Public API ───────────────────────────────────────────────────────────────

def compute_confluence(data: dict, scenario: str) -> dict:
    """
    Compute confluence score for a single ticker.
    data: raw dict from fetch_ticker_data / batch_fetch row
    scenario: key from SCENARIOS (not "auto" — resolve that before calling)
    """
    scores = compute_all_scores(data)
    risk   = scores.get("risk_score", 0)

    if scenario == "mean_reversion":
        base = _mean_reversion_score(scores, data)
    else:
        weights = _WEIGHTS.get(scenario, _WEIGHTS["quality_growth"])
        base = sum(scores.get(col, 0) * w for col, w in weights.items())

    bonus   = _technical_bonus(data, scenario)
    penalty = risk * _RISK_MULT.get(scenario, 1.0) * 0.10
    scenario_adjustment = _scenario_adjustment(data, scenario)
    raw_confluence = clamp(base + bonus + scenario_adjustment - penalty, 0, 100)
    coverage = safe_float(scores.get("data_completeness_pct"), 0) / 100
    confluence = clamp(50 + (raw_confluence - 50) * coverage, 0, 100)

    c = confluence
    grade = "S" if c >= 80 else "A" if c >= 70 else "B" if c >= 58 else "C" if c >= 45 else "D"

    return {
        "symbol":           data.get("ticker", ""),
        "company":          data.get("company_name", ""),
        "sector":           data.get("sector", ""),
        "current_price":    data.get("current_price"),
        "daily_return_pct": data.get("daily_return_pct"),
        "market_cap":       data.get("market_cap"),
        "beta":             data.get("beta"),
        "confluence_score": round(confluence, 1),
        "grade":            grade,
        "technical_bonus":  round(bonus, 1),
        "scenario_adjustment": round(scenario_adjustment, 1),
        "data_completeness_pct": scores.get("data_completeness_pct", 0),
        "setup_hint":       _setup_hint(scores, data, scenario),
        **{k: scores.get(k, 0) for k in SUB_SCORE_COLS},
        "risk_score":       scores.get("risk_score", 0),
        "confidence_label": scores.get("confidence_label", "LOW"),
        "rsi_14":           data.get("rsi_14"),
        "volume_ratio":     data.get("volume_ratio"),
        "pct_vs_sma200":    data.get("pct_vs_sma200"),
        "pct_vs_sma50":     data.get("pct_vs_sma50"),
        "return_5d_pct":    data.get("return_5d_pct"),
        "return_20d_pct":   data.get("return_20d_pct"),
        "return_60d_pct":   data.get("return_60d_pct"),
        "dividend_yield":   data.get("dividend_yield"),
        "trailing_pe":      data.get("trailing_pe"),
        "peg_ratio":        data.get("peg_ratio"),
        "days_to_earnings": data.get("days_to_earnings"),
    }


def batch_confluence(df_raw: pd.DataFrame, scenario: str) -> pd.DataFrame:
    """
    Score all tickers in a batch_fetch DataFrame for the given scenario.
    Returns sorted DataFrame (highest confluence first).
    """
    rows = []
    for _, row in df_raw.iterrows():
        try:
            rows.append(compute_confluence(row.to_dict(), scenario))
        except Exception:
            pass
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("confluence_score", ascending=False).reset_index(drop=True)
