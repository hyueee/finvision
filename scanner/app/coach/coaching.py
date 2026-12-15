from __future__ import annotations
from app.coach.models import CoachingSection, ScoreBreakdown
from app.coach.utils import safe_float, fmt_pct, fmt_money, fmt_num, na_if_none


def generate_analogy(sector: str, industry: str, company_name: str) -> str:
    s = (sector or "").lower()
    i = (industry or "").lower()
    n = company_name or "This company"
    if "software" in i or "saas" in i:
        return f"Think of {n} as a digital tool subscription service — customers pay a recurring fee to use their software."
    if "semiconductor" in i or "chip" in i:
        return f"Think of {n} as a chip factory — it designs or manufactures the tiny processors that power phones, computers, and machines."
    if "internet" in i or "e-commerce" in i:
        return f"Think of {n} as a massive online marketplace — it connects buyers and sellers and earns from fees or advertising."
    if "bank" in i or "financial" in s:
        return f"Think of {n} as a bank — it collects deposits and earns by lending money at higher interest rates, or by charging fees."
    if "insurance" in i:
        return f"Think of {n} as an insurance company — it collects premiums from customers and invests that money, paying out claims when needed."
    if "pharma" in i or "biotechnology" in i:
        return f"Think of {n} as a medicine research company — it spends heavily on developing drugs, then earns from patents and sales."
    if "oil" in i or "gas" in i or "energy" in s:
        return f"Think of {n} as a fuel producer — its profits rise and fall with the price of oil or gas in global markets."
    if "retail" in i or "consumer" in s:
        return f"Think of {n} as a large chain of stores — it earns by buying products in bulk and selling them to everyday shoppers."
    if "real estate" in s or "reit" in i:
        return f"Think of {n} as a property owner — it earns regular rental income from tenants in its buildings."
    if "utility" in s:
        return f"Think of {n} as a utility provider — it delivers electricity, gas, or water and charges customers monthly."
    if "health" in s or "medical" in i:
        return f"Think of {n} as a healthcare services company — it earns by providing medical care, devices, or services."
    if "auto" in i:
        return f"Think of {n} as a car company — it designs and sells vehicles, earning from the sale price and financing."
    if "media" in i or "entertainment" in i:
        return f"Think of {n} as a content platform — it earns from subscriptions, ads, or licensing its shows and content."
    return f"Think of {n} as a business that earns by providing goods or services to its customers."


def explain_business(data: dict) -> CoachingSection:
    name = data.get("company_name") or data.get("long_name") or data.get("ticker", "This company")
    sector = data.get("sector", "")
    industry = data.get("industry", "")
    summary = data.get("long_business_summary", "")
    country = data.get("country", "")

    if summary and len(summary) > 60:
        sentences = summary.replace("\n", " ").split(". ")
        short = ". ".join(sentences[:2]).strip()
        if not short.endswith("."):
            short += "."
        explanation = (
            f"{name} is a {sector} company based in {country}. "
            f"In plain terms: {short}"
        )
    else:
        explanation = (
            f"{name} operates in the {sector} sector, specifically in {industry}. "
            f"Without more detail available, the best way to understand it is to look up "
            f"what product or service it sells and who its main customers are."
        )

    analogy = generate_analogy(sector, industry, name)

    return CoachingSection(
        title="What Does This Company Actually Do?",
        raw_data={"Sector": sector, "Industry": industry, "Country": country},
        simple_explanation=explanation,
        analogy=analogy,
        why_it_matters=(
            "Before you analyse the numbers, you need to understand the business. "
            "If you can't explain in one sentence what the company does and how it makes money, "
            "it is very hard to judge whether it is a good investment."
        ),
        beginner_reflection=(
            "Ask yourself: can I explain this business to a friend in 30 seconds? "
            "If not, that is a sign to do more reading before going deeper."
        ),
        coaching_questions=[
            "Can you explain in one sentence how this company makes money?",
            "Who are the main customers of this business — individuals, other companies, or governments?",
            "Does this business solve a real problem that people will keep paying for?",
        ],
    )


