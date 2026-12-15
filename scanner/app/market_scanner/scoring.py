"""
Market scanner scoring — fully sector-profile-aware.
Imports SectorProfile from app.shared.sector_profiles to calibrate every
threshold to the company's actual industry (bank vs SaaS vs utility etc.).
"""
from app.market_scanner.utils import safe_float, clamp
from app.market_scanner.config import SCORE_WEIGHTS, RATING_LABELS
from app.shared.sector_profiles import get_sector_profile, SectorProfile


# Re-export for detectors that import _sector_type directly
def _sector_type(data: dict) -> str:
    """Legacy helper — prefer get_sector_profile() for new code."""
    p = get_sector_profile(data.get("sector", ""), data.get("industry", ""))
    if p.skip_de and p.pb_primary:      return "financial"
    if p.skip_de and not p.pb_primary:  return "reit"
    if p.stability_bonus >= 10:         return "utility"
    return "standard"


def _score_roe(roe, p: SectorProfile) -> float:
    if roe is None: return 0
    if roe > p.roe_excellent: return 35
    if roe > p.roe_good:      return 25
    if roe > p.roe_fair:      return 15
    if roe > 0:               return 8
    return 0


def _score_margin(pm, p: SectorProfile) -> float:
    if pm is None or p.skip_profit_margin: return 0
    if pm > p.margin_excellent: return 35
    if pm > p.margin_good:      return 25
    if pm > p.margin_fair:      return 15
    if pm > 0:                  return 8
    return 0


def _score_revenue_growth(rg, p: SectorProfile) -> float:
    if rg is None: return 0
    if rg > p.growth_excellent: return 40
    if rg > p.growth_good:      return 30
    if rg > p.growth_fair:      return 18
    if rg > p.growth_stagnant:  return 8
    return 0


def _score_earnings_growth(eg, p: SectorProfile) -> float:
    if eg is None: return 0
    if eg > p.growth_excellent: return 35
    if eg > p.growth_good:      return 25
    if eg > p.growth_fair:      return 15
    if eg > p.growth_stagnant:  return 8
    return 0


def _score_pe(pe, p: SectorProfile) -> float:
    if pe is None:   return 15
    if p.skip_pe:    return 15
    if pe <= 0:      return 0
    if pe < p.pe_cheap:     return 40
    if pe < p.pe_fair:      return 28
    if pe < p.pe_expensive: return 15
    return 0


def _score_pb(pb, p: SectorProfile) -> float:
    if pb is None: return 0
    if pb <= 0: return 0
    if p.pb_primary:
        if pb < p.pb_cheap:     return 50
        if pb < p.pb_fair:      return 30
        if pb < p.pb_expensive: return 12
        return 0
    if pb > p.skip_pb_if_above: return 0
    if pb < p.pb_cheap:    return 12
    if pb < p.pb_fair:     return 8
    if pb < p.pb_expensive: return 4
    return 0


