from app.market_scanner.utils import safe_float

_FINANCIAL_SECTORS = {"financial services", "financials", "banks", "insurance",
                      "diversified financials", "capital markets"}
_REIT_SECTORS      = {"real estate", "reits"}

def _is_financial(data: dict) -> bool:
    s = (data.get("sector") or "").lower()
    i = (data.get("industry") or "").lower()
    return any(x in s or x in i for x in _FINANCIAL_SECTORS | _REIT_SECTORS)


def is_quality_pullback(data: dict) -> bool:
    """
    Quality pullback: a high-quality stock that has dipped from its recent high
    while remaining in a primary uptrend (above both SMAs, golden cross intact).

    Golden cross math:
      pct_vs_sma50  = (price - SMA50)  / SMA50
      pct_vs_sma200 = (price - SMA200) / SMA200
      SMA50 > SMA200 (golden cross) ↔ pct_vs_sma200 > pct_vs_sma50
      (price further above SMA200 means SMA200 is lower, so SMA50 > SMA200)
    """
    pct_vs_sma200   = safe_float(data.get("pct_vs_sma200"))
    pct_vs_sma50    = safe_float(data.get("pct_vs_sma50"))
    pct_from_20d_hi = safe_float(data.get("pct_from_20d_high"))
    rsi             = safe_float(data.get("rsi_14"))
    profit_margin   = safe_float(data.get("profit_margin"))

    # Must be above SMA-200 (primary uptrend)
    if pct_vs_sma200 is None or pct_vs_sma200 <= 0:
        return False

    # Golden cross: pct_vs_sma200 > pct_vs_sma50 means SMA50 > SMA200
    if pct_vs_sma50 is None or pct_vs_sma200 <= pct_vs_sma50:
        return False

    # Pulled back from high but not broken: -18% to -2% from 20d high
    if pct_from_20d_hi is None or not (-18 <= pct_from_20d_hi <= -2):
        return False

    # RSI in reset zone — not oversold collapse, not overbought
    if rsi is None or not (32 <= rsi <= 62):
        return False

    # Business quality gate: skip for financial sector (margin metric not meaningful there)
    if not _is_financial(data) and profit_margin is not None and profit_margin <= 5:
        return False

    return True


def is_breakout(data: dict) -> bool:
    """
    Detect a potential breakout:
    - Near 20-day high: pct_from_20d_high > -3
    - Volume confirmation: volume_ratio >= 1.5
    - Above SMA-50 and SMA-200
    - 20-day return is positive
    """
    pct_from_20d_hi = safe_float(data.get("pct_from_20d_high"))
    volume_ratio    = safe_float(data.get("volume_ratio"))
    pct_vs_sma50    = safe_float(data.get("pct_vs_sma50"))
    pct_vs_sma200   = safe_float(data.get("pct_vs_sma200"))
    return_20d      = safe_float(data.get("return_20d_pct"))

    if pct_from_20d_hi is None or pct_from_20d_hi <= -3:
        return False
    if volume_ratio is None or volume_ratio < 1.5:
        return False
    if pct_vs_sma50 is None or pct_vs_sma50 <= 0:
        return False
    if pct_vs_sma200 is None or pct_vs_sma200 <= 0:
        return False
    if return_20d is None or return_20d <= 0:
        return False
    return True


def is_value_trap(data: dict) -> bool:
    """
    Detect a potential value trap: stock looks cheap by PE but has fundamental problems.
    PE threshold is market-aware — Bursa Malaysia and financial sector stocks legitimately
    trade at lower multiples, so require stricter red-flag confirmation there.
    """
    trailing_pe    = safe_float(data.get("trailing_pe"))
    revenue_growth = safe_float(data.get("revenue_growth"))
    profit_margin  = safe_float(data.get("profit_margin"))
    debt_to_equity = safe_float(data.get("debt_to_equity"))
    free_cash_flow = safe_float(data.get("free_cash_flow"))
    pct_vs_sma200  = safe_float(data.get("pct_vs_sma200"))
    market         = (data.get("market") or "US").upper()
    is_fin         = _is_financial(data)

    if trailing_pe is None:
        return False

    # Market-aware PE threshold
    # MY blue-chip banks often trade at PE 8–12 — not a trap, just a different market
    # Financial sector globally trades at lower PE by nature
    pe_threshold = 8 if (market == "MY" or is_fin) else 12
    if trailing_pe >= pe_threshold:
        return False

    # Need ≥2 red flags to call it a trap
    # For financials: skip D/E (structural leverage), use FCF and growth instead
    red_flags = 0
    if revenue_growth is not None and revenue_growth < 0:          # actually shrinking
        red_flags += 1
    elif revenue_growth is not None and revenue_growth < 2:
        red_flags += 0.5                                           # stagnating
    if profit_margin is not None and profit_margin < 3:
        red_flags += 1
    if not is_fin and debt_to_equity is not None and debt_to_equity > 300:
        red_flags += 1                                             # skip for banks/REITs
    if free_cash_flow is not None and free_cash_flow < 0:
        red_flags += 1
    if pct_vs_sma200 is not None and pct_vs_sma200 < -20:
        red_flags += 1                                             # price in sustained downtrend

    return red_flags >= 2