def explain_price_trend(data: dict, metrics: dict) -> CoachingSection:
    price = safe_float(data.get("current_price"))
    high_52w = safe_float(data.get("high_52w"))
    low_52w  = safe_float(data.get("low_52w"))
    r1d  = safe_float(metrics.get("daily_return_pct") or data.get("daily_return_pct"))
    r1y  = safe_float(metrics.get("return_1y_pct"))
    r20d = safe_float(metrics.get("return_20d_pct"))
    r60d = safe_float(metrics.get("return_60d_pct"))
    rsi  = safe_float(metrics.get("rsi_14"))
    sma50  = safe_float(metrics.get("sma_50"))
    sma200 = safe_float(metrics.get("sma_200"))
    pct_sma50  = safe_float(metrics.get("pct_vs_sma50"))
    pct_sma200 = safe_float(metrics.get("pct_vs_sma200"))
    from app.coach.market import trend_label
    trend = trend_label(metrics)

    # Build explanation
    price_str = f"${price:.2f}" if price else "N/A"
    parts = [f"The stock is currently trading at **{price_str}**."]

    if r1y is not None:
        direction = "risen" if r1y > 0 else "fallen"
        parts.append(f"Over the past year, it has {direction} by about {abs(r1y):.1f}%.")

    if rsi is not None:
        if rsi > 70:
            rsi_note = f"The RSI (a momentum indicator) is at {rsi:.0f}, which is in 'overbought' territory — meaning the stock may have risen quickly and could be due for a rest."
        elif rsi < 30:
            rsi_note = f"The RSI is at {rsi:.0f}, which is in 'oversold' territory — meaning the stock has dropped a lot recently and may be due for a bounce."
        else:
            rsi_note = f"The RSI is at {rsi:.0f}, which is in a neutral zone — not signalling extreme moves in either direction right now."
        parts.append(rsi_note)

    if pct_sma50 is not None:
        direction = "above" if pct_sma50 > 0 else "below"
        parts.append(
            f"The stock is {abs(pct_sma50):.1f}% {direction} its 50-day average price. "
            f"{'This is a mild strength signal.' if pct_sma50 > 0 else 'This can be a warning sign.'}"
        )

    overall = f"Overall trend: **{trend}**."
    parts.append(overall)

    raw_data = {
        "Current Price": price_str,
        "52W High": f"${high_52w:.2f}" if high_52w else "N/A",
        "52W Low":  f"${low_52w:.2f}"  if low_52w  else "N/A",
        "1D Return": fmt_pct(r1d),
        "1M Return (approx)": fmt_pct(r20d),
        "3M Return (approx)": fmt_pct(r60d),
        "1Y Return": fmt_pct(r1y),
        "RSI (14)": fmt_num(rsi, 1) if rsi else "N/A",
        "vs SMA50": fmt_pct(pct_sma50),
        "vs SMA200": fmt_pct(pct_sma200),
        "Trend": trend,
    }

    return CoachingSection(
        title="Is The Stock Going Up or Down?",
        raw_data=raw_data,
        simple_explanation=" ".join(parts),
        why_it_matters=(
            "Understanding price trend helps you know if the stock is in favour or out of favour right now. "
            "But remember — a rising price does not always mean a good investment, "
            "and a falling price does not always mean a bad one. Context matters."
        ),
        beginner_reflection=(
            "Try to separate two questions: (1) Is the business getting better? "
            "(2) Is the stock price going up? Both can be true — or they can tell different stories."
        ),
        coaching_questions=[
            "Is the stock rising because the business is genuinely improving, or mainly because people are excited?",
            "If the stock fell 20% tomorrow on no news, would that make you more interested — or less?",
        ],
    )


