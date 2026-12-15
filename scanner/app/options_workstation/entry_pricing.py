"""Quote-based entry guides and defined-risk option setup construction."""

from .utils import safe_float


def _status(bid: float, ask: float) -> tuple[str, float | None]:
    if bid <= 0 or ask <= 0 or ask < bid:
        return "UNAVAILABLE", None
    mid = (bid + ask) / 2
    if mid <= 0:
        return "UNAVAILABLE", None
    spread_pct = (ask - bid) / mid
    return ("TIGHT" if spread_pct <= .05 else "WORKABLE_RANGE" if spread_pct <= .10 else "WIDE_AVOID"), spread_pct


def build_entry_price_guide(contract: dict | None) -> dict:
    """Return a bid/ask limit-price guide for one contract."""
    contract = contract or {}
    bid = safe_float(contract.get("bid"), 0) or 0.0
    ask = safe_float(contract.get("ask"), 0) or 0.0
    status, spread_pct = _status(bid, ask)
    guide = {"available": status != "UNAVAILABLE", "status": status, "bid": bid, "ask": ask,
             "mid": None, "spread_pct": None, "buy_start": None, "buy_ceiling": None,
             "sell_start": None, "sell_floor": None,
             "message": "No usable two-sided quote is available for this contract."}
    if status == "UNAVAILABLE":
        return guide
    mid = (bid + ask) / 2
    guide.update({"mid": round(mid, 2), "spread_pct": round(spread_pct * 100, 2)})
    if status == "TIGHT":
        guide.update({"buy_start": round(bid + (ask - bid) * .25, 2), "buy_ceiling": round(mid, 2),
                      "sell_start": round(ask - (ask - bid) * .25, 2), "sell_floor": round(mid, 2),
                      "message": "Tight quote: start inside the spread and do not cross the midpoint without rechecking the quote."})
    elif status == "WORKABLE_RANGE":
        guide.update({"buy_start": round(bid, 2), "buy_ceiling": round(mid, 2),
                      "sell_start": round(mid, 2), "sell_floor": round(ask, 2),
                      "message": "Workable but wider quote: use the displayed range and avoid a market order."})
    else:
        guide.update({"buy_start": round(bid, 2), "buy_ceiling": round(mid, 2),
                      "sell_start": round(ask, 2), "sell_floor": round(mid, 2),
                      "message": "Wide quote: this is an indicative range only; wait for a tighter quote before entering if possible."})
    return guide


def _records(chain_df) -> list[dict]:
    try:
        return chain_df.to_dict("records") if chain_df is not None else []
    except Exception:
        return []


def _pick_leg(records: list[dict], option_type: str, target_strike: float, target_dte: int = 30,
              expiry: str | None = None) -> dict | None:
    choices = []
    for row in records:
        if str(row.get("option_type", "")).upper() != option_type:
            continue
        if expiry is not None and row.get("expiry") != expiry:
            continue
        bid = safe_float(row.get("bid"), 0) or 0
        ask = safe_float(row.get("ask"), 0) or 0
        strike = safe_float(row.get("strike"), 0) or 0
        if bid <= 0 or ask <= 0 or strike <= 0:
            continue
        dte = safe_float(row.get("dte"), target_dte) or target_dte
        distance = abs(strike - target_strike) + abs(dte - target_dte) * max(target_strike, 1) * .003
        choices.append((distance, row))
    return min(choices, key=lambda item: item[0])[1] if choices else None


def _leg(action: str, contract: dict | None) -> dict | None:
    if not contract:
        return None
    return {"action": action, "option_type": contract.get("option_type"), "strike": safe_float(contract.get("strike")),
            "expiry": contract.get("expiry"), "dte": contract.get("dte"), "bid": safe_float(contract.get("bid")),
            "ask": safe_float(contract.get("ask")), "contract_symbol": contract.get("contractSymbol")}


def _net_quote(legs: list[dict]) -> tuple[str, float, float] | None:
    """Return (DEBIT/CREDIT, executable-low, executable-high) for a defined setup."""
    if not legs or any(not leg for leg in legs):
        return None
    buys = [leg for leg in legs if leg["action"].startswith("BUY")]
    sells = [leg for leg in legs if leg["action"].startswith("SELL")]
    if not buys or not sells:
        return None
    buy_bid, buy_ask = sum(leg["bid"] for leg in buys), sum(leg["ask"] for leg in buys)
    sell_bid, sell_ask = sum(leg["bid"] for leg in sells), sum(leg["ask"] for leg in sells)
    if buy_ask > sell_bid:
        return "DEBIT", max(0, buy_bid - sell_ask), max(0, buy_ask - sell_bid)
    return "CREDIT", max(0, sell_bid - buy_ask), max(0, sell_ask - buy_bid)


