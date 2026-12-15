"""
opportunity_scanner.py — Universe scan for options research candidates.

Scans a list of tickers, scores each, classifies the opportunity type,
and returns a ranked DataFrame. Never emits trade signals.
"""
from .config import (
    MIN_PRICE, MIN_AVG_VOL, SCORE_WEIGHTS,
    TREND_BULLISH, TREND_BEARISH, TREND_NEUTRAL, TREND_RANGE, TREND_EXTENDED,
    IV_HIGH, IV_LOW, RATING_EXCELLENT, RATING_GOOD, RATING_WATCHLIST,
)
from .data_sources import fetch_stock_data
from .option_chain import fetch_option_chain, chain_liquidity_summary, get_atm_options
from .options_liquidity import score_stock_liquidity, score_options_liquidity, score_spread_quality
from .stock_indicators import classify_trend
from .volatility import score_iv, get_iv_label
from .strategy_selector import rank_strategies, get_top_strategies
from .entry_pricing import build_strategy_setup
from .explanations import generate_scanner_summary, explain_opportunity_category
from .utils import safe_float, today_str

try:
    import pandas as pd
except ImportError:
    pd = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def score_trend(trend: str, data: dict) -> float:
    """
    Assign a base score for the detected trend quality.

    More decisive trends score higher. Extended trends score low due to risk.
    """
    mapping = {
        TREND_BULLISH:  75.0,
        TREND_BEARISH:  75.0,
        TREND_NEUTRAL:  60.0,
        TREND_RANGE:    65.0,
        TREND_EXTENDED: 30.0,
    }
    return mapping.get(trend, 55.0)


def score_event(event_data: dict) -> float:
    """
    Score the event timing relative to options strategy suitability.

    Very near-term events (<7 days) are risky for most strategies.
    """
    days = safe_float(event_data.get("days_to_earnings"))
    if days is None:
        return 70.0
    if days > 30:
        return 80.0
    elif days >= 15:
        return 65.0
    elif days >= 7:
        return 50.0
    else:
        return 30.0   # < 7 days: near event = risk


def score_risk(data: dict, chain_summary: dict, avg_iv: float | None) -> float:
    """
    Composite risk score for a ticker. Higher = lower risk (more desirable).

    Uses independent risk inputs only. Spread and chain liquidity are scored in
    their own dimensions and are intentionally not deducted again here.
    """
    score = 80.0
    beta = safe_float(data.get("beta"))
    if beta is not None and beta > 2.0:
        score -= 20.0

    iv = safe_float(avg_iv)
    if iv is not None and iv > 0.70:
        score -= 15.0

    return max(0.0, min(100.0, score))


def classify_opportunity(
    data: dict,
    avg_iv: float | None,
    trend: str,
    chain_summary: dict,
    event_data: dict,
    total_score: float,
) -> str:
    """
    Assign an opportunity category string based on multiple signals.

    Returns one of the ALERT_CATEGORIES from config.
    """
    liq = safe_float(chain_summary.get("liquidity_score"), 0)
    days = safe_float(event_data.get("days_to_earnings"))
    iv = safe_float(avg_iv)
    near_event = days is not None and 0 <= days <= 7

    if liq < 30:
        return "AVOID_LOW_LIQUIDITY"
    if near_event:
        return "EVENT_IV_WATCH"
    if iv is not None and iv > IV_HIGH:
        return "HIGH_IV_PREMIUM_SELLING_WATCH"
    if iv is not None and iv < IV_LOW and trend in (TREND_BULLISH, TREND_BEARISH):
        return "LOW_IV_LONG_PREMIUM_WATCH"
    if trend in (TREND_BULLISH, TREND_BEARISH) and total_score >= 60:
        return "TRENDING_DIRECTIONAL_OPTIONS_WATCH"
    if trend in (TREND_NEUTRAL, TREND_RANGE):
        return "RANGE_BOUND_INCOME_WATCH"
    if liq >= 70:
        return "HIGH_LIQUIDITY_OPTIONS_WATCH"
    if total_score < 50:
        return "CAUTION_HIGH_RISK"
    return "HIGH_LIQUIDITY_OPTIONS_WATCH"


def _default_chain_summary() -> dict:
    return {
        "total_contracts": 0,
        "avg_volume": 0.0,
        "avg_oi": 0.0,
        "avg_spread_pct": 100.0,
        "pct_liquid": 0.0,
        "best_dte": None,
        "liquidity_score": 0.0,
    }


