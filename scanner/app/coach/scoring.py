from __future__ import annotations
from app.coach.models import ScoreBreakdown
from app.coach.config import SCORE_WEIGHTS, RATING_LABELS
from app.coach.utils import safe_float, clamp
from app.shared.sector_profiles import get_sector_profile, SectorProfile


def _score_business_quality(d: dict, p: SectorProfile) -> float:
    s = 0.0
    roe = safe_float(d.get("roe"), 0)
    pm  = safe_float(d.get("profit_margin"), 0)
    fcf = safe_float(d.get("free_cash_flow"), 0)

    # Sector-adjusted ROE thresholds
    if roe > p.roe_excellent: s += 35
    elif roe > p.roe_good:    s += 25
    elif roe > p.roe_fair:    s += 15
    elif roe > 0:             s += 8

    # Sector-adjusted margin thresholds
    if not p.skip_profit_margin:
        if pm > p.margin_excellent: s += 30
        elif pm > p.margin_good:    s += 20
        elif pm > p.margin_fair:    s += 12
        elif pm > 0:                s += 6

    s += 20 if fcf and fcf > 0 else 0

    # Stable sectors (banks, utilities, REITs) get a consistency credit
    if p.stability_bonus > 0:
        s += min(p.stability_bonus * 1.5, 15)

    return clamp(s, 0, 100)


def _score_growth(d: dict, p: SectorProfile) -> float:
    s = 0.0
    rg  = safe_float(d.get("revenue_growth"), 0)
    eg  = safe_float(d.get("earnings_growth"), 0)

    # Sector-adjusted growth thresholds
    if rg > p.growth_excellent: s += 40
    elif rg > p.growth_good:    s += 30
    elif rg > p.growth_fair:    s += 18
    elif rg > p.growth_stagnant: s += 8

    if eg > p.growth_excellent: s += 35
    elif eg > p.growth_good:    s += 25
    elif eg > p.growth_fair:    s += 15
    elif eg > p.growth_stagnant: s += 7

    return clamp(s * p.growth_weight_mult, 0, 100)


def _score_valuation(d: dict, p: SectorProfile) -> float:
    s = 0.0
    pe  = safe_float(d.get("trailing_pe"))
    fpe = safe_float(d.get("forward_pe"))
    peg = safe_float(d.get("peg_ratio"))
    pb  = safe_float(d.get("price_to_book"))
    ps  = safe_float(d.get("price_to_sales"))

    # PE — sector-specific thresholds
    if pe is None:
        s += 15  # neutral when unavailable
    elif not p.skip_pe and pe > 0:
        if pe < p.pe_cheap:     s += 35
        elif pe < p.pe_fair:    s += 22
        elif pe < p.pe_expensive: s += 12
        elif pe < p.pe_expensive * 1.5: s += 5

    if fpe is not None and not p.skip_pe and fpe > 0:
        if fpe < p.pe_cheap:     s += 25
        elif fpe < p.pe_fair:    s += 16
        elif fpe < p.pe_expensive: s += 8

    # P/B — primary for banks
    if pb is not None and pb > 0:
        if p.pb_primary:
            if pb < p.pb_cheap:     s += 35
            elif pb < p.pb_fair:    s += 20
            elif pb < p.pb_expensive: s += 8
        elif pb <= p.skip_pb_if_above:
            if pb < p.pb_cheap:    s += 12
            elif pb < p.pb_fair:   s += 7

    # P/S — primary for SaaS
    if ps is not None and ps > 0:
        ps_weight = 18 if p.ps_primary else 7
        if ps < p.ps_cheap:     s += ps_weight
        elif ps < p.ps_fair:    s += int(ps_weight * 0.5)

    if peg is not None and peg > 0:
        if peg < 1:    s += 25
        elif peg < 1.5: s += 18
        elif peg < 2:   s += 10

    return clamp(s, 0, 100)


