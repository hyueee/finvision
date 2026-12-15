"""
single_stock_analyzer.py — Deep single-stock options analysis pipeline.

Runs the full analysis stack for one ticker and returns a comprehensive dict.
Never emits trade signals. All output is research-oriented.
"""
from .data_sources import fetch_stock_data, fetch_market_context
from .option_chain import fetch_option_chain, chain_liquidity_summary, get_atm_options
from .stock_indicators import classify_trend, trend_explanation, atr_pct
from .options_liquidity import score_stock_liquidity, score_options_liquidity, score_spread_quality
from .volatility import score_iv, get_iv_label, get_expected_move, get_iv_environment_note
from .strategy_selector import rank_strategies, get_top_strategies, get_avoid_list
from .entry_pricing import build_entry_price_guide, build_strategy_setup
from .explanations import (
    explain_strategy, generate_single_stock_report,
    explain_opportunity_category,
)
from .opportunity_scanner import (
    score_trend, score_event, score_risk, classify_opportunity,
)
from .config import SCORE_WEIGHTS, RATING_EXCELLENT, RATING_GOOD, RATING_WATCHLIST
from .utils import safe_float, today_str

try:
    import pandas as pd
except ImportError:
    pd = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def default_summary() -> dict:
    """
    Return a chain_summary-shaped dict with zeros/defaults.
    Used when no option chain is available for a ticker.
    """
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
# Main analysis pipeline
# ---------------------------------------------------------------------------