def _rating_label(score: float) -> str:
    if score >= RATING_EXCELLENT:
        return "EXCELLENT"
    elif score >= RATING_GOOD:
        return "GOOD"
    elif score >= RATING_WATCHLIST:
        return "WATCHLIST"
    else:
        return "AVOID"


# ---------------------------------------------------------------------------
# Main scanner
# ---------------------------------------------------------------------------

def scan_universe(tickers: list, progress_cb=None) -> "pd.DataFrame":
    """
    Scan a list of tickers for options research opportunities.

    Parameters
    ----------
    tickers     : list of ticker symbols
    progress_cb : optional callable(i, total, ticker) for progress updates

    Returns
    -------
    pd.DataFrame sorted by total_options_score descending.
    All output is research-oriented. No trade signals.
    """
    results = []
    total = len(tickers)

    # Deduplicate while preserving order
    seen = set()
    unique_tickers = []
    for t in tickers:
        if t.upper() not in seen:
            seen.add(t.upper())
            unique_tickers.append(t.upper())

    for i, ticker in enumerate(unique_tickers):
        if progress_cb:
            try:
                progress_cb(i, total, ticker)
            except Exception:
                pass

        row = {
            "ticker": ticker,
            "company_name": None,
            "sector": None,
            "price": None,
            "avg_volume": None,
            "market_cap": None,
            "trend": TREND_NEUTRAL,
            "iv_label": "UNKNOWN",
            "avg_iv": None,
            "days_to_earnings": None,
            "has_earnings": False,
            "total_contracts": 0,
            "liquidity_score": 0.0,
            "avg_spread_pct": None,
            "stock_liquidity_score": 0.0,
            "options_liquidity_score": 0.0,
            "spread_quality_score": 0.0,
            "iv_score": 40.0,
            "trend_score": 55.0,
            "event_score": 70.0,
            "risk_score": 80.0,
            "total_options_score": 0.0,
            "rating": "AVOID",
            "category": "CAUTION_HIGH_RISK",
            "top_strategy_1": None,
            "top_strategy_2": None,
            "top_strategy_3": None,
            "top_setup_1_action": None,
            "top_setup_1_strike": None,
            "top_setup_1_expiry": None,
            "top_setup_1_entry_start": None,
            "top_setup_1_entry_limit": None,
            "top_setup_1_price_type": None,
            "top_setup_1_score": None,
            "top_setup_1_message": None,
            "top_setup_2_action": None,
            "top_setup_2_strike": None,
            "top_setup_2_expiry": None,
            "top_setup_2_entry_start": None,
            "top_setup_2_entry_limit": None,
            "top_setup_2_price_type": None,
            "top_setup_2_score": None,
            "top_setup_2_message": None,
            "top_setup_3_action": None,
            "top_setup_3_strike": None,
            "top_setup_3_expiry": None,
            "top_setup_3_entry_start": None,
            "top_setup_3_entry_limit": None,
            "top_setup_3_price_type": None,
            "top_setup_3_score": None,
            "top_setup_3_message": None,
            "category_note": "",
            "beginner_summary": "",
            "scan_date": today_str(),
            "skipped": False,
            "skip_reason": "",
        }

        try:
            # 1. Fetch stock data
            data = fetch_stock_data(ticker)
            row["company_name"] = data.get("company_name")
            row["sector"] = data.get("sector")
            row["price"] = safe_float(data.get("current_price"))
            row["avg_volume"] = safe_float(data.get("avg_volume"))
            row["market_cap"] = safe_float(data.get("market_cap"))

            # 2. Pre-filters
            price = safe_float(data.get("current_price"), 0)
            avg_vol = safe_float(data.get("avg_volume"), 0)

            if price < MIN_PRICE:
                row["skipped"] = True
                row["skip_reason"] = f"Price ${price:.2f} below minimum ${MIN_PRICE}"
                row["category"] = "AVOID_LOW_LIQUIDITY"
                results.append(row)
                continue

            if avg_vol < MIN_AVG_VOL:
                row["skipped"] = True
                row["skip_reason"] = f"Avg volume {avg_vol:,.0f} below minimum {MIN_AVG_VOL:,}"
                row["category"] = "AVOID_LOW_LIQUIDITY"
                results.append(row)
                continue

            # 3. Option chain
            chain_df = fetch_option_chain(ticker, current_price=price)
            chain_empty = chain_df is None or (pd is not None and chain_df.empty)

            if chain_empty:
                row["category"] = "AVOID_LOW_LIQUIDITY"
                row["total_options_score"] = 0.0
                row["rating"] = "AVOID"
                row["beginner_summary"] = f"{ticker} has no qualifying option contracts — avoid for now."
                results.append(row)
                continue

            # 4. Chain summary
            chain_summary = chain_liquidity_summary(chain_df)

            # 5. ATM options
            atm = get_atm_options(chain_df, price)
            avg_iv = atm.get("avg_iv")

            # 6. Trend
            trend = classify_trend(data)

            # 7. Event data
            event_data = {
                "has_upcoming_earnings": data.get("has_upcoming_earnings", False),
                "days_to_earnings": data.get("days_to_earnings"),
                "earnings_date": data.get("earnings_date"),
            }

            # 8. Score dimensions
            sl_score = score_stock_liquidity(data)
            ol_score = score_options_liquidity(chain_summary)
            sq_score = score_spread_quality(chain_summary)
            iv_s = score_iv(avg_iv)
            tr_score = score_trend(trend, data)
            ev_score = score_event(event_data)
            ri_score = score_risk(data, chain_summary, avg_iv)

            # 9. Weighted total
            total_score = (
                sl_score  * SCORE_WEIGHTS["stock_liquidity_score"]   / 100 +
                ol_score  * SCORE_WEIGHTS["options_liquidity_score"]  / 100 +
                sq_score  * SCORE_WEIGHTS["spread_quality_score"]     / 100 +
                iv_s      * SCORE_WEIGHTS["iv_score"]                 / 100 +
                tr_score  * SCORE_WEIGHTS["trend_score"]              / 100 +
                ev_score  * SCORE_WEIGHTS["event_score"]              / 100 +
                ri_score  * SCORE_WEIGHTS["risk_score"]               / 100
            )

            # 10. Category and rating
            category = classify_opportunity(data, avg_iv, trend, chain_summary, event_data, total_score)
            rating = _rating_label(total_score)

            # 11. Top strategies
            ranked = rank_strategies(trend, avg_iv, chain_summary, event_data, {})
            top_3 = get_top_strategies(ranked, 3)
            top_names = [s["strategy_name"] for s in top_3]
            contract_setups = [
                build_strategy_setup(
                    chain_df, price, setup["strategy_name"],
                    setup["total_strategy_score"], chain_summary.get("liquidity_score", 0),
                )
                for setup in top_3
            ]

            # 12. Summaries
            scanner_summary = generate_scanner_summary(data, chain_summary, ranked, category)

            # Update row
            row.update({
                "trend": trend,
                "iv_label": get_iv_label(avg_iv),
                "avg_iv": avg_iv,
                "days_to_earnings": event_data.get("days_to_earnings"),
                "has_earnings": event_data.get("has_upcoming_earnings", False),
                "total_contracts": chain_summary.get("total_contracts", 0),
                "liquidity_score": chain_summary.get("liquidity_score", 0),
                "avg_spread_pct": chain_summary.get("avg_spread_pct"),
                "stock_liquidity_score": sl_score,
                "options_liquidity_score": ol_score,
                "spread_quality_score": sq_score,
                "iv_score": iv_s,
                "trend_score": tr_score,
                "event_score": ev_score,
                "risk_score": ri_score,
                "total_options_score": round(total_score, 1),
                "rating": rating,
                "category": category,
                "top_strategy_1": top_names[0] if len(top_names) > 0 else None,
                "top_strategy_2": top_names[1] if len(top_names) > 1 else None,
                "top_strategy_3": top_names[2] if len(top_names) > 2 else None,
                "category_note": explain_opportunity_category(category),
                "beginner_summary": scanner_summary.get("beginner_summary", ""),
            })
            for index, setup in enumerate(contract_setups, 1):
                primary_leg = next((leg for leg in setup.get("legs", []) if leg), {})
                row.update({
                    f"top_setup_{index}_action": setup.get("action"),
                    f"top_setup_{index}_strike": primary_leg.get("strike"),
                    f"top_setup_{index}_expiry": primary_leg.get("expiry"),
                    f"top_setup_{index}_entry_start": setup.get("entry_start"),
                    f"top_setup_{index}_entry_limit": setup.get("entry_limit"),
                    f"top_setup_{index}_price_type": setup.get("price_type"),
                    f"top_setup_{index}_score": setup.get("entry_score"),
                    f"top_setup_{index}_message": setup.get("message"),
                })

        except Exception as e:
            row["skip_reason"] = f"Error: {str(e)[:120]}"
            row["skipped"] = True

        results.append(row)

    if pd is None or not results:
        return results  # fallback: plain list

    df = pd.DataFrame(results)
    df = df.sort_values("total_options_score", ascending=False).reset_index(drop=True)
    return df
