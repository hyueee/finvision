from __future__ import annotations
from app.coach.data_sources import fetch_all, get_history
from app.coach.market import compute_market_metrics
from app.coach.fundamentals import extract_fundamentals
from app.coach.events import fetch_events
from app.coach.peers import get_peers, fetch_peer_data, peer_summary as build_peer_summary
from app.coach.scoring import compute_scores
from app.coach.coaching import (
    explain_business, explain_price_trend, explain_business_health,
    explain_valuation, explain_strengths_weaknesses, explain_risks,
    explain_what_to_watch, explain_scenarios, explain_final_verdict,
    generate_self_reflection_questions,
)
from app.coach.utils import safe_float


def _classify_category(data: dict, scores) -> str:
    div_yield = safe_float(data.get("dividend_yield"), 0)
    total = scores.total_score

    if div_yield and div_yield > 3 and total >= 50:
        return "Dividend / income type stock"
    if scores.financial_strength_score < 35 or (safe_float(data.get("debt_to_equity"), 0) > 3):
        if total >= 50:
            return "Interesting but risky"
        return "Looks weak for now"
    if scores.valuation_score >= 70 and total >= 65:
        return "Strong company, but maybe expensive"
    if scores.growth_score >= 65 and total >= 60:
        return "Good growth company to watch"
    if total >= 65:
        return "Good for long-term study"
    if total >= 50:
        return "Needs more data before deciding"
    if scores.growth_score < 35 and scores.business_quality_score < 40:
        return "Turnaround watch"
    return "Looks weak for now"


def run_analysis(ticker: str) -> dict:
    raw = fetch_all(ticker)
    hist = get_history(ticker, period="1y")
    metrics = compute_market_metrics(ticker, raw, hist)
    raw.update(metrics)
    raw.update(extract_fundamentals(raw))

    event = fetch_events(ticker)
    raw.update(event)

    scores = compute_scores(raw)
    category = _classify_category(raw, scores)

    sections = {
        "business":           explain_business(raw),
        "price_trend":        explain_price_trend(raw, metrics),
        "business_health":    explain_business_health(raw),
        "valuation":          explain_valuation(raw),
        "strengths_weaknesses": explain_strengths_weaknesses(raw, scores),
        "risks":              explain_risks(raw, scores),
        "what_to_watch":      explain_what_to_watch(raw, scores, event),
        "scenarios":          explain_scenarios(raw, scores),
        "final_verdict":      explain_final_verdict(raw, scores, category),
    }

    peer_tickers = get_peers(ticker, raw.get("sector", ""))
    peers_df = fetch_peer_data(peer_tickers)
    peer_narr = build_peer_summary(ticker, raw, peers_df)

    self_questions = generate_self_reflection_questions(raw, scores, category)

    return {
        "raw": raw,
        "metrics": metrics,
        "scores": scores,
        "event": event,
        "category": category,
        "sections": sections,
        "peers_df": peers_df,
        "peer_summary": peer_narr,
        "self_questions": self_questions,
        "hist": hist,
    }