def analyze_single_stock(ticker: str) -> dict:
    """
    Run the full options research analysis for a single ticker.

    Parameters
    ----------
    ticker : stock symbol (e.g. "AAPL")

    Returns
    -------
    Comprehensive analysis dict. Never raises — all errors are captured internally.
    All language is research-oriented with no trade signals.
    """
    result = {
        "ticker": ticker.upper(),
        "scan_date": today_str(),
        "error": None,
        # Stock fundamentals
        "company_name": None,
        "sector": None,
        "industry": None,
        "exchange": None,
        "current_price": None,
        "market_cap": None,
        "beta": None,
        "high_52w": None,
        "low_52w": None,
        "avg_volume": None,
        "sma_20": None,
        "sma_50": None,
        "sma_200": None,
        "rsi_14": None,
        "atr_14": None,
        "atr_pct": None,
        "return_5d_pct": None,
        "return_20d_pct": None,
        "return_60d_pct": None,
        "pct_vs_sma50": None,
        "pct_vs_sma200": None,
        # Trend
        "trend": None,
        "trend_explanation": None,
        # Option chain
        "chain_available": False,
        "chain_summary": None,
        "atm_call": None,
        "atm_put": None,
        "atm_call_entry_guide": None,
        "atm_put_entry_guide": None,
        "avg_iv": None,
        "iv_label": "UNKNOWN",
        "expected_move": None,
        "iv_environment_note": None,
        "best_expiry_dte": None,
        "iv_term_structure": [],
        # Greeks note
        "greeks_note": (
            "Delta, Gamma, Theta, Vega and Rho are not available from yfinance (free data). "
            "Consider upgrading to Polygon.io or Tradier for full Greeks data."
        ),
        # IV Rank note
        "iv_rank_note": (
            "IV Rank and IV Percentile are not available from free data source. "
            "Consider upgrading to Polygon or Tradier for accurate IV Rank."
        ),
        # Event
        "earnings_date": None,
        "days_to_earnings": None,
        "has_upcoming_earnings": False,
        # Scoring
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
        # Strategies
        "ranked_strategies": [],
        "top_strategies": [],
        "contract_setups": [],
        "avoid_strategies": [],
        "strategy_explanations": {},
        # Narrative
        "narrative": {},
        # Market context
        "market_context": {},
    }

    try:
        # 1. Stock data
        data = fetch_stock_data(ticker)
        result.update({k: data.get(k) for k in [
            "company_name", "sector", "industry", "exchange",
            "current_price", "market_cap", "beta",
            "high_52w", "low_52w", "avg_volume",
            "sma_20", "sma_50", "sma_200", "rsi_14", "atr_14",
            "return_5d_pct", "return_20d_pct", "return_60d_pct",
            "pct_vs_sma50", "pct_vs_sma200",
            "earnings_date", "days_to_earnings", "has_upcoming_earnings",
        ]})
        result["atr_pct"] = atr_pct(data)

        # 2. Market context
        market_context = fetch_market_context()
        result["market_context"] = market_context

        # 3. Option chain
        current_price = safe_float(data.get("current_price"), 0)
        chain_df = fetch_option_chain(ticker, current_price=current_price)
        chain_empty = chain_df is None or (pd is not None and chain_df.empty)

        if not chain_empty:
            result["chain_available"] = True
            chain_summary = chain_liquidity_summary(chain_df)
            atm = get_atm_options(chain_df, current_price)
        else:
            chain_summary = default_summary()
            atm = {}
            result["chain_available"] = False

        result["chain_summary"] = chain_summary
        result["atm_call"] = atm.get("atm_call")
        result["atm_put"] = atm.get("atm_put")
        result["atm_call_entry_guide"] = build_entry_price_guide(result["atm_call"])
        result["atm_put_entry_guide"] = build_entry_price_guide(result["atm_put"])
        avg_iv = atm.get("avg_iv")
        result["avg_iv"] = avg_iv
        result["best_expiry_dte"] = atm.get("best_expiry_dte")
        try:
            term = chain_df.groupby("dte")["impliedVolatility"].mean().reset_index()
            result["iv_term_structure"] = [
                {"dte": int(row["dte"]), "avg_iv": round(float(row["impliedVolatility"]), 4)}
                for _, row in term.iterrows() if row["impliedVolatility"] and row["impliedVolatility"] > 0
            ]
        except Exception:
            pass

        # 4. IV analysis
        result["iv_label"] = get_iv_label(avg_iv)
        result["expected_move"] = get_expected_move(
            current_price, avg_iv, atm.get("best_expiry_dte")
        )
        result["iv_environment_note"] = get_iv_environment_note(
            avg_iv, safe_float(market_context.get("vix_level"))
        )

        # 5. Trend
        trend = classify_trend(data)
        result["trend"] = trend
        result["trend_explanation"] = trend_explanation(trend, data)

        # 6. Event data
        event_data = {
            "has_upcoming_earnings": data.get("has_upcoming_earnings", False),
            "days_to_earnings": data.get("days_to_earnings"),
            "earnings_date": data.get("earnings_date"),
        }

        # 7. Scoring
        sl_score = score_stock_liquidity(data)
        ol_score = score_options_liquidity(chain_summary)
        sq_score = score_spread_quality(chain_summary)
        iv_s = score_iv(avg_iv)
        tr_score = score_trend(trend, data)
        ev_score = score_event(event_data)
        ri_score = score_risk(data, chain_summary, avg_iv)

        total_score = (
            sl_score  * SCORE_WEIGHTS["stock_liquidity_score"]   / 100 +
            ol_score  * SCORE_WEIGHTS["options_liquidity_score"]  / 100 +
            sq_score  * SCORE_WEIGHTS["spread_quality_score"]     / 100 +
            iv_s      * SCORE_WEIGHTS["iv_score"]                 / 100 +
            tr_score  * SCORE_WEIGHTS["trend_score"]              / 100 +
            ev_score  * SCORE_WEIGHTS["event_score"]              / 100 +
            ri_score  * SCORE_WEIGHTS["risk_score"]               / 100
        )

        result.update({
            "stock_liquidity_score": sl_score,
            "options_liquidity_score": ol_score,
            "spread_quality_score": sq_score,
            "iv_score": iv_s,
            "trend_score": tr_score,
            "event_score": ev_score,
            "risk_score": ri_score,
            "total_options_score": round(total_score, 1),
            "rating": _rating_label(total_score),
        })

        category = classify_opportunity(data, avg_iv, trend, chain_summary, event_data, total_score)
        result["category"] = category

        # 8. Strategy ranking
        ranked = rank_strategies(trend, avg_iv, chain_summary, event_data, market_context)
        top_3 = get_top_strategies(ranked, 3)
        avoid = get_avoid_list(ranked)

        result["ranked_strategies"] = ranked
        result["top_strategies"] = top_3
        result["contract_setups"] = [
            build_strategy_setup(
                chain_df, current_price, setup["strategy_name"],
                setup["total_strategy_score"], chain_summary.get("liquidity_score", 0),
            )
            for setup in top_3
        ]
        result["avoid_strategies"] = avoid

        # 9. Strategy explanations (for top 3 only)
        result["strategy_explanations"] = {
            s["strategy_name"]: explain_strategy(s["strategy_name"])
            for s in top_3
        }

        # 10. Narrative
        result["narrative"] = generate_single_stock_report(
            data=data,
            trend=trend,
            chain_summary=chain_summary,
            avg_iv=avg_iv,
            event_data=event_data,
            top_strategies=top_3,
            avoid_list=avoid,
            market_context=market_context,
        )

    except Exception as e:
        result["error"] = str(e)

    return result