def explain_business_health(data: dict) -> CoachingSection:
    name = data.get("company_name") or data.get("ticker", "The company")
    rev   = safe_float(data.get("revenue"))
    rg    = safe_float(data.get("revenue_growth"))
    eg    = safe_float(data.get("earnings_growth"))
    gm    = safe_float(data.get("gross_margin"))
    om    = safe_float(data.get("operating_margin"))
    pm    = safe_float(data.get("profit_margin"))
    fcf   = safe_float(data.get("free_cash_flow"))
    ocf   = safe_float(data.get("operating_cash_flow"))
    cash  = safe_float(data.get("total_cash"))
    debt  = safe_float(data.get("total_debt"))
    de    = safe_float(data.get("debt_to_equity"))

    parts = []

    if rev:
        parts.append(
            f"{name} brings in about {fmt_money(rev)} in total sales each year — think of this as the company's total income."
        )

    if rg is not None:
        if rg > 15:
            parts.append(f"Sales are growing at {rg:.1f}% per year, which is a healthy pace.")
        elif rg > 5:
            parts.append(f"Sales are growing at {rg:.1f}% per year — steady, but not explosive.")
        elif rg > 0:
            parts.append(f"Sales are growing slowly at {rg:.1f}% — the company is still expanding but losing momentum.")
        else:
            parts.append(f"Sales are actually shrinking ({rg:.1f}%) — this is something to watch carefully.")

    if pm is not None:
        parts.append(
            f"For every $100 in sales, {name} keeps about ${pm:.1f} as profit after all costs. "
            f"{'That is quite healthy.' if pm > 15 else 'There is room to improve this.' if pm > 5 else 'This margin is thin — small shocks could turn it negative.'}"
        )

    if fcf is not None:
        fcf_sign = "positive" if fcf > 0 else "negative"
        parts.append(
            f"Free cash flow — the real cash left after running the business — is {fcf_sign} at {fmt_money(fcf)}. "
            f"{'Positive cash flow is a good sign — the business is self-funding.' if fcf > 0 else 'Negative cash flow means the company is spending more than it is bringing in right now.'}"
        )

    if de is not None:
        if de < 0.5:
            parts.append("The company carries very little debt relative to its assets — low financial risk.")
        elif de < 1.5:
            parts.append("The company has a moderate amount of debt — manageable, but worth watching.")
        elif de < 3:
            parts.append("Debt is on the higher side. If business slows down, the interest burden could become a problem.")
        else:
            parts.append(f"Debt is quite high (Debt/Equity: {de:.1f}). This adds financial risk, especially if interest rates rise.")

    raw_data = {
        "Total Revenue": fmt_money(rev),
        "Revenue Growth": fmt_pct(rg),
        "Earnings Growth": fmt_pct(eg),
        "Gross Margin": fmt_pct(gm),
        "Operating Margin": fmt_pct(om),
        "Profit Margin": fmt_pct(pm),
        "Free Cash Flow": fmt_money(fcf),
        "Operating Cash Flow": fmt_money(ocf),
        "Total Cash": fmt_money(cash),
        "Total Debt": fmt_money(debt),
        "Debt / Equity": fmt_num(de),
    }

    return CoachingSection(
        title="Is The Business Getting Stronger or Weaker?",
        raw_data=raw_data,
        simple_explanation=" ".join(parts) if parts else "Detailed financial data is not fully available for this company right now.",
        analogy=(
            "Imagine you own a small restaurant. Revenue is how much customers pay you. "
            "Profit margin is what's left after paying rent, food, and staff. "
            "Free cash flow is the cash sitting in your drawer at the end of the month."
        ),
        why_it_matters=(
            "A company that is growing revenue, maintaining healthy margins, and generating real cash "
            "is usually on solid footing. One that is shrinking, losing money, or drowning in debt faces a much harder road."
        ),
        beginner_reflection=(
            "Ask yourself: is this company earning more than it spends? "
            "Is its income growing year over year? These are the basics of a healthy business."
        ),
        coaching_questions=[
            "If this company's revenue stopped growing tomorrow, would it still be profitable?",
            "Is the company's debt level something that worries you, or does it seem manageable?",
            "Would you trust a business that keeps spending more than it earns?",
        ],
    )


