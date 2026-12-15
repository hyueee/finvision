"""
explanations.py — Plain-English explanations for strategies, categories, and narratives.

No trade instructions. No "buy now" or "sell now". All output is research-oriented.
Approved phrases: "worth studying", "potential setup", "strategy to study",
"risk is high", "avoid for now".
"""
from .config import (
    TREND_BULLISH, TREND_BEARISH, TREND_NEUTRAL, TREND_RANGE, TREND_EXTENDED,
    IV_HIGH, IV_LOW, IV_NORMAL_LOW, IV_NORMAL_HIGH,
    RATING_EXCELLENT, RATING_GOOD, RATING_WATCHLIST,
)
from .utils import safe_float, fmt_pct, fmt_num


# ---------------------------------------------------------------------------
# Strategy explanations
# ---------------------------------------------------------------------------

_STRATEGY_DETAILS = {
    "Long Call": {
        "what_it_is": (
            "A bullish strategy where you pay a premium to have the right — but not the obligation — "
            "to buy 100 shares at the strike price before expiry. "
            "Profit potential is theoretically unlimited; maximum loss is the premium paid."
        ),
        "when_to_study": (
            "When you believe the stock may rise significantly before expiry "
            "and IV is not too expensive."
        ),
        "max_risk": "Limited to the premium paid upfront.",
        "beginner_note": (
            "Straightforward to understand, but theta decay (time value eroding daily) "
            "works against you if the stock does not move."
        ),
    },
    "Long Put": {
        "what_it_is": (
            "A bearish strategy where you pay a premium for the right — but not the obligation — "
            "to sell 100 shares at the strike price before expiry. "
            "Maximum loss is the premium paid."
        ),
        "when_to_study": (
            "When you believe the stock may fall significantly before expiry "
            "and IV is not too expensive."
        ),
        "max_risk": "Limited to the premium paid upfront.",
        "beginner_note": (
            "Similar structure to a Long Call but in the opposite direction. "
            "Be aware that stocks tend to recover — put timing is critical."
        ),
    },
    "Bull Call Debit Spread": {
        "what_it_is": (
            "A bullish strategy with limited risk and limited reward. "
            "You buy a call at a lower strike and simultaneously sell a call at a higher strike, "
            "reducing the net cost compared to a standalone long call."
        ),
        "when_to_study": (
            "When you believe the stock may rise moderately to a specific target level "
            "and you want to reduce premium cost."
        ),
        "max_risk": "Limited to the net premium paid.",
        "beginner_note": (
            "This is one of the most beginner-friendly bullish strategies because risk is capped "
            "and cost is lower than a plain long call."
        ),
    },
    "Bear Put Debit Spread": {
        "what_it_is": (
            "A bearish strategy with defined risk. "
            "You buy a put at a higher strike and sell a put at a lower strike, "
            "reducing your net cost compared to a standalone long put."
        ),
        "when_to_study": (
            "When you believe the stock may fall moderately to a specific level "
            "and you want to limit the cost of the position."
        ),
        "max_risk": "Limited to the net premium paid.",
        "beginner_note": (
            "A beginner-friendly bearish option. Risk is defined, cost is lower than a plain long put."
        ),
    },
    "Bull Put Credit Spread": {
        "what_it_is": (
            "A bullish income strategy. You sell a put at a higher strike and buy a put "
            "at a lower strike, collecting a net credit. "
            "You keep the credit if the stock stays above your sold strike at expiry."
        ),
        "when_to_study": (
            "When you believe the stock will hold above a support level "
            "and you want to collect premium with defined risk."
        ),
        "max_risk": "Difference between strikes minus the credit received.",
        "beginner_note": (
            "A solid intermediate strategy. Risk is capped, and you collect premium upfront. "
            "Requires understanding of credit mechanics."
        ),
    },
    "Bear Call Credit Spread": {
        "what_it_is": (
            "A bearish income strategy. You sell a call at a lower strike and buy a call "
            "at a higher strike, collecting a net credit. "
            "You keep the credit if the stock stays below your sold strike at expiry."
        ),
        "when_to_study": (
            "When you believe the stock will stay below a resistance level "
            "and you want to collect premium with defined risk."
        ),
        "max_risk": "Difference between strikes minus the credit received.",
        "beginner_note": (
            "Mirror of the Bull Put Credit Spread but for a bearish or neutral view. "
            "Risk is defined upfront."
        ),
    },
    "Iron Condor": {
        "what_it_is": (
            "A neutral strategy that combines a Bull Put Credit Spread and a Bear Call Credit Spread. "
            "You collect premium from both sides and profit when the stock stays within a range. "
            "All four legs have defined risk."
        ),
        "when_to_study": (
            "When you believe the stock will not move much in either direction before expiry "
            "and IV is elevated enough to make the credit worthwhile."
        ),
        "max_risk": (
            "Defined — the difference between the strikes on either side, minus the total credit received."
        ),
        "beginner_note": (
            "This is a multi-leg strategy that requires experience to set up and manage. "
            "Suitable once you are comfortable with credit spreads individually."
        ),
    },
    "Iron Butterfly": {
        "what_it_is": (
            "Similar to an Iron Condor but with the short strikes at the same ATM strike. "
            "Collects more premium but requires the stock to stay closer to the current price."
        ),
        "when_to_study": (
            "When you believe the stock will be pinned near current price at expiry "
            "and IV is high enough to justify the tighter range."
        ),
        "max_risk": "Defined — strike width minus total credit received.",
        "beginner_note": (
            "A tighter, higher-premium version of the Iron Condor. "
            "More sensitive to price movement — requires experience to manage."
        ),
    },
    "Calendar Spread": {
        "what_it_is": (
            "A time-decay strategy. You sell a near-term option and buy a longer-dated option "
            "at the same strike. You profit if the stock stays near the strike while the "
            "near-term option decays faster."
        ),
        "when_to_study": (
            "When you expect the stock to be relatively stable in the near term "
            "and IV of the near-term option is higher than the far-term option."
        ),
        "max_risk": "Limited to the net debit paid.",
        "beginner_note": (
            "A more advanced strategy. The profit/loss depends on the change in IV across "
            "different expiries, which adds complexity."
        ),
    },
    "Long Straddle": {
        "what_it_is": (
            "A volatility strategy. You buy both a call and a put at the same strike and expiry. "
            "You profit if the stock makes a large move in either direction. "
            "You lose if the stock barely moves."
        ),
        "when_to_study": (
            "When you expect a large price swing — such as around earnings — "
            "and implied volatility is not already too expensive."
        ),
        "max_risk": "Limited to the total premium paid for both the call and the put.",
        "beginner_note": (
            "Easy to understand in concept, but expensive when IV is high. "
            "The stock must move enough to cover both premiums."
        ),
    },
    "Long Strangle": {
        "what_it_is": (
            "Similar to a Long Straddle but using out-of-the-money strikes for both the call and put. "
            "Cheaper to enter than a straddle, but requires a larger move to profit."
        ),
        "when_to_study": (
            "When you expect a large move and want a cheaper alternative to a straddle. "
            "Best when IV is not already elevated."
        ),
        "max_risk": "Limited to the combined premium paid.",
        "beginner_note": (
            "Requires a bigger move than a straddle to profit. "
            "Avoid when IV is already high — you may be overpaying for the expected move."
        ),
    },
}


