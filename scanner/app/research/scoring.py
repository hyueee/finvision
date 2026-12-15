from __future__ import annotations

from .config import MODE_WEIGHTS, DEFAULT_MODE
from .models import ScoreBreakdown
from .utils import safe_float, clamp
from app.shared.sector_profiles import get_sector_profile, SectorProfile


def _score_roe(roe: float | None, p: SectorProfile) -> float:
    if roe is None: return 0.0
    if roe > p.roe_excellent: return 30.0
    if roe > p.roe_good:      return 20.0
    if roe > p.roe_fair:      return 10.0
    if roe > 0:               return 5.0
    return 0.0


def _score_margin(pm: float | None, p: SectorProfile) -> float:
    if pm is None or p.skip_profit_margin: return 0.0
    if pm > p.margin_excellent: return 25.0
    if pm > p.margin_good:      return 15.0
    if pm > p.margin_fair:      return 8.0
    if pm > 0:                  return 3.0
    return 0.0


def _score_operating_margin(om: float | None, p: SectorProfile) -> float:
    if om is None: return 0.0
    if om > p.margin_excellent: return 25.0
    if om > p.margin_good:      return 15.0
    if om > p.margin_fair:      return 8.0
    if om > 0:                  return 3.0
    return 0.0


def _quality_score(data: dict, p: SectorProfile) -> float:
    score = 0.0
    score += _score_roe(safe_float(data.get("roe")), p)
    score += _score_margin(safe_float(data.get("profit_margin")), p)
    score += _score_operating_margin(safe_float(data.get("operating_margin")), p)
    if p.name in ("Utilities", "Real Estate / REITs", "Consumer Staples", "Banking", "Telecommunications"):
        score += 15.0  # stability credit for reliable sectors
    return clamp(score, 0, 100)


def _score_revenue_growth(rg: float | None, p: SectorProfile) -> float:
    if rg is None: return 0.0
    if rg > p.growth_excellent: return 35.0
    if rg > p.growth_good:      return 25.0
    if rg > p.growth_fair:      return 15.0
    if rg > p.growth_stagnant:  return 8.0
    return 0.0


def _score_earnings_growth(eg: float | None, p: SectorProfile) -> float:
    if eg is None: return 0.0
    if eg > p.growth_excellent: return 35.0
    if eg > p.growth_good:      return 25.0
    if eg > p.growth_fair:      return 15.0
    if eg > p.growth_stagnant:  return 8.0
    return 0.0


def _growth_score(data: dict, p: SectorProfile) -> float:
    score = 0.0
    score += _score_revenue_growth(safe_float(data.get("revenue_growth")), p)
    score += _score_earnings_growth(safe_float(data.get("earnings_growth")), p)
    return clamp(score * p.growth_weight_mult, 0, 100)


def _score_pe(pe: float | None, p: SectorProfile) -> float:
    if pe is None:   return 15.0  # neutral when unavailable
    if p.skip_pe:    return 15.0
    if pe <= 0:      return 0.0   # negative earnings
    if pe < p.pe_cheap:     return 30.0
    if pe < p.pe_fair:      return 18.0
    if pe < p.pe_expensive: return 8.0
    return 0.0


def _score_forward_pe(fpe: float | None, p: SectorProfile) -> float:
    if fpe is None or p.skip_pe: return 0.0
    if fpe <= 0: return 0.0
    if fpe < p.pe_cheap:     return 25.0
    if fpe < p.pe_fair:      return 15.0
    if fpe < p.pe_expensive: return 6.0
    return 0.0


def _score_pb(pb: float | None, p: SectorProfile) -> float:
    if pb is None: return 0.0
    if pb <= 0: return 0.0
    if p.pb_primary:
        # Banks: P/B is the primary valuation metric
        if pb < p.pb_cheap:     return 40.0
        if pb < p.pb_fair:      return 25.0
        if pb < p.pb_expensive: return 12.0
        return 0.0
    if pb > p.skip_pb_if_above: return 0.0   # meaningless for buyback companies
    if pb < p.pb_cheap:    return 15.0
    if pb < p.pb_fair:     return 8.0
    if pb < p.pb_expensive: return 4.0
    return 0.0


def _score_ps(ps: float | None, p: SectorProfile) -> float:
    if ps is None: return 0.0
    if ps <= 0: return 0.0
    weight = 20.0 if p.ps_primary else 8.0
    if ps < p.ps_cheap:     return weight
    if ps < p.ps_fair:      return weight * 0.5
    if ps < p.ps_expensive: return weight * 0.2
    return 0.0


def _score_peg(peg: float | None) -> float:
    if peg is None: return 0.0
    if peg <= 0: return 0.0
    if peg < 1:    return 25.0
    if peg < 1.5:  return 15.0
    if peg < 2.0:  return 8.0
    if peg < 2.5:  return 3.0
    return 0.0


def _valuation_score(data: dict, p: SectorProfile, rg: float) -> float:
    score = 0.0
    score += _score_pe(safe_float(data.get("trailing_pe")), p)
    score += _score_forward_pe(safe_float(data.get("forward_pe")), p)
    score += _score_pb(safe_float(data.get("price_to_book")), p)
    score += _score_ps(safe_float(data.get("price_to_sales")), p)
    score += _score_peg(safe_float(data.get("peg_ratio")))
    # Growth-adjusted bonus for non-bank/utility sectors
    if not p.pb_primary and rg > p.growth_good:
        fpe = safe_float(data.get("forward_pe"))
        if fpe and fpe < p.pe_expensive:
            score += 10.0
    return clamp(score, 0, 100)