def explain_valuation(data: dict) -> CoachingSection:
    pe   = safe_float(data.get("trailing_pe"))
    fpe  = safe_float(data.get("forward_pe"))
    peg  = safe_float(data.get("peg_ratio"))
    pb   = safe_float(data.get("price_to_book"))
    ps   = safe_float(data.get("price_to_sales"))
    ev   = safe_float(data.get("ev_to_ebitda"))
    tgt  = safe_float(data.get("analyst_target"))
    cnt  = safe_float(data.get("analyst_count"))
    price = safe_float(data.get("current_price"))
    from app.coach.valuation import valuation_label
    label = valuation_label(data)

    parts = []

    if pe is not None:
        parts.append(
            f"The P/E ratio is {pe:.1f}. This means investors are paying ${pe:.0f} for every $1 this company earns per year. "
            f"{'That is quite expensive — the market expects strong growth to justify it.' if pe > 30 else 'That is in a moderate range.' if pe > 15 else 'That is relatively low — it could signal good value, or the market has concerns.'}"
        )
    else:
        parts.append("The P/E ratio is not available — this might mean the company is not yet profitable, or data is missing.")

    if peg is not None:
        parts.append(
            f"The PEG ratio is {peg:.2f}. Think of this as the P/E adjusted for growth speed. "
            f"{'Below 1.0 is often seen as a good-value signal.' if peg < 1 else 'Above 2.0 may mean growth expectations are already priced in.' if peg > 2 else 'Between 1 and 2 is a typical fair-value zone.'}"
        )

    if tgt and price:
        upside = (tgt / price - 1) * 100
        direction = "upside" if upside > 0 else "downside"
        parts.append(
            f"Analysts who follow this stock have an average price target of ${tgt:.2f}, "
            f"which represents about {abs(upside):.1f}% {direction} from the current price. "
            f"Note: analyst targets are opinions, not guarantees."
        )

    parts.append(
        f"Overall valuation read: **{label}**. "
        "Remember — a cheap stock can stay cheap, and an expensive stock can keep rising. "
        "Valuation is just one piece of the puzzle."
    )

    raw_data = {
        "Trailing P/E": fmt_num(pe),
        "Forward P/E": fmt_num(fpe),
        "PEG Ratio": fmt_num(peg),
        "Price / Book": fmt_num(pb),
        "Price / Sales": fmt_num(ps),
        "EV / EBITDA": fmt_num(ev),
        "Analyst Target": f"${tgt:.2f}" if tgt else "N/A",
        "# Analyst Opinions": str(int(cnt)) if cnt else "N/A",
        "Valuation Label": label,
    }

    return CoachingSection(
        title="Is The Stock Expensive or Cheap?",
        raw_data=raw_data,
        simple_explanation=" ".join(parts),
        why_it_matters=(
            "Even a great company can be a bad investment if you overpay for it. "
            "Valuation helps you understand what expectations are already baked into the price. "
            "High valuation = high expectations. If growth disappoints, the drop can be sharp."
        ),
        beginner_reflection=(
            "Ask yourself: am I paying a fair price for what this company is delivering today? "
            "What would need to happen for this valuation to make sense?"
        ),
        coaching_questions=[
            f"If this company's growth slows down, does a P/E of {fmt_num(pe)} still seem reasonable?",
            "Are you paying for what the company has already achieved, or for what it might do in the future?",
            "If you saw this stock 30% cheaper, would you feel better or worse about buying it?",
        ],
    )


