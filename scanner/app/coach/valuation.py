from __future__ import annotations
from .utils import safe_float, fmt_num


def valuation_label(data: dict) -> str:
    """
    Classify valuation based on PE ratios and PEG ratio.
    Returns one of: 'Cheap', 'Fair', 'Moderately Expensive', 'Expensive',
                    'Very Expensive', 'Unclear'
    """
    tpe = safe_float(data.get("trailing_pe"))
    fpe = safe_float(data.get("forward_pe"))
    peg = safe_float(data.get("peg_ratio"))

    # Use best available PE
    pe = fpe if fpe is not None else tpe

    if pe is None and peg is None:
        return "Unclear"

    # If PE is negative, the company is losing money
    if pe is not None and pe < 0:
        return "Unclear"

    score = 0
    votes = 0

    if pe is not None:
        votes += 1
        if pe < 12:
            score += 5  # Very cheap
        elif pe < 18:
            score += 4  # Cheap / fair
        elif pe < 25:
            score += 3  # Fair / moderate
        elif pe < 35:
            score += 2  # Moderately expensive
        elif pe < 50:
            score += 1  # Expensive
        else:
            score += 0  # Very expensive

    if peg is not None and peg > 0:
        votes += 1
        if peg < 0.75:
            score += 5
        elif peg < 1.0:
            score += 4
        elif peg < 1.5:
            score += 3
        elif peg < 2.0:
            score += 2
        elif peg < 3.0:
            score += 1
        else:
            score += 0

    if votes == 0:
        return "Unclear"

    avg = score / votes

    if avg >= 4.5:
        return "Cheap"
    elif avg >= 3.5:
        return "Fair"
    elif avg >= 2.5:
        return "Moderately Expensive"
    elif avg >= 1.5:
        return "Expensive"
    else:
        return "Very Expensive"


def valuation_explanation(data: dict) -> str:
    """
    Generate a 2-3 sentence plain-English explanation of valuation multiples.
    """
    tpe = safe_float(data.get("trailing_pe"))
    fpe = safe_float(data.get("forward_pe"))
    peg = safe_float(data.get("peg_ratio"))
    label = valuation_label(data)

    parts = []

    if tpe is not None and tpe > 0:
        parts.append(
            f"The current PE ratio (price-to-earnings) is {fmt_num(tpe, 1)}. "
            f"This means investors are currently paying ${fmt_num(tpe, 1)} for every $1 "
            f"the company earns per year — like buying a business at {fmt_num(tpe, 1)} times its annual profit."
        )
    elif tpe is not None and tpe < 0:
        parts.append(
            "The PE ratio is negative, which means the company is currently reporting a net loss "
            "rather than a profit. This makes traditional valuation harder to judge."
        )
    else:
        parts.append(
            "The trailing PE ratio is not currently available for this company."
        )

    if fpe is not None and fpe > 0:
        parts.append(
            f"Looking ahead, analysts expect the PE ratio to be around {fmt_num(fpe, 1)} based on "
            f"future earnings estimates. A lower forward PE than trailing PE suggests the market "
            f"expects earnings to grow."
        )

    if peg is not None and peg > 0:
        if peg < 1.0:
            peg_note = "below 1.0, which many investors consider a sign the stock may be undervalued relative to its growth rate"
        elif peg < 1.5:
            peg_note = "between 1.0 and 1.5, which is generally considered a fair price for the growth on offer"
        elif peg < 2.0:
            peg_note = "between 1.5 and 2.0, suggesting the stock may be moderately expensive compared to its growth"
        else:
            peg_note = "above 2.0, which suggests the market may be pricing in a lot of optimism"
        parts.append(
            f"The PEG ratio (PE divided by growth rate) is {fmt_num(peg, 2)}, which is {peg_note}."
        )

    parts.append(
        f"Overall, this stock looks **{label}** based on these valuation metrics."
    )

    return " ".join(parts)