def _balance_sheet_score(data: dict, p: SectorProfile) -> float:
    score  = 0.0
    fcf    = safe_float(data.get("free_cash_flow"))
    cash   = safe_float(data.get("total_cash"))
    debt   = safe_float(data.get("total_debt"))
    de     = safe_float(data.get("debt_to_equity"))
    cr     = safe_float(data.get("current_ratio"))

    if p.skip_de:
        # Financial/REIT: yfinance doesn't provide meaningful FCF/CR for banks.
        # Fall back to a sector-calibrated neutral base, topped up by what IS available.
        # The quality_score (ROE) carries the primary bank quality signal.
        score = 50.0   # neutral base — D/E is structural, not a risk signal
        if fcf is not None and fcf > 0:  score += 25.0   # FCF available and positive
        elif fcf is None:                score += 10.0   # data absent — don't penalise
        if cash is not None and cash > 0: score += 10.0
        if cr is not None and cr > 1:    score += 10.0
        return clamp(score, 0, 100)

    # D/E scoring with sector-specific thresholds (yfinance % units)
    if de is not None:
        if de < p.de_conservative: score += 35.0
        elif de < p.de_moderate:   score += 25.0
        elif de < p.de_elevated:   score += 15.0
        elif de < p.de_high:       score += 8.0
        else:
            # Very high D/E — check if FCF covers debt service
            if debt and debt > 0 and fcf and fcf > 0 and fcf / debt > 0.15: score += 15.0
            elif debt and debt > 0 and fcf and fcf > 0 and fcf / debt > 0.05: score += 8.0

    # Current ratio
    if not p.skip_current_ratio and cr is not None:
        if cr > p.cr_strong:   score += 25.0
        elif cr > p.cr_good:   score += 18.0
        elif cr > p.cr_ok:     score += 12.0
        elif fcf is not None and fcf > 0: score += 10.0
        else:                  score += 3.0
    elif p.skip_current_ratio:
        score += 12.0  # neutral credit

    # Net cash position
    if cash is not None and debt is not None and cash > debt: score += 20.0
    elif fcf and fcf > 0 and debt and debt > 0 and fcf / debt > 0.2: score += 10.0

    if fcf is not None and fcf > 0: score += 10.0
    return clamp(score, 0, 100)


def _profitability_score(data: dict, p: SectorProfile) -> float:
    score = 0.0
    gm  = safe_float(data.get("gross_margin"))
    roa = safe_float(data.get("roa"))
    fcf = safe_float(data.get("free_cash_flow"))
    ocf = safe_float(data.get("operating_cash_flow"))
    om  = safe_float(data.get("operating_margin"))

    if not p.skip_gross_margin and gm is not None:
        if gm > p.gross_margin_excellent: score += 30.0
        elif gm > p.gross_margin_good:    score += 20.0
        elif gm > p.gross_margin_fair:    score += 12.0
        elif gm > 0:                      score += 6.0

    if roa is not None:
        if roa > 15:  score += 30.0
        elif roa > 10: score += 22.0
        elif roa > 5:  score += 14.0
        elif roa > 0:  score += 7.0

    if fcf is not None:
        if fcf > 0: score += 20.0
        if ocf is not None and ocf != 0 and fcf > ocf * 0.5: score += 10.0

    if om is not None:
        if om > p.margin_excellent: score += 20.0
        elif om > p.margin_good:    score += 12.0

    return clamp(score, 0, 100)


def _event_score(data: dict) -> float:
    days      = safe_float(data.get("days_to_earnings"))
    event_tag = data.get("event_tag", "NO_NEAR_CATALYST")
    if event_tag == "EARNINGS_NEAR" and days is not None and 0 <= days <= 7:
        return 15.0
    if event_tag == "EARNINGS_UPCOMING" and days is not None and 0 <= days <= 30:
        return 10.0
    if event_tag == "POST_EARNINGS":
        return 10.0
    return 50.0


def compute_scores(data: dict, mode: str) -> ScoreBreakdown:
    if mode not in MODE_WEIGHTS:
        mode = DEFAULT_MODE

    p   = get_sector_profile(data.get("sector", ""), data.get("industry", ""))
    rg  = safe_float(data.get("revenue_growth"), 0) or 0
    w   = MODE_WEIGHTS[mode]

    q = _quality_score(data, p)
    g = _growth_score(data, p)
    v = _valuation_score(data, p, rg)
    b = _balance_sheet_score(data, p)
    pf = _profitability_score(data, p)
    e = _event_score(data)

    total = (
        q  * w["quality_score"]         / 100.0
        + g  * w["growth_score"]        / 100.0
        + v  * w["valuation_score"]     / 100.0
        + b  * w["balance_sheet_score"] / 100.0
        + pf * w["profitability_score"] / 100.0
        + e  * w["event_score"]         / 100.0
    )
    core_fields = ["roe", "profit_margin", "revenue_growth", "earnings_growth", "trailing_pe",
                   "debt_to_equity", "current_ratio", "free_cash_flow", "roa", "operating_margin"]
    coverage = sum(data.get(field) is not None for field in core_fields) / len(core_fields)
    raw_total = clamp(total + p.stability_bonus * coverage, 0, 100)
    total = clamp(50 + (raw_total - 50) * coverage, 0, 100)

    if total >= 80:   quality = "A"
    elif total >= 65: quality = "B"
    elif total >= 50: quality = "C"
    else:             quality = "D"

    return ScoreBreakdown(
        quality_score=round(q, 1),
        growth_score=round(g, 1),
        valuation_score=round(v, 1),
        balance_sheet_score=round(b, 1),
        profitability_score=round(pf, 1),
        event_score=round(e, 1),
        total_score=round(total, 1),
        signal_quality=quality,
        mode_used=mode,
    )