def explain_strategy(strategy_name: str) -> dict:
    """
    Return a plain-English explanation dict for a given strategy.

    Keys: what_it_is, when_to_study, max_risk, beginner_note.
    Returns a generic fallback if strategy is not found.
    """
    return _STRATEGY_DETAILS.get(
        strategy_name,
        {
            "what_it_is": f"{strategy_name} — detailed explanation not available.",
            "when_to_study": "When the risk/reward profile fits your thesis.",
            "max_risk": "Refer to a broker's options education resource for this strategy.",
            "beginner_note": "Always paper-trade new strategies before using real capital.",
        },
    )


# ---------------------------------------------------------------------------
# Category explanations
# ---------------------------------------------------------------------------

_CATEGORY_NOTES = {
    "HIGH_IV_PREMIUM_SELLING_WATCH": (
        "Options premium is elevated for this ticker. "
        "Premium-selling strategies such as credit spreads or iron condors may be worth studying "
        "as a way to collect higher credit — though the risk driving that IV should not be ignored."
    ),
    "LOW_IV_LONG_PREMIUM_WATCH": (
        "Options premium is relatively cheap for this ticker. "
        "Debit strategies such as long calls, long puts, or debit spreads may cost less than usual, "
        "making them worth studying if you have a directional thesis."
    ),
    "TRENDING_DIRECTIONAL_OPTIONS_WATCH": (
        "The stock shows a clear directional trend. "
        "Directional options strategies may be worth studying to participate with defined risk."
    ),
    "RANGE_BOUND_INCOME_WATCH": (
        "The stock appears to be in a consolidation phase. "
        "Income strategies that profit from the stock staying within a range — "
        "such as iron condors or credit spreads — may be worth studying."
    ),
    "EVENT_IV_WATCH": (
        "An earnings event or catalyst is approaching. "
        "Options premium typically rises before events and collapses after. "
        "This creates specific setups worth studying — both volatility plays and defined-risk strategies."
    ),
    "HIGH_LIQUIDITY_OPTIONS_WATCH": (
        "The option chain for this ticker has good liquidity. "
        "Tighter spreads and more contract availability make this a lower-friction environment "
        "for studying various strategy types."
    ),
    "AVOID_LOW_LIQUIDITY": (
        "The option chain is too illiquid for practical study at this time. "
        "Wide spreads and low volume make entry and exit costly. Avoid for now."
    ),
    "CAUTION_HIGH_RISK": (
        "Multiple risk factors are present for this ticker. "
        "Risk is high — treat any setup here with extra caution and keep sizing very small "
        "if you choose to study it further."
    ),
}


