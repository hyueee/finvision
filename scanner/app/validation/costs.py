"""Configurable transaction-cost, capacity, and round-trip fill simulation."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import sqrt


@dataclass(frozen=True)
class CostModel:
    commission_bps: float = 0.0
    half_spread_bps: float = 5.0
    slippage_bps: float = 5.0
    base_market_impact_bps: float = 2.0
    impact_at_limit_bps: float = 10.0
    fixed_commission_per_order: float = 0.0
    minimum_commission_per_order: float = 0.0
    annual_borrow_bps: float = 0.0
    max_adv_participation: float = 0.05

    def __post_init__(self):
        numeric = asdict(self)
        if any(value < 0 for value in numeric.values()):
            raise ValueError("Cost assumptions cannot be negative.")
        if not 0 < self.max_adv_participation <= 1:
            raise ValueError("max_adv_participation must be in (0, 1].")

    def to_dict(self) -> dict:
        return asdict(self)


def simulate_round_trip(entry_price: float, exit_price: float, *,
                        order_notional: float = 10_000.0,
                        holding_days: int = 5,
                        avg_daily_dollar_volume: float | None = None,
                        side: str = "LONG",
                        model: CostModel | None = None) -> dict:
    """Simulate a filled or capacity-rejected round trip in percentage terms."""
    model = model or CostModel(
        commission_bps=0, half_spread_bps=0, slippage_bps=0,
        base_market_impact_bps=0, impact_at_limit_bps=0,
    )
    if entry_price <= 0 or exit_price <= 0 or order_notional <= 0:
        return {"fill_status": "REJECTED_INVALID_INPUT"}

    side = side.upper()
    if side not in {"LONG", "SHORT"}:
        raise ValueError("side must be LONG or SHORT")

    participation = None
    if avg_daily_dollar_volume and avg_daily_dollar_volume > 0:
        participation = order_notional / avg_daily_dollar_volume
        if participation > model.max_adv_participation:
            return {
                "fill_status": "REJECTED_CAPACITY",
                "participation_rate": participation,
                "max_adv_participation": model.max_adv_participation,
            }

    impact_bps = model.base_market_impact_bps
    if participation is not None:
        fraction_of_limit = min(1.0, participation / model.max_adv_participation)
        impact_bps += model.impact_at_limit_bps * sqrt(fraction_of_limit)

    quantity = order_notional / entry_price
    exit_notional = quantity * exit_price
    gross_pnl = quantity * (exit_price - entry_price) * (1 if side == "LONG" else -1)
    gross_return_pct = gross_pnl / order_notional * 100

    variable_bps = (
        model.commission_bps + model.half_spread_bps
        + model.slippage_bps + impact_bps
    )
    entry_cost = order_notional * variable_bps / 10_000
    exit_cost = exit_notional * variable_bps / 10_000
    per_order_fixed = max(model.fixed_commission_per_order, model.minimum_commission_per_order)
    fixed_cost = per_order_fixed * 2
    borrow_cost = (
        order_notional * model.annual_borrow_bps / 10_000 * max(0, holding_days) / 365
        if side == "SHORT" else 0.0
    )
    total_cost = entry_cost + exit_cost + fixed_cost + borrow_cost
    net_pnl = gross_pnl - total_cost

    return {
        "fill_status": "FILLED",
        "side": side,
        "quantity": quantity,
        "participation_rate": participation,
        "gross_return_pct": gross_return_pct,
        "net_return_pct": net_pnl / order_notional * 100,
        "round_trip_cost_pct": total_cost / order_notional * 100,
        "total_cost": total_cost,
        "impact_bps_per_side": impact_bps,
        "variable_bps_per_side": variable_bps,
        "borrow_cost": borrow_cost,
    }