def explain_strengths_weaknesses(data: dict, scores: ScoreBreakdown) -> CoachingSection:
    name = data.get("company_name") or data.get("ticker", "This company")
    strengths = []
    weaknesses = []

    # Derive from scores
    if scores.business_quality_score >= 65:
        strengths.append(f"Strong business quality — the company shows good profitability and return on equity.")
    if scores.growth_score >= 65:
        strengths.append(f"Solid growth — revenue and earnings are expanding at a healthy pace.")
    if scores.valuation_score >= 65:
        strengths.append(f"Reasonable valuation — the stock does not appear obviously overpriced.")
    if scores.financial_strength_score >= 65:
        strengths.append(f"Healthy balance sheet — low debt and decent cash reserves suggest financial resilience.")
    if scores.profitability_score >= 65:
        strengths.append(f"Good profitability — the company keeps a meaningful share of each sale as profit.")
    if safe_float(data.get("free_cash_flow"), 0) > 0:
        strengths.append(f"Positive free cash flow — the business is generating real cash beyond its operating needs.")
    if safe_float(data.get("dividend_yield"), 0) > 2:
        strengths.append(f"Pays a dividend — income investors may find this appealing.")

    if scores.business_quality_score < 50:
        weaknesses.append("Below-average profitability or return on equity — the business may not have a strong competitive edge.")
    if scores.growth_score < 50:
        weaknesses.append("Slow or declining growth — the company may be struggling to expand its business.")
    if scores.valuation_score < 40:
        weaknesses.append("Expensive valuation — the stock price requires a lot to go right to justify it.")
    if scores.financial_strength_score < 50:
        weaknesses.append("Elevated debt or weak cash position — this adds financial risk if conditions worsen.")
    if scores.profitability_score < 50:
        weaknesses.append("Thin profit margins — small cost increases or revenue declines could hurt earnings significantly.")
    if safe_float(data.get("free_cash_flow"), 1) <= 0:
        weaknesses.append("Negative or absent free cash flow — the company may need external funding to keep operating.")

    if not strengths:
        strengths.append("Insufficient data to identify clear strengths — more research is needed.")
    if not weaknesses:
        weaknesses.append("No major weaknesses identified from available data — but always dig deeper.")

    explanation = (
        "**Strengths:**\n" + "\n".join(f"- {s}" for s in strengths[:4]) +
        "\n\n**Areas to Watch:**\n" + "\n".join(f"- {w}" for w in weaknesses[:3])
    )

    return CoachingSection(
        title="Where Is This Company Strong and Where Is It Weaker?",
        raw_data={
            "Business Quality Score": scores.business_quality_score,
            "Growth Score": scores.growth_score,
            "Valuation Score": scores.valuation_score,
            "Financial Strength Score": scores.financial_strength_score,
            "Profitability Score": scores.profitability_score,
        },
        simple_explanation=explanation,
        why_it_matters=(
            "No company is perfect. Understanding where it shines and where it struggles "
            "helps you make a balanced judgment — rather than falling in love with a stock or dismissing it too quickly."
        ),
        beginner_reflection=(
            "Which of these strengths do you think will last for 3–5 years? "
            "Which weaknesses could become real problems if the economy slows down?"
        ),
        coaching_questions=[
            "Are the strengths of this company based on something that is hard for competitors to copy?",
            "If one of the weaknesses became a serious problem, how bad could it get?",
        ],
    )