def explain_opportunity_category(category: str) -> str:
    """Return one plain-English sentence per opportunity category."""
    return _CATEGORY_NOTES.get(
        category,
        "No category explanation available for this classification.",
    )


# ---------------------------------------------------------------------------
# Scanner summary
# ---------------------------------------------------------------------------

def generate_scanner_summary(
    data: dict,
    chain_summary: dict,
    ranked_strategies: list,
    category: str,
) -> dict:
    """
    Generate a scanner-level summary for a single candidate.

    Returns dict with: why_suitable_for_options, best_strategy_family_to_study,
    what_to_check_first, main_risks, beginner_summary.
    """
    ticker = data.get("ticker", "This ticker")
    avg_vol = safe_float(chain_summary.get("avg_volume"), 0)
    liq_score = safe_float(chain_summary.get("liquidity_score"), 0)
    pct_liquid = safe_float(chain_summary.get("pct_liquid"), 0)

    top_strats = [s for s in ranked_strategies if not s.get("should_avoid") and s.get("total_strategy_score", 0) >= 50]
    top_name = top_strats[0]["strategy_name"] if top_strats else "none identified"

    # Determine strategy family
    from .config import (
        TREND_BULLISH, TREND_BEARISH, TREND_NEUTRAL, TREND_RANGE,
    )
    from .strategy_selector import _CREDIT_STRATEGIES, _DEBIT_STRATEGIES, _MULTI_LEG

    if top_name in _CREDIT_STRATEGIES:
        family = "Credit spreads and premium-selling strategies"
    elif top_name in _DEBIT_STRATEGIES:
        family = "Defined-risk debit spreads"
    elif top_name in ("Long Straddle", "Long Strangle"):
        family = "Volatility / event-driven strategies"
    elif top_name in ("Long Call", "Long Put"):
        family = "Directional long premium"
    elif top_name in _MULTI_LEG:
        family = "Multi-leg neutral strategies"
    else:
        family = "Mixed — review ranked strategy list"

    # Why suitable
    why = (
        f"{ticker} meets basic liquidity thresholds with an average option volume of "
        f"{avg_vol:.0f} contracts and a chain liquidity score of {liq_score:.0f}/100. "
        f"About {pct_liquid:.0f}% of tracked contracts have tight bid-ask spreads, "
        "making this a reasonable environment to study options strategies. "
        f"The current category is: {category.replace('_', ' ').title()}."
    )

    # What to check first
    what_to_check = (
        "- Confirm the bid-ask spread on your target strike is narrow (ideally under 5%).\n"
        "- Review the days to expiry you are considering and whether it matches your thesis.\n"
        "- Check whether an earnings event is approaching — this changes the risk profile.\n"
        "- Verify your position size matches your defined maximum loss for this study."
    )

    # Main risks
    risks = (
        "- IV crush risk: if IV drops suddenly, long premium positions lose value quickly.\n"
        "- Earnings gap risk: unexpected news can gap the stock beyond any spread width.\n"
        "- Liquidity risk: check that your specific strike has real volume before treating it as accessible."
    )

    # Beginner summary
    if category == "AVOID_LOW_LIQUIDITY":
        beginner_line = f"{ticker} is not worth studying for options at this time due to low liquidity — avoid for now."
    elif liq_score >= 70:
        beginner_line = (
            f"{ticker} has good option chain liquidity and may be worth studying "
            f"for {family.lower()} strategies."
        )
    else:
        beginner_line = (
            f"{ticker} shows a potential setup worth studying, but verify liquidity "
            "before committing to any position."
        )

    return {
        "why_suitable_for_options": why,
        "best_strategy_family_to_study": family,
        "what_to_check_first": what_to_check,
        "main_risks": risks,
        "beginner_summary": beginner_line,
    }


