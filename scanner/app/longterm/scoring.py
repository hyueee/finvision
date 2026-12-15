from app.longterm.config import MODE_WEIGHTS
from app.shared.utils import safe_float, normalize_score, signal_quality_label
from app.shared.sector_profiles import get_sector_profile, SectorProfile


def _avg(pts: list) -> float:
    return round(sum(pts) / len(pts), 1) if pts else 50.0


def compute_scores(data: dict, mode: str) -> dict:
    weights = MODE_WEIGHTS.get(mode, MODE_WEIGHTS["balanced_mode"])
    p = get_sector_profile(data.get("sector", ""), data.get("industry", ""))

    # ── Valuation ────────────────────────────────────────────────────────────
    val_pts = []

    trailing_pe = safe_float(data.get("trailing_pe"), None)
    forward_pe  = safe_float(data.get("forward_pe"), None)
    if trailing_pe and trailing_pe > 0 and not p.skip_pe:
        if trailing_pe < p.pe_cheap:     val_pts.append(90.0)
        elif trailing_pe < p.pe_fair:    val_pts.append(70.0)
        elif trailing_pe < p.pe_expensive: val_pts.append(45.0)
        else:                             val_pts.append(20.0)
    if forward_pe and forward_pe > 0 and not p.skip_pe:
        if forward_pe < p.pe_cheap:     val_pts.append(90.0)
        elif forward_pe < p.pe_fair:    val_pts.append(70.0)
        elif forward_pe < p.pe_expensive: val_pts.append(45.0)
        else:                             val_pts.append(20.0)

    pb = safe_float(data.get("price_to_book"), None)
    if pb and pb > 0:
        if p.pb_primary:
            # Banks: P/B is the primary metric
            if pb < p.pb_cheap:     val_pts.append(95.0)
            elif pb < p.pb_fair:    val_pts.append(70.0)
            elif pb < p.pb_expensive: val_pts.append(40.0)
            else:                   val_pts.append(15.0)
        elif pb < p.skip_pb_if_above:
            if pb < 2:    val_pts.append(90.0)
            elif pb < 5:  val_pts.append(65.0)
            elif pb < 15: val_pts.append(40.0)
            else:         val_pts.append(20.0)

    ps = safe_float(data.get("price_to_sales"), None)
    if ps and ps > 0:
        if ps < p.ps_cheap:     val_pts.append(85.0)
        elif ps < p.ps_fair:    val_pts.append(65.0)
        elif ps < p.ps_expensive: val_pts.append(40.0)
        else:                   val_pts.append(20.0)

    peg = safe_float(data.get("peg_ratio"), None)
    if peg and 0 < peg < 10:
        val_pts.append(normalize_score(-peg, -4, 0))

    ev = safe_float(data.get("ev_to_ebitda"), None)
    if ev and 0 < ev < 100:
        if ev < p.ev_cheap:     val_pts.append(85.0)
        elif ev < p.ev_fair:    val_pts.append(65.0)
        elif ev < p.ev_expensive: val_pts.append(45.0)
        else:                   val_pts.append(20.0)

    vs = _avg(val_pts) if val_pts else 50.0

    # ── Quality ──────────────────────────────────────────────────────────────
    q_pts = []
    gm = safe_float(data.get("gross_margin"), None)
    if gm is not None and not p.skip_gross_margin:
        q_pts.append(normalize_score(gm, 0, 80))
    om = safe_float(data.get("operating_margin"), None)
    if om is not None:
        q_pts.append(normalize_score(om, -10, p.margin_excellent * 1.5))
    pm = safe_float(data.get("profit_margin"), None)
    if pm is not None and not p.skip_profit_margin:
        q_pts.append(normalize_score(pm, -10, p.margin_excellent * 1.5))
    roe = safe_float(data.get("roe"), None)
    if roe is not None:
        if roe > p.roe_excellent: q_pts.append(95.0)
        elif roe > p.roe_good:    q_pts.append(75.0)
        elif roe > p.roe_fair:    q_pts.append(55.0)
        elif roe > 0:             q_pts.append(35.0)
        else:                     q_pts.append(15.0)
    roa = safe_float(data.get("roa"), None)
    if roa is not None:
        q_pts.append(normalize_score(roa, -5, 25))
    qs = _avg(q_pts) if q_pts else 50.0

    # ── Growth ───────────────────────────────────────────────────────────────
    def _pct(key):
        v = safe_float(data.get(key), None)
        if v is None: return None
        return v * 100 if abs(v) <= 5 else v

    rg = _pct("revenue_growth")
    eg = _pct("earnings_growth")
    g_pts = []
    if rg is not None:
        if rg > p.growth_excellent: g_pts.append(90.0)
        elif rg > p.growth_good:    g_pts.append(75.0)
        elif rg > p.growth_fair:    g_pts.append(60.0)
        elif rg > p.growth_stagnant: g_pts.append(45.0)
        else:                        g_pts.append(20.0)
    if eg is not None:
        if eg > p.growth_excellent: g_pts.append(90.0)
        elif eg > p.growth_good:    g_pts.append(75.0)
        elif eg > p.growth_fair:    g_pts.append(55.0)
        elif eg > p.growth_stagnant: g_pts.append(35.0)
        else:                        g_pts.append(20.0)
    # Price performance is deliberately excluded from fundamental growth.
    gs = _avg(g_pts) if g_pts else 50.0
    # Sector multipliers adjust distance from neutral instead of changing the scale.
    gs = round(min(100, max(0, 50 + (gs - 50) * p.growth_weight_mult)), 1)

    # ── Balance Sheet ─────────────────────────────────────────────────────────
    b_pts = []
    de   = safe_float(data.get("debt_to_equity"), None)
    fcf  = safe_float(data.get("free_cash_flow"), None)
    cash = safe_float(data.get("total_cash"), None)
    debt = safe_float(data.get("total_debt"), None)
    cr   = safe_float(data.get("current_ratio"), None)

    if p.skip_de:
        # Banks/REITs: skip D/E — use FCF and cash instead
        if fcf and fcf > 0:      b_pts.append(85.0)
        if cash and cash > 0:    b_pts.append(75.0)
    elif de is not None and de >= 0:
        # yfinance D/E is in % units; use sector-specific thresholds
        if de < p.de_conservative:  b_pts.append(90.0)
        elif de < p.de_moderate:    b_pts.append(70.0)
        elif de < p.de_elevated:    b_pts.append(45.0)
        else:                        b_pts.append(20.0)

    if not p.skip_current_ratio and cr and cr > 0:
        if cr > p.cr_strong: b_pts.append(85.0)
        elif cr > p.cr_good: b_pts.append(65.0)
        elif cr > p.cr_ok:   b_pts.append(45.0)
        else:                b_pts.append(20.0)

    if cash is not None and debt is not None:
        if cash > 0 and debt > 0:
            r = cash / debt
            b_pts.append(85.0 if r > 1 else 65.0 if r > 0.5 else 40.0)
        elif cash is not None and cash > 0:
            b_pts.append(90.0)

    if fcf is not None:
        b_pts.append(75.0 if fcf > 0 else 25.0)

    bs = _avg(b_pts) if b_pts else 50.0

    # ── Shareholder Return ────────────────────────────────────────────────────
    dy     = safe_float(data.get("dividend_yield"), None)
    payout = safe_float(data.get("payout_ratio"), None)
    sr_pts = []
    if dy is not None and dy > 0:
        max_payout = p.payout_reit_max if "reit" in (data.get("sector") or "").lower() else p.payout_ratio_max
        if dy >= p.dividend_yield_great and (payout is None or payout <= max_payout):
            sr_pts.append(90.0)
        elif dy >= p.dividend_yield_good:
            sr_pts.append(70.0)
        elif dy >= 1.0:
            sr_pts.append(50.0)
        else:
            sr_pts.append(25.0)
        # Dividend-paying sectors get more credit
        if p.dividend_expected:
            sr_pts[-1] = min(sr_pts[-1] + 10, 100)
    elif dy is not None:
        sr_pts.append(25.0)  # no dividend — lower shareholder return score
    srs = _avg(sr_pts) if sr_pts else 50.0

    # ── Event ─────────────────────────────────────────────────────────────────
    # Long-term investors care less about short-term earnings gaps, but still want to
    # know what's coming. Clean window = mild positive. Very near = reduce conviction.
    evs = 65.0  # no upcoming earnings — clean window, no binary risk
    if data.get("has_upcoming_earnings"):
        d = safe_float(data.get("days_to_earnings", 21))
        if d <= 1:    evs = 15.0   # earnings tomorrow — avoid new entry
        elif d <= 3:  evs = 25.0   # this week — very high risk
        elif d <= 7:  evs = 35.0   # within a week — high risk
        elif d <= 14: evs = 50.0   # two weeks — manageable
        elif d <= 30: evs = 60.0   # within month — upcoming event
        else:         evs = 65.0   # far enough — treat as clean

    # ── Total ─────────────────────────────────────────────────────────────────
    w_total = sum(weights.values()) or 100
    total = (
        vs  * weights["valuation_score"]
        + qs * weights["quality_score"]
        + gs * weights["growth_score"]
        + bs * weights["balance_sheet_score"]
        + srs* weights["shareholder_return_score"]
        + evs* weights["event_score"]
    ) / w_total

    completeness_fields = [
        "trailing_pe", "price_to_book", "price_to_sales", "revenue_growth",
        "earnings_growth", "profit_margin", "roe", "free_cash_flow",
        "debt_to_equity", "current_ratio", "total_cash", "total_debt",
    ]
    available = sum(data.get(field) is not None for field in completeness_fields)
    completeness = available / len(completeness_fields)
    # Shrink low-information results toward neutral and scale sector bonuses by evidence coverage.
    total = 50 + (total - 50) * completeness + p.stability_bonus * completeness
    total = round(min(max(total, 0), 100), 1)

    return {
        "valuation_score": vs, "quality_score": qs, "growth_score": gs,
        "balance_sheet_score": bs, "shareholder_return_score": srs,
        "event_score": evs, "total_score": total,
        "signal_quality": signal_quality_label(total),
        "sector_profile": p.name,
        "data_completeness_pct": round(completeness * 100, 1),
        "data_confidence_label": "HIGH" if completeness >= .8 else "MEDIUM" if completeness >= .55 else "LOW",
    }