def explain_risks(data: dict, scores: ScoreBreakdown) -> CoachingSection:
    name = data.get("company_name") or data.get("ticker", "This company")
    risks = []

    de = safe_float(data.get("debt_to_equity"), 0)
    pe = safe_float(data.get("trailing_pe"))
    pm = safe_float(data.get("profit_margin"), 0)
    rg = safe_float(data.get("revenue_growth"), 0)
    fcf = safe_float(data.get("free_cash_flow"), 1)
    beta = safe_float(data.get("beta"), 1)
    days = safe_float(data.get("days_to_earnings"))
    pct_52h = safe_float(data.get("pct_from_52w_high"), -10)

    if de and de > 2:
        risks.append(("High Debt Load", f"With a Debt/Equity of {de:.1f}, {name} carries a heavy debt load. If interest rates stay high or revenue falls, debt payments can become a burden."))
    if rg is not None and rg < 2:
        risks.append(("Slowing or Negative Growth", f"Revenue growth is very slow or declining at {rg:.1f}%. If this continues, it becomes harder to justify the current stock price."))
    if pm is not None and pm < 5:
        risks.append(("Thin Profit Margins", f"With only {pm:.1f}% profit margin, {name} has little room for error. Any cost increase or revenue drop can easily wipe out profits."))
    if pe and pe > 35:
        risks.append(("Stretched Valuation", f"At a P/E of {pe:.1f}, the stock is priced for a lot of growth. If that growth doesn't come, the stock could fall significantly."))
    if fcf is not None and fcf <= 0:
        risks.append(("Negative Free Cash Flow", f"The company is spending more than it earns in free cash. This may force it to borrow or issue new shares to stay afloat."))
    if beta and beta > 1.8:
        risks.append(("High Volatility", f"With a beta of {beta:.1f}, this stock moves much more dramatically than the broader market — both up AND down."))
    if days is not None and days <= 14:
        risks.append(("Earnings Event Near", f"Earnings are only {int(days)} days away. Stock prices often move sharply — in either direction — around earnings releases."))
    if pct_52h is not None and pct_52h > -5:
        risks.append(("Near 52-Week High", "The stock is trading near its highest price in the last year. There is less room for upside, and any disappointment could trigger a pullback."))

    risks.append(("Competition Risk", "Every business faces competition. If a stronger rival emerges or takes market share, this company's growth story could weaken."))
    risks.append(("Macro Risk", "Rising interest rates, a slowing economy, or global uncertainty can hit even good companies. No stock is fully immune to the broader environment."))

    explanation = "\n".join(f"**{title}:** {detail}" for title, detail in risks[:6])

    return CoachingSection(
        title="What Could Go Wrong?",
        raw_data={
            "Debt / Equity": fmt_num(de),
            "Revenue Growth %": fmt_pct(rg),
            "Profit Margin %": fmt_pct(pm),
            "Trailing P/E": fmt_num(pe),
            "Beta": fmt_num(beta),
            "Days to Earnings": str(int(days)) if days else "N/A",
        },
        simple_explanation=explanation,
        why_it_matters=(
            "Knowing the risks before you invest is just as important as knowing the opportunities. "
            "Many beginners focus only on why a stock could go up — but professionals spend equal time "
            "thinking about what could go wrong."
        ),
        beginner_reflection=(
            "For each risk listed above, ask yourself: do I fully understand this risk? "
            "And would I still be comfortable holding this stock if one of these risks materialised?"
        ),
        coaching_questions=[
            "Which of these risks do you think is most likely to actually happen?",
            "If the biggest risk above came true, how much could the stock fall?",
            "Are you comfortable with this level of risk, or does it make you nervous?",
        ],
    )


def explain_what_to_watch(data: dict, scores: ScoreBreakdown, event: dict) -> CoachingSection:
    name = data.get("company_name") or data.get("ticker", "This company")
    watchlist = []

    days = event.get("days_to_earnings")
    earn_date = event.get("earnings_date")
    if days and days <= 60:
        watchlist.append(f"**Next earnings report** (around {earn_date}): This is the most important near-term event. Watch whether revenue and profits meet or beat expectations.")

    if safe_float(data.get("revenue_growth"), 0) < 10:
        watchlist.append("**Revenue trend**: Is the growth rate picking up or slowing down each quarter? Sustained slowdown is a warning sign.")
    else:
        watchlist.append("**Revenue trend**: Can the company maintain its current growth rate, or will it start to slow as it gets bigger?")

    if safe_float(data.get("profit_margin"), 100) < 15:
        watchlist.append("**Margin improvement**: Watch whether profit margins are expanding, stable, or shrinking. Shrinking margins over time is a red flag.")

    if safe_float(data.get("debt_to_equity"), 0) > 1:
        watchlist.append("**Debt levels**: Is the company paying down debt or taking on more? High debt in a rising-rate environment needs monitoring.")

    watchlist.append("**Stock vs 50-day average**: If the stock falls below its 50-day moving average and stays there, it often signals weakening momentum.")
    watchlist.append("**Competition news**: Any news about rivals gaining market share or launching similar products deserves attention.")
    watchlist.append("**Management guidance**: What does the company's leadership say about the future? Forward guidance often moves the stock more than past results.")

    explanation = "\n".join(f"- {item}" for item in watchlist[:7])

    return CoachingSection(
        title="What Should You Watch Next?",
        raw_data={"Days to Next Earnings": str(int(days)) if days else "N/A", "Earnings Date": str(earn_date) or "N/A"},
        simple_explanation=explanation,
        why_it_matters=(
            "Good investors don't just buy and forget — they stay informed. "
            "Knowing what to monitor means you are never surprised, and you can respond "
            "to changes in the story before they become obvious to everyone else."
        ),
        beginner_reflection=(
            "You don't need to check every day. But set a calendar reminder for the next earnings date "
            "and spend 10 minutes reading the company's quarterly update when it comes out."
        ),
        coaching_questions=[
            "Do you have a plan for when you will review this stock again?",
            "If one of these watchlist items changed negatively, what would you do differently?",
        ],
    )