def compute_all_scores(data: dict) -> dict:
    """
    Compute all 9 scoring dimensions using sector-profile-aware thresholds.
    Returns a dict suitable for direct use as DataFrame columns.
    """
    scores: dict = {}
    p = get_sector_profile(data.get("sector", ""), data.get("industry", ""))

    profit_margin    = safe_float(data.get("profit_margin"))
    roe              = safe_float(data.get("roe"))
    free_cash_flow   = safe_float(data.get("free_cash_flow"))
    operating_margin = safe_float(data.get("operating_margin"))

    # ── Quality score ────────────────────────────────────────────────────────
    q = _score_margin(profit_margin, p) + _score_roe(roe, p)
    if free_cash_flow is not None and free_cash_flow > 0:  q += 20
    if operating_margin is not None and operating_margin > p.margin_good: q += 10
    scores["quality_score"] = int(clamp(q, 0, 100))

    # ── Valuation score ──────────────────────────────────────────────────────
    trailing_pe    = safe_float(data.get("trailing_pe"))
    forward_pe     = safe_float(data.get("forward_pe"))
    peg_ratio      = safe_float(data.get("peg_ratio"))
    price_to_book  = safe_float(data.get("price_to_book"))
    price_to_sales = safe_float(data.get("price_to_sales"))
    revenue_growth = safe_float(data.get("revenue_growth"))

    v = _score_pe(trailing_pe, p)
    if not p.skip_pe and forward_pe is not None:
        fv = _score_pe(forward_pe, p)
        v += fv * 0.7   # forward PE gets 70% weight of trailing PE
    v += _score_pb(price_to_book, p)

    if peg_ratio is not None and peg_ratio > 0:
        if peg_ratio < 1:    v += 20
        elif peg_ratio < 1.5: v += 14
        elif peg_ratio < 2:   v += 8
        elif peg_ratio < 2.5: v += 3

    # P/S: primary for SaaS, secondary for others
    if price_to_sales is not None and price_to_sales > 0:
        ps_weight = 20 if p.ps_primary else 8
        if price_to_sales < p.ps_cheap:     v += ps_weight
        elif price_to_sales < p.ps_fair:    v += ps_weight * 0.5
        elif price_to_sales < p.ps_expensive: v += ps_weight * 0.2

    # Growth-adjusted valuation bonus
    if revenue_growth is not None and revenue_growth > p.growth_good and not p.pb_primary:
        if forward_pe is not None and forward_pe < p.pe_expensive:
            v += 12

    scores["valuation_score"] = int(clamp(v, 0, 100))

    # ── Growth score ─────────────────────────────────────────────────────────
    earnings_growth = safe_float(data.get("earnings_growth"))
    g = _score_revenue_growth(revenue_growth, p)
    g += _score_earnings_growth(earnings_growth, p)

    scores["growth_score"] = int(clamp(g * p.growth_weight_mult, 0, 100))

    # ── Trend score ──────────────────────────────────────────────────────────
    pct_vs_sma200 = safe_float(data.get("pct_vs_sma200"))
    pct_vs_sma50  = safe_float(data.get("pct_vs_sma50"))
    return_20d    = safe_float(data.get("return_20d_pct"))
    rsi           = safe_float(data.get("rsi_14"))

    t = 0
    if pct_vs_sma200 is not None:
        if pct_vs_sma200 > 10:   t += 25
        elif pct_vs_sma200 > 5:  t += 18
        elif pct_vs_sma200 > 0:  t += 12
        elif pct_vs_sma200 > -5: t += 3
    if pct_vs_sma50 is not None:
        if pct_vs_sma50 > 5:     t += 25
        elif pct_vs_sma50 > 0:   t += 18
        elif pct_vs_sma50 > -5:  t += 5
    if return_20d is not None:
        if return_20d > 10:   t += 20
        elif return_20d > 3:  t += 14
        elif return_20d > 0:  t += 8
        else:                 t += 3
    if rsi is not None:
        if 40 <= rsi <= 70:       t += 20
        elif (30 <= rsi < 40) or (70 < rsi <= 80): t += 10
        else:                     t += 3

    scores["trend_score"] = int(clamp(t, 0, 100))

    # ── Momentum score ───────────────────────────────────────────────────────
    return_5d     = safe_float(data.get("return_5d_pct"))
    volume_ratio  = safe_float(data.get("volume_ratio"))
    pct_from_high = safe_float(data.get("pct_from_20d_high"))

    m = 0
    if return_5d is not None:
        if return_5d > 5:    m += 30
        elif return_5d > 2:  m += 20
        elif return_5d > 0:  m += 10
        else:                m += 3
    if volume_ratio is not None:
        if volume_ratio > 2.0:   m += 30
        elif volume_ratio > 1.5: m += 22
        elif volume_ratio > 1.2: m += 15
        elif volume_ratio > 1.0: m += 8
        else:                    m += 3
    if pct_from_high is not None:
        if pct_from_high > -3:    m += 25
        elif pct_from_high > -8:  m += 18
        elif pct_from_high > -15: m += 10
        else:                     m += 3

    scores["momentum_score"] = int(clamp(m, 0, 100))

    # ── Dividend score ───────────────────────────────────────────────────────
    dividend_yield = safe_float(data.get("dividend_yield"))
    payout_ratio   = safe_float(data.get("payout_ratio"))

    d = 0
    if dividend_yield is None and payout_ratio is None:
        d = 50  # genuinely unknown, not a zero-yield company
    elif dividend_yield is not None:
        if dividend_yield > p.dividend_yield_great: d += 50
        elif dividend_yield > p.dividend_yield_good: d += 38
        elif dividend_yield > 1.5:                   d += 22
        elif dividend_yield > 0.5:                   d += 10
        else: d += 3

    max_payout = p.payout_reit_max if "reit" in (data.get("sector") or "").lower() else p.payout_ratio_max
    if dividend_yield is not None and dividend_yield > 0 and payout_ratio is not None and payout_ratio >= 0:
        if payout_ratio < 40:         d += 30
        elif payout_ratio < 60:       d += 22
        elif payout_ratio < max_payout: d += 14
        elif payout_ratio < 100:      d += 6
    elif dividend_yield is not None and dividend_yield > 0:
        d += 15  # unknown payout policy: partial neutral credit only

    if dividend_yield is not None and dividend_yield > 0 and free_cash_flow is not None and free_cash_flow > 0:
        d += 20

    # Bonus for sectors where dividends are expected
    if p.dividend_expected and dividend_yield is not None and dividend_yield > p.dividend_yield_good:
        d = min(d + 10, 100)

    scores["dividend_score"] = int(clamp(d, 0, 100))

    # ── Sector strength score — placeholder until rotation runs ─────────────
    scores["sector_strength_score"] = int(safe_float(data.get("sector_strength_score"), 50))

    # ── Unusual activity score ───────────────────────────────────────────────
    daily_ret = safe_float(data.get("daily_return_pct"))
    ua = 0
    if volume_ratio is not None:
        if volume_ratio > 3.0:   ua += 40
        elif volume_ratio > 2.0: ua += 30
        elif volume_ratio > 1.5: ua += 18
        elif volume_ratio > 1.2: ua += 10
    if daily_ret is not None:
        abs_ret = abs(daily_ret)
        if abs_ret > 5:     ua += 35
        elif abs_ret > 3:   ua += 25
        elif abs_ret > 1.5: ua += 15
        elif abs_ret > 0.5: ua += 8
    if pct_from_high is not None:
        if pct_from_high > -2:  ua += 25
        elif pct_from_high > -5: ua += 15

    scores["unusual_activity_score"] = int(clamp(ua, 0, 100))

    # ── Risk score (higher = more risk = penalty to total) ──────────────────
    r = 0
    if trailing_pe is not None:
        if trailing_pe > p.pe_expensive * 1.5: r += 25
        elif trailing_pe > p.pe_expensive:      r += 15

    # D/E risk: skip for financial/REIT; use sector-specific high threshold
    if not p.skip_de:
        de = safe_float(data.get("debt_to_equity"))
        if de is not None and de > p.de_high:
            fcf_r  = safe_float(data.get("free_cash_flow"), 0) or 0
            debt_r = safe_float(data.get("total_debt"), 1) or 1
            if debt_r > 0 and (fcf_r <= 0 or fcf_r / debt_r < 0.05):
                r += 25
            elif debt_r > 0 and fcf_r / debt_r < 0.10:
                r += 12

    if rsi is not None:
        if rsi > 80:   r += 20
        elif rsi > 75: r += 10

    if pct_from_high is not None and pct_from_high > -5:  r += 12  # extended
    if free_cash_flow is not None and free_cash_flow < 0:  r += 15
    if revenue_growth is not None and revenue_growth < p.growth_stagnant: r += 10
    if pct_vs_sma200 is not None and pct_vs_sma200 < -15: r += 10

    scores["risk_score"] = int(clamp(r, 0, 100))

    # ── Total score ──────────────────────────────────────────────────────────
    w = SCORE_WEIGHTS
    unusual_for_total = scores["unusual_activity_score"] if (daily_ret or 0) >= 0 else scores["unusual_activity_score"] * 0.25
    weighted = (
        scores["quality_score"]           * w["quality_score"]           / 100
        + scores["valuation_score"]       * w["valuation_score"]         / 100
        + scores["growth_score"]          * w["growth_score"]            / 100
        + scores["trend_score"]           * w["trend_score"]             / 100
        + scores["momentum_score"]        * w["momentum_score"]          / 100
        + scores["dividend_score"]        * w["dividend_score"]          / 100
        + scores["sector_strength_score"] * w["sector_strength_score"]   / 100
        + unusual_for_total                 * w["unusual_activity_score"]  / 100
    )
    risk_penalty = scores["risk_score"] * w["risk_score"] / 100
    raw_total = clamp(weighted - risk_penalty + p.stability_bonus, 0, 100)

    # Sparse records should not produce extreme rankings. Pull their score toward
    # neutral in direct proportion to coverage of the six core inputs.
    core_fields = ["trailing_pe", "revenue_growth", "profit_margin", "roe", "rsi_14", "volume_ratio"]
    available = sum(data.get(field) is not None for field in core_fields)
    coverage = available / len(core_fields)
    total = clamp(50 + (raw_total - 50) * coverage, 0, 100)
    scores["total_score"] = round(total, 1)

    # ── Rating ────────────────────────────────────────────────────────────────
    if total >= 80:   scores["rating_label"] = "STRONG_WATCH"
    elif total >= 65: scores["rating_label"] = "WATCH"
    elif total >= 50: scores["rating_label"] = "LIGHT_WATCH"
    else:             scores["rating_label"] = "IGNORE"

    # ── Confidence ───────────────────────────────────────────────────────────
    none_count = len(core_fields) - available
    scores["data_completeness_pct"] = round(coverage * 100, 1)
    scores["confidence_label"] = "HIGH" if none_count <= 1 else "MEDIUM" if none_count <= 3 else "LOW"

    return scores