def _score_financial_strength(d: dict, p: SectorProfile) -> float:
    s = 0.0
    de   = safe_float(d.get("debt_to_equity"))
    cr   = safe_float(d.get("current_ratio"))
    cash = safe_float(d.get("total_cash"))
    debt = safe_float(d.get("total_debt"))
    fcf  = safe_float(d.get("free_cash_flow"))

    if p.skip_de:
        # Banks/REITs: yfinance FCF/CR unreliable for financials.
        # Use neutral base — quality_score (ROE) carries the primary signal.
        s += 50  # neutral base for missing-data financial sector
        if fcf and fcf > 0:         s += 20
        elif fcf is None:           s += 8   # data absent — don't penalise
        if cash and cash > 0:       s += 10
    else:
        # D/E in yfinance percentage units; sector-specific thresholds
        if de is not None:
            if de < p.de_conservative:  s += 40
            elif de < p.de_moderate:    s += 28
            elif de < p.de_elevated:    s += 18
            elif de < p.de_high:        s += 8

    if not p.skip_current_ratio:
        if cr is not None:
            if cr > p.cr_strong:  s += 30
            elif cr > p.cr_good:  s += 22
            elif cr > p.cr_ok:    s += 14
            elif cr > 0:          s += 5
    else:
        s += 10  # neutral credit when metric not applicable

    if cash is not None and debt is not None and cash > debt: s += 20
    if fcf and fcf > 0:              s += 10

    return clamp(s, 0, 100)


def _score_profitability(d: dict, p: SectorProfile) -> float:
    s = 0.0
    gm  = safe_float(d.get("gross_margin"), 0)
    roa = safe_float(d.get("roa"), 0)
    om  = safe_float(d.get("operating_margin"), 0)

    if not p.skip_gross_margin:
        if gm > p.gross_margin_excellent: s += 30
        elif gm > p.gross_margin_good:    s += 20
        elif gm > p.gross_margin_fair:    s += 12
        elif gm > 0:                      s += 6

    if roa > 15:   s += 30
    elif roa > 10: s += 22
    elif roa > 5:  s += 14
    elif roa > 0:  s += 7

    if om > p.margin_excellent: s += 25
    elif om > p.margin_good:    s += 17
    elif om > p.margin_fair:    s += 10
    elif om > 0:                s += 5

    return clamp(s, 0, 100)


def _score_event_risk(d: dict) -> float:
    days = safe_float(d.get("days_to_earnings"))
    if days is None: return 50.0
    if days <= 7:    return 20.0
    if days <= 30:   return 15.0
    return 50.0


def compute_scores(data: dict) -> ScoreBreakdown:
    p  = get_sector_profile(data.get("sector", ""), data.get("industry", ""))
    bq = _score_business_quality(data, p)
    gr = _score_growth(data, p)
    va = _score_valuation(data, p)
    fs = _score_financial_strength(data, p)
    pr = _score_profitability(data, p)
    ev = _score_event_risk(data)

    w = SCORE_WEIGHTS
    total = (
        bq * w["business_quality_score"] / 100 +
        gr * w["growth_score"]           / 100 +
        va * w["valuation_score"]         / 100 +
        fs * w["financial_strength_score"]/ 100 +
        pr * w["profitability_score"]     / 100 +
        ev * w["event_risk_score"]        / 100
    )
    total = clamp(total + p.stability_bonus, 0, 100)

    if total >= 80:   quality = "A"
    elif total >= 65: quality = "B"
    elif total >= 50: quality = "C"
    else:             quality = "D"

    return ScoreBreakdown(
        business_quality_score=round(bq, 1),
        growth_score=round(gr, 1),
        valuation_score=round(va, 1),
        financial_strength_score=round(fs, 1),
        profitability_score=round(pr, 1),
        event_risk_score=round(ev, 1),
        total_score=round(total, 1),
        signal_quality=quality,
        rating_label=RATING_LABELS.get(quality, ""),
    )