def is_dividend_quality(data: dict) -> bool:
    """
    Detect a quality dividend stock.
    D/E check is skipped for financial sector (banks/REITs) — structural leverage is normal.
    Payout ratio threshold is relaxed for REITs (they must distribute 90%+ by law).
    """
    dividend_yield = safe_float(data.get("dividend_yield"))
    payout_ratio   = safe_float(data.get("payout_ratio"))
    profit_margin  = safe_float(data.get("profit_margin"))
    debt_to_equity = safe_float(data.get("debt_to_equity"))
    free_cash_flow = safe_float(data.get("free_cash_flow"))
    is_fin         = _is_financial(data)
    sector         = (data.get("sector") or "").lower()
    is_reit        = "real estate" in sector or "reit" in sector

    if dividend_yield is None or dividend_yield < 2.5:
        return False

    # REITs must pay out 90%+ by law — don't penalise for high payout ratio
    max_payout = 95 if is_reit else 75
    if payout_ratio is not None and payout_ratio > max_payout:
        return False

    if profit_margin is not None and profit_margin <= 0:
        return False

    # D/E check: skip for financials and REITs — leverage is structural
    if not (is_fin or is_reit) and debt_to_equity is not None and debt_to_equity > 250:
        return False

    if free_cash_flow is not None and free_cash_flow < 0:
        return False

    return True


def is_momentum(data: dict) -> bool:
    """
    Detect strong price momentum:
    - 20-day return > 8%
    - 60-day return > 12%
    - Price > SMA-50 by at least 3%
    - Volume above average
    """
    return_20d   = safe_float(data.get("return_20d_pct"))
    return_60d   = safe_float(data.get("return_60d_pct"))
    pct_vs_sma50 = safe_float(data.get("pct_vs_sma50"))
    volume_ratio = safe_float(data.get("volume_ratio"))

    if return_20d is None or return_20d <= 8:
        return False
    if return_60d is None or return_60d <= 12:
        return False
    if pct_vs_sma50 is None or pct_vs_sma50 <= 3:
        return False
    if volume_ratio is None or volume_ratio < 1.2:
        return False
    return True


def classify_alert_category(data: dict, scores: dict) -> str:
    """
    Assign a single alert category based on detector results and dimension scores.

    Key design principle: use DIMENSION-SPECIFIC scores for setup-based categories,
    not total_score — because:
    - Quality pullback stocks have LOW momentum/unusual activity by definition
    - Dividend stocks have LOW unusual activity by definition
    Both would score too low on the balanced total to trigger at reasonable thresholds.
    """
    total_score      = safe_float(scores.get("total_score"), 0)
    quality_score    = safe_float(scores.get("quality_score"), 0)
    valuation_score  = safe_float(scores.get("valuation_score"), 0)
    growth_score     = safe_float(scores.get("growth_score"), 0)
    momentum_score   = safe_float(scores.get("momentum_score"), 0)
    dividend_yield   = safe_float(data.get("dividend_yield"))
    unusual_signal   = data.get("unusual_signal")

    # 1. Value trap — always flag regardless of score
    if is_value_trap(data):
        return "VALUE_TRAP_RISK"

    # 2. Quality pullback — requires strong QUALITY dimension, not overall balanced score
    #    (pullback stocks have suppressed momentum → total score is naturally lower)
    if quality_score >= 60 and is_quality_pullback(data):
        return "QUALITY_PULLBACK"

    # 3. Breakout — requires momentum confirmation + decent overall quality
    if is_breakout(data) and (momentum_score >= 50 or total_score >= 55):
        return "BREAKOUT_WATCH"

    # 4. Momentum — pure price strength
    if is_momentum(data) and total_score >= 50:
        return "MOMENTUM_WATCH"

    # 5. Dividend quality — requires passing the quality check (sector-aware)
    if dividend_yield is not None and dividend_yield > 3 and is_dividend_quality(data):
        return "DIVIDEND_QUALITY_WATCH"

    # 6. Quality compounder — top-tier overall OR strong fundamentals regardless of momentum
    #    A business scoring 80+ on quality and 60+ on growth is a compounder even if
    #    it isn't making unusual moves today (which balanced score penalises).
    if total_score >= 75:
        return "QUALITY_COMPOUNDER_WATCH"
    if quality_score >= 75 and growth_score >= 55:
        return "QUALITY_COMPOUNDER_WATCH"

    # 7. Value play — cheap + decent quality
    if valuation_score >= 70 and quality_score >= 50:
        return "VALUE_WATCH"

    # 8. Growth play — high growth even at a premium
    if growth_score >= 70 and total_score >= 45:
        return "GROWTH_WATCH"

    # 9. Unusual activity — volume/gap anomaly worth noting
    if unusual_signal:
        return "UNUSUAL_ACTIVITY"

    # 10. Caution only if both score AND key dimensions are weak
    if total_score < 35 and quality_score < 40:
        return "CAUTION_ALERT"

    # 11. Default: good quality or decent total → light watch
    if quality_score >= 60 or total_score >= 50:
        return "QUALITY_COMPOUNDER_WATCH"

    return "CAUTION_ALERT"