def explain_scenarios(data: dict, scores: ScoreBreakdown) -> CoachingSection:
    name = data.get("company_name") or data.get("ticker", "This company")
    rg  = safe_float(data.get("revenue_growth"), 0)
    pe  = safe_float(data.get("trailing_pe"))
    pm  = safe_float(data.get("profit_margin"), 0)
    fcf = safe_float(data.get("free_cash_flow"), 0)

    bull = (
        f"**Good Case:** {name} keeps growing revenue at or above its current rate, "
        f"margins hold steady or expand, and free cash flow remains positive. "
        f"If investor confidence stays high, the stock could maintain or grow its current valuation. "
        f"Watch for: accelerating revenue, expanding margins, strong earnings beats."
    )
    base = (
        f"**Normal Case:** Growth continues but at a slower pace. Margins stay roughly flat. "
        f"The business remains stable and self-funding. "
        f"The stock might trade sideways or grow modestly in line with earnings. "
        f"This is the most likely outcome for most mature businesses."
    )
    bear = (
        f"**Bad Case:** Revenue growth slows significantly or turns negative. Margins shrink. "
        f"{'Debt becomes a burden as cash flow weakens.' if safe_float(data.get('debt_to_equity'), 0) > 1 else 'Investors lose confidence and reduce the valuation multiple.'} "
        f"In this case, the stock could fall meaningfully — especially if the P/E is currently high. "
        f"Watch for: missed earnings, management cutting guidance, rising competition."
    )

    return CoachingSection(
        title="Three Possible Futures — Good, Normal, and Bad",
        raw_data={},
        simple_explanation=f"{bull}\n\n{base}\n\n{bear}",
        why_it_matters=(
            "No one can predict the future with certainty. But thinking through different outcomes "
            "helps you prepare mentally and financially for what might happen — "
            "so you are not caught off guard."
        ),
        beginner_reflection=(
            "Which scenario seems most likely to you, and why? "
            "Your answer reveals what assumptions you are actually making about this company."
        ),
        coaching_questions=[
            "Which of these three scenarios do you think is most likely right now?",
            "What would have to happen for the bad case to come true?",
        ],
    )


