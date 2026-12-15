"""LLM-written summaries of FinVision's own numbers (Anthropic or Gemini).

Set ANTHROPIC_API_KEY or GEMINI_API_KEY in .env. Anthropic is used when both
are set. The model only sees the facts FinVision computed and is told not to
invent numbers or give buy/sell instructions. Output is parsed as JSON so the
UI can render it as cards instead of a wall of text.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

import requests

from app.shared.env import get
from app.shared.parallel import ttl_cache

TIMEOUT = 60
DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "gemini": "gemini-3.8-flash"}

SYSTEM = (
    "You are a sell-side equity analyst writing for an experienced retail investor. "
    "Use ONLY the facts in the JSON you are given; never invent prices, dates or figures, and say "
    "'not available' when a fact is missing. Be specific and quantitative, cite the numbers you use, "
    "and keep it short. Do not tell the reader to buy, sell or hold; describe the setup, the evidence "
    "on each side and what would change the picture. Respond with JSON only, no markdown."
)

STOCK_SCHEMA = (
    '{"headline": "<=14 words", "stance": "constructive|neutral|cautious", '
    '"summary": "2-3 sentences", "bull_points": ["..",".."], "bear_points": ["..",".."], '
    '"watch": ["1-3 concrete things to monitor"]}'
)
MARKET_SCHEMA = (
    '{"headline": "<=14 words", "tone": "risk-on|mixed|risk-off", "summary": "2-3 sentences", '
    '"themes": ["2-4 short themes from the ideas"], "risks": ["1-3 short risks"]}'
)


class AIError(RuntimeError):
    pass


def provider() -> str | None:
    if get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if get("GEMINI_API_KEY"):
        return "gemini"
    return None


def model_name(prov: str | None = None) -> str:
    prov = prov or provider()
    if prov == "anthropic":
        return get("ANTHROPIC_MODEL") or DEFAULT_MODELS["anthropic"]
    if prov == "gemini":
        return get("GEMINI_MODEL") or DEFAULT_MODELS["gemini"]
    return ""


# ── Providers ────────────────────────────────────────────────────────────────

def _call_anthropic(prompt: str, max_tokens: int) -> str:
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": get("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
        json={"model": model_name("anthropic"), "max_tokens": max_tokens, "system": SYSTEM,
              "messages": [{"role": "user", "content": prompt}]},
        timeout=TIMEOUT,
    )
    if r.status_code != 200:
        raise AIError(f"Anthropic HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    return "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")


def _call_gemini(prompt: str, max_tokens: int) -> str:
    model = model_name("gemini")
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": get("GEMINI_API_KEY"), "content-type": "application/json"},
        json={"systemInstruction": {"parts": [{"text": SYSTEM}]},
              "contents": [{"role": "user", "parts": [{"text": prompt}]}],
              "generationConfig": {"maxOutputTokens": max_tokens, "responseMimeType": "application/json"}},
        timeout=TIMEOUT,
    )
    if r.status_code != 200:
        raise AIError(f"Gemini HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    try:
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError) as exc:
        raise AIError(f"Gemini returned no text: {str(data)[:200]}") from exc


def complete(prompt: str, max_tokens: int = 900) -> str:
    prov = provider()
    if prov is None:
        raise AIError("No AI key configured. Add ANTHROPIC_API_KEY or GEMINI_API_KEY to .env.")
    try:
        return _call_anthropic(prompt, max_tokens) if prov == "anthropic" else _call_gemini(prompt, max_tokens)
    except requests.RequestException as exc:
        raise AIError(f"{prov} request failed: {type(exc).__name__}: {exc}") from exc


def parse_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply (tolerates ``` fences and chatter)."""
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise AIError(f"AI reply was not JSON: {text[:150]}")
    try:
        return json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as exc:
        raise AIError(f"Could not parse AI reply: {exc}") from exc


# ── Fact builders ────────────────────────────────────────────────────────────

_STOCK_FIELDS = [
    "ticker", "long_name", "sector", "industry", "currency", "current_price", "daily_return_pct",
    "return_20d_pct", "return_60d_pct", "relative_return_20d", "benchmark_name", "pct_from_52w_high",
    "pct_from_52w_low", "pct_vs_sma50", "pct_vs_sma200", "rsi_14", "atr_14", "market_cap", "trailing_pe",
    "forward_pe", "peg_ratio", "price_to_book", "revenue_growth", "earnings_growth", "profit_margin",
    "operating_margin", "roe", "debt_to_equity", "free_cash_flow", "dividend_yield", "beta",
    "analyst_target_mean", "days_to_earnings", "earnings_date", "investment_bucket", "signal_regime",
    "caution_flags", "thesis",
]


def _present(v) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ""
    if hasattr(v, "__len__") and not isinstance(v, dict):
        try:
            return len(v) > 0
        except TypeError:
            return True
    return True


def _clean(v):
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else round(v, 4)
    if hasattr(v, "tolist") and not isinstance(v, (str, bytes)):  # numpy / pandas
        v = v.tolist()
        if not isinstance(v, list):
            return _clean(v)
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v][:12]
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in list(v.items())[:20]}
    if v is None or isinstance(v, (int, str, bool)):
        return v
    return str(v)


def stock_facts(raw: dict, scores=None, confidence: dict | None = None) -> dict:
    facts = {k: _clean(raw.get(k)) for k in _STOCK_FIELDS if _present(raw.get(k))}
    if scores is not None:
        facts["finvision_scores_0_100"] = {
            k: _clean(getattr(scores, k, None))
            for k in ("total_score", "quality_score", "growth_score", "valuation_score",
                      "balance_sheet_score", "profitability_score", "event_score")
            if getattr(scores, k, None) is not None
        }
        facts["signal_quality_grade"] = getattr(scores, "signal_quality", None)
    if confidence:
        facts["data_confidence"] = {"score": confidence.get("score"), "label": confidence.get("label"),
                                    "missing": confidence.get("missing")}
    return facts


# ── Public API (cached 1h per identical fact set) ───────────────────────────

def _key(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def summarize_stock(facts: dict) -> dict:
    return _summarize_cached(_key(facts), "stock", json.dumps(facts, default=str))


def summarize_market(facts: dict) -> dict:
    return _summarize_cached(_key(facts), "market", json.dumps(facts, default=str))


@ttl_cache(3600)
def _summarize_cached(_digest: str, kind: str, facts_json: str) -> dict:
    if kind == "stock":
        prompt = (f"Facts computed by FinVision for one stock:\n{facts_json}\n\n"
                  f"Write a research summary. Return JSON exactly in this shape:\n{STOCK_SCHEMA}")
    else:
        prompt = (f"Today's FinVision scan output (top-ranked ideas, risk flags, index moves):\n{facts_json}\n\n"
                  f"Write a short market brief for the user. Return JSON exactly in this shape:\n{MARKET_SCHEMA}")
    out = parse_json(complete(prompt))
    out["_provider"] = f"{provider()} · {model_name()}"
    return out