def _price_setup(strategy_name: str, legs: list[dict], strategy_score: float, liquidity_score: float) -> dict:
    base = {"strategy_name": strategy_name, "legs": legs, "available": False,
            "strategy_score": round(float(strategy_score or 0), 1), "entry_score": None,
            "action": " + ".join(leg["action"] for leg in legs if leg),
            "message": "A complete, defined-risk multi-leg order is required."}
    quote = _net_quote(legs)
    if quote is None:
        base["message"] = "A complete set of liquid legs was not available for a net-price guide."
        return base
    price_type, low, high = quote
    status, spread_pct = _status(low, high)
    base.update({"price_type": price_type, "quote_status": status, "quote_low": round(low, 2),
                 "quote_high": round(high, 2), "spread_pct": round(spread_pct * 100, 2) if spread_pct is not None else None})
    if status == "UNAVAILABLE":
        base["message"] = "The combined order does not have a usable net quote."
        return base
    mid = (low + high) / 2
    if price_type == "DEBIT":
        start = low + (high - low) * (.25 if status == "TIGHT" else 0)
        limit = mid
    else:
        start = high - (high - low) * (.25 if status == "TIGHT" else 0)
        limit = mid
    quote_score = 100 if status == "TIGHT" else 75 if status == "WORKABLE_RANGE" else 35
    base.update({"available": True, "entry_start": round(start, 2), "entry_limit": round(limit, 2),
                 "entry_score": round(float(strategy_score or 0) * .65 + quote_score * .25 + min(float(liquidity_score or 0), 100) * .10, 1),
                 "message": "Place this as one multi-leg order; the guide is the net debit or net credit for the complete position." if status != "WIDE_AVOID" else "Wide combined quote: this is an indicative net-price range only. Wait for a tighter quote before entering if possible."})
    return base


def build_strategy_setup(chain_df, spot_price: float, strategy_name: str,
                         strategy_score: float, liquidity_score: float) -> dict:
    """Choose liquid legs and calculate a quote-aware entry range for a strategy."""
    records = _records(chain_df)
    spot = float(spot_price or 0)
    if not records or spot <= 0:
        return {"strategy_name": strategy_name, "action": "UNAVAILABLE", "available": False,
                "strategy_score": round(float(strategy_score or 0), 1), "entry_score": None,
                "message": "No usable option-chain data is available."}

    specs = {
        "Long Call": [("BUY CALL", "CALL", 1.00)],
        "Long Put": [("BUY PUT", "PUT", 1.00)],
        "Bull Call Debit Spread": [("BUY CALL", "CALL", 1.00), ("SELL CALL", "CALL", 1.05)],
        "Bear Put Debit Spread": [("BUY PUT", "PUT", 1.00), ("SELL PUT", "PUT", .95)],
        "Bull Put Credit Spread": [("SELL PUT", "PUT", .95), ("BUY PUT", "PUT", .90)],
        "Bear Call Credit Spread": [("SELL CALL", "CALL", 1.05), ("BUY CALL", "CALL", 1.10)],
        "Iron Condor": [("BUY PUT", "PUT", .90), ("SELL PUT", "PUT", .95), ("SELL CALL", "CALL", 1.05), ("BUY CALL", "CALL", 1.10)],
        "Iron Butterfly": [("BUY PUT", "PUT", .95), ("SELL PUT", "PUT", 1.00), ("SELL CALL", "CALL", 1.00), ("BUY CALL", "CALL", 1.05)],
        "Long Straddle": [("BUY CALL", "CALL", 1.00), ("BUY PUT", "PUT", 1.00)],
        "Long Strangle": [("BUY CALL", "CALL", 1.05), ("BUY PUT", "PUT", .95)],
    }
    if strategy_name == "Calendar Spread":
        near = _pick_leg(records, "CALL", spot, 14)
        far = _pick_leg(records, "CALL", spot, 35)
        return _price_setup(strategy_name, [_leg("SELL CALL", near), _leg("BUY CALL", far)], strategy_score, liquidity_score)
    spec = specs.get(strategy_name)
    if spec is None:
        return {"strategy_name": strategy_name, "action": "UNAVAILABLE", "available": False,
                "strategy_score": round(float(strategy_score or 0), 1), "entry_score": None,
                "message": "No contract-selection rule is available for this strategy."}
    first = _pick_leg(records, spec[0][1], spot * spec[0][2])
    if not first:
        return {"strategy_name": strategy_name, "action": spec[0][0], "available": False,
                "strategy_score": round(float(strategy_score or 0), 1), "entry_score": None,
                "message": "No liquid primary contract is available for this strategy."}
    expiry = first.get("expiry")
    legs = [_leg(spec[0][0], first)]
    for action, option_type, factor in spec[1:]:
        legs.append(_leg(action, _pick_leg(records, option_type, spot * factor, expiry=expiry)))

    if len(legs) == 1 and legs[0]:
        guide = build_entry_price_guide(first)
        is_sell = legs[0]["action"].startswith("SELL")
        if guide["status"] == "UNAVAILABLE":
            return {"strategy_name": strategy_name, "legs": legs, "action": legs[0]["action"], "available": False,
                    "strategy_score": round(float(strategy_score or 0), 1), "entry_score": None, "quote_status": guide["status"],
                    "message": guide["message"]}
        quote_score = 100 if guide["status"] == "TIGHT" else 75 if guide["status"] == "WORKABLE_RANGE" else 35
        return {"strategy_name": strategy_name, "legs": legs, "action": legs[0]["action"], "available": True,
                "price_type": "CREDIT" if is_sell else "DEBIT", "quote_status": guide["status"],
                "entry_start": guide["sell_start" if is_sell else "buy_start"], "entry_limit": guide["sell_floor" if is_sell else "buy_ceiling"],
                "spread_pct": guide["spread_pct"], "strategy_score": round(float(strategy_score or 0), 1),
                "entry_score": round(float(strategy_score or 0) * .65 + quote_score * .25 + min(float(liquidity_score or 0), 100) * .10, 1),
                "message": guide["message"]}
    return _price_setup(strategy_name, legs, strategy_score, liquidity_score)