def explain_final_verdict(data: dict, scores: ScoreBreakdown, category: str) -> CoachingSection:
    name = data.get("company_name") or data.get("ticker", "This company")
    grade = scores.signal_quality
    total = scores.total_score
    label = scores.rating_label

    category_explanations = {
        "Strong company, but maybe expensive":
            f"{name} appears to be a quality business, but the current stock price may already reflect a lot of good news. "
            "You might be paying a premium for quality — which is fine if you're investing for the long term and the growth holds up.",
        "Good growth company to watch":
            f"{name} is growing its business at a solid pace. If that growth continues, the stock could do well. "
            "The key question is whether the current price is fair given the growth expected.",
        "Looks weak for now":
            f"{name} shows some signs of weakness — in growth, margins, or financial strength. "
            "This doesn't mean it's a bad company forever, but right now the risk/reward doesn't look attractive based on the data.",
        "Interesting but risky":
            f"{name} has some appealing qualities but also real risks. "
            "This is not a set-and-forget kind of stock — it requires regular monitoring and a higher tolerance for uncertainty.",
        "Good for long-term study":
            f"{name} looks like a reasonable business worth understanding better. "
            "There's no immediate urgency to act, but building knowledge about this company over time could be valuable.",
        "Needs more data before deciding":
            f"Some key data for {name} is missing or unclear, making it hard to form a confident view. "
            "This is a sign to do more research — read the company's latest annual report and earnings call.",
        "Dividend / income type stock":
            f"{name} pays a meaningful dividend, making it relevant for investors looking for regular income. "
            "Focus on whether the dividend is sustainable and whether the payout ratio is manageable.",
        "Turnaround watch":
            f"{name} shows signs of struggle right now. It might recover — but turnaround stories are risky and slow. "
            "These stocks need the most patience and the most research.",
    }

    cat_explanation = category_explanations.get(category, f"Based on the data, {name} is categorised as: {category}.")

    next_steps = []
    if total >= 70:
        next_steps.append("Read the company's most recent earnings report and annual report to validate these numbers.")
        next_steps.append("Compare this stock to 1–2 direct competitors to see if it stands out positively.")
    elif total >= 50:
        next_steps.append("Watch the next earnings release before making any decision — it will tell you if the current trend holds.")
        next_steps.append("Spend time understanding the industry dynamics before going deeper.")
    else:
        next_steps.append("Be patient — there may be better opportunities. Keep this on a watchlist rather than acting now.")
        next_steps.append("If something here intrigues you, research what would need to change for this to become a stronger opportunity.")

    next_steps.append("Never invest money you cannot afford to lose, especially in single stocks.")

    explanation = (
        f"**Category: {category}**\n\n"
        f"{cat_explanation}\n\n"
        f"**Score: {total:.0f}/100 | Grade: {grade}** — {label}\n\n"
        f"**What to do next:**\n" + "\n".join(f"- {s}" for s in next_steps)
    )

    return CoachingSection(
        title="Final Beginner's Take",
        raw_data={"Total Score": total, "Grade": grade, "Category": category},
        simple_explanation=explanation,
        why_it_matters=(
            "This summary is a starting point, not a final answer. "
            "The score and category help you organise your thinking — "
            "but the real skill is in asking the right questions and doing your own research."
        ),
        beginner_reflection=(
            "Does this category match your gut feeling about the company? "
            "If not, what data or information might change your view?"
        ),
        coaching_questions=[
            "Is this the kind of stock that fits your personal learning goals right now?",
            "What would you need to know to feel more confident about this company?",
            "Would you be comfortable checking on this stock every few weeks as part of your learning?",
        ],
    )


def generate_self_reflection_questions(data: dict, scores: ScoreBreakdown, category: str) -> list:
    name = data.get("company_name") or data.get("ticker", "this company")
    pe = safe_float(data.get("trailing_pe"))
    rg = safe_float(data.get("revenue_growth"))

    questions = [
        f"Can you explain in one sentence what {name} does and how it makes money?",
        "Do you understand this business well enough to know when something important changes?",
    ]
    if rg is not None:
        questions.append(f"Is a revenue growth rate of {rg:.1f}% fast enough to justify the current valuation?")
    if pe is not None:
        questions.append(f"If growth slows down significantly, does a P/E of {pe:.1f} still make sense to you?")
    questions += [
        "Are you investing based on the facts about the business, or based on excitement about the stock price?",
        "What is the single biggest risk, and are you comfortable with it?",
        "What would make you change your view and walk away from this stock?",
        "Is this a business you would want to own if the stock market closed for 3 years?",
    ]
    return questions[:8]