# ---------------------------------------------------------------------------
# Single-stock report
# ---------------------------------------------------------------------------

def generate_single_stock_report(
    data: dict,
    trend: str,
    chain_summary: dict,
    avg_iv: float,
    event_data: dict,
    top_strategies: list,
    avoid_list: list,
    market_context: dict,
) -> dict:
    """
    Generate a full narrative analysis for a single stock.

    All language is research-oriented. No trade signals.
    """
    ticker = data.get("ticker", "This stock")
    company = data.get("company_name") or ticker
    price = safe_float(data.get("current_price"))
    rsi = safe_float(data.get("rsi_14"))
    sma50 = safe_float(data.get("sma_50"))
    sma200 = safe_float(data.get("sma_200"))
    market_cap_fmt = data.get("market_cap")
    beta = safe_float(data.get("beta"))
    sector = data.get("sector") or "N/A"
    liq_score = safe_float(chain_summary.get("liquidity_score"), 0)
    avg_spread = safe_float(chain_summary.get("avg_spread_pct"), 0)
    total_contracts = safe_float(chain_summary.get("total_contracts"), 0)
    days_to_earnings = event_data.get("days_to_earnings")
    has_earnings = event_data.get("has_upcoming_earnings", False)
    earnings_date = event_data.get("earnings_date")
    vix = safe_float(market_context.get("vix_level"))
    market_regime = market_context.get("market_regime", "NEUTRAL")
    iv_pct = f"{avg_iv * 100:.1f}%" if avg_iv is not None else "N/A"

    # --- Trend summary ---
    trend_phrases = {
        TREND_BULLISH: (
            f"{company} is currently in an uptrend. "
            f"The stock is trading above both its 50-day (${fmt_num(sma50)}) and "
            f"200-day (${fmt_num(sma200)}) moving averages, with an RSI of {fmt_num(rsi, 0)}. "
            "This trend profile is worth studying for bullish directional setups, though no trend lasts forever."
        ),
        TREND_BEARISH: (
            f"{company} is in a downtrend. "
            f"The stock is trading below both its 50-day (${fmt_num(sma50)}) and "
            f"200-day (${fmt_num(sma200)}) moving averages, with an RSI of {fmt_num(rsi, 0)}. "
            "Bearish strategies may be worth studying, but downtrends can reverse sharply on news."
        ),
        TREND_RANGE: (
            f"{company} appears range-bound. "
            f"The stock is hovering near its 50-day moving average (${fmt_num(sma50)}) "
            f"with an RSI of {fmt_num(rsi, 0)} — neither overbought nor oversold. "
            "Neutral income strategies may be worth studying in this environment."
        ),
        TREND_EXTENDED: (
            f"{company} has run significantly above its 50-day moving average "
            f"with an RSI of {fmt_num(rsi, 0)}, suggesting the move may be stretched. "
            "Chasing this at current levels carries higher risk. "
            "Mean-reversion or cautious bearish setups may be worth watching."
        ),
        TREND_NEUTRAL: (
            f"{company} does not show a clear directional trend at this time. "
            f"Price is at ${fmt_num(price)} with mixed momentum signals (RSI: {fmt_num(rsi, 0)}). "
            "Wait for a clearer setup before committing to a directional study."
        ),
    }
    trend_summary = trend_phrases.get(trend, trend_phrases[TREND_NEUTRAL])

    # --- Volatility summary ---
    if avg_iv is None:
        vol_summary = (
            "Implied volatility data is not available for this ticker from the current data source. "
            "IV Rank and IV Percentile are also not available from free data. "
            "Consider upgrading to Polygon or Tradier for accurate IV metrics. "
            "Proceed with caution when sizing any position."
        )
    elif avg_iv > IV_HIGH:
        vol_summary = (
            f"Implied volatility for {company} is elevated at {iv_pct}. "
            "Premium is expensive — long premium strategies such as long calls or straddles "
            "require a larger move to break even, which raises the risk. "
            "Premium-selling strategies may collect more credit but carry the elevated risk that created the high IV."
        )
    elif avg_iv < IV_LOW:
        vol_summary = (
            f"Implied volatility for {company} is low at {iv_pct}, suggesting options are relatively cheap. "
            "Debit strategies and long premium positions cost less to enter than usual, "
            "but a real catalyst is still needed to generate a return."
        )
    else:
        vol_summary = (
            f"Implied volatility for {company} is in a normal range at {iv_pct}. "
            "Neither unusually expensive nor cheap — both debit and credit strategies are "
            "feasible to study depending on your directional thesis. "
            "IV Rank not available from free data source — consider Polygon or Tradier."
        )

    # --- Liquidity summary ---
    if liq_score >= 70:
        liq_summary = (
            f"The option chain for {company} shows good liquidity. "
            f"Liquidity score: {liq_score:.0f}/100 with {total_contracts:.0f} qualifying contracts "
            f"and an average spread of {avg_spread:.1f}%. "
            "This makes it a more practical environment to study strategy entry and exit mechanics."
        )
    elif liq_score >= 40:
        liq_summary = (
            f"The option chain for {company} has moderate liquidity "
            f"(score: {liq_score:.0f}/100, avg spread: {avg_spread:.1f}%). "
            "Verify that your specific target strike has enough volume before treating it as liquid."
        )
    else:
        liq_summary = (
            f"The option chain for {company} has limited liquidity "
            f"(score: {liq_score:.0f}/100). "
            "Wide spreads may make entry and exit costly. Avoid for now or study carefully before sizing."
        )

    # --- Event summary ---
    if has_earnings and days_to_earnings is not None:
        event_summary = (
            f"{company} has an earnings event in approximately {days_to_earnings} days "
            f"({earnings_date or 'date approximate'}). "
            "This creates a significant IV event risk — premium tends to rise into earnings "
            "and collapse sharply afterward. Factor this into any strategy timeline you study."
        )
    else:
        event_summary = (
            f"No near-term earnings event is currently flagged for {company}. "
            "This reduces event-driven IV risk for strategies in the near-term expiry window."
        )

    # --- Strategy recommendation ---
    if top_strategies:
        names = ", ".join(s["strategy_name"] for s in top_strategies)
        scores = ", ".join(f"{s['total_strategy_score']:.0f}/100" for s in top_strategies)
        strat_rec = (
            f"Based on the current trend ({trend}), volatility environment ({iv_pct} IV), "
            f"and chain liquidity ({liq_score:.0f}/100), the following strategies are worth studying: "
            f"{names} — with composite scores of {scores}. "
            "These are research candidates only. Verify strike, expiry, and spread before any further analysis. "
            "Risk is present in all options strategies."
        )
    else:
        strat_rec = (
            f"No strategies scored above the minimum threshold for {company} at this time. "
            "This may be due to low liquidity, unfavourable IV, or an unclear trend. Avoid for now."
        )

    # --- Avoid summary ---
    if avoid_list:
        avoid_names = ", ".join(s["strategy_name"] for s in avoid_list[:4])
        avoid_reasons = avoid_list[0].get("avoid_reason", "Score below minimum threshold.") if avoid_list else ""
        avoid_summary = (
            f"The following strategies are flagged to avoid for now: {avoid_names}. "
            f"Primary reason: {avoid_reasons} "
            "These may become worth studying again if conditions change — particularly IV level, "
            "liquidity, or the earnings calendar."
        )
    else:
        avoid_summary = (
            "No strategies are specifically flagged to avoid at this time. "
            "That said, always verify liquidity on your target strike independently."
        )

    # --- Overall summary ---
    regime_note = market_context.get("market_note", "")
    if liq_score >= 60 and top_strategies:
        overall = (
            f"{company} ({ticker}) shows characteristics that make it worth studying for options strategies. "
            f"The trend is classified as {trend}, IV is {iv_pct}, and chain liquidity is adequate. "
            f"The current market regime is {market_regime}. {regime_note} "
            "As with any options analysis, treat this as a research starting point — not a trade signal."
        )
    elif liq_score < 40:
        overall = (
            f"{company} ({ticker}) has insufficient option chain liquidity at this time. "
            "Avoid for now and revisit if volume and open interest improve. "
            f"Market regime: {market_regime}."
        )
    else:
        overall = (
            f"{company} ({ticker}) presents a mixed picture. "
            f"Trend is {trend}, IV is {iv_pct}, but liquidity or scoring did not meet the threshold for strong recommendations. "
            "This is a watchlist candidate — risk is higher than ideal. Study further before drawing conclusions."
        )

    return {
        "trend_summary": trend_summary,
        "volatility_summary": vol_summary,
        "liquidity_summary": liq_summary,
        "event_summary": event_summary,
        "strategy_recommendation": strat_rec,
        "avoid_summary": avoid_summary,
        "overall_summary": overall,
    }
