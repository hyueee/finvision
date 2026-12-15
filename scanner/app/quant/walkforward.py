"""Rolling historical signal validation with strict past-only indicators.

The strategies are fixed rules, so this is not parameter optimization. History is
split into non-overlapping evaluation windows; each window receives only prior
bars as indicator warm-up. Overlapping positions in the same symbol are skipped.
"""
import pandas as pd
import numpy as np
from app.shared.data_sources import get_daily_history
from app.shared.utils import safe_float
from app.validation.costs import CostModel, simulate_round_trip


# ─── Indicator Helpers ────────────────────────────────────────────────────────

def _ema(s, p):
    return s.ewm(span=p, adjust=False).mean()

def _rsi_series(s, p=14):
    d = s.diff()
    g = d.clip(lower=0).ewm(com=p-1, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(com=p-1, adjust=False).mean()
    return 100 - (100 / (1 + g / l.replace(0, np.nan)))


# ─── Signal Definitions ───────────────────────────────────────────────────────

def _ema_cross_signal(df):
    e9, e21 = _ema(df["Close"], 9), _ema(df["Close"], 21)
    return (e9 > e21) & (e9.shift(1) <= e21.shift(1))

def _macd_cross_signal(df):
    macd = _ema(df["Close"], 12) - _ema(df["Close"], 26)
    sig  = macd.ewm(span=9, adjust=False).mean()
    return (macd > sig) & (macd.shift(1) <= sig.shift(1))

def _vol_surge_signal(df):
    avg20 = df["Volume"].rolling(20).mean()
    h20   = df["Close"].rolling(20).max()
    return (df["Volume"] > avg20 * 2.0) & (df["Close"] >= h20 * 0.97)

def _rsi_bounce_signal(df):
    rsi = _rsi_series(df["Close"])
    return (rsi >= 35) & (rsi.shift(1) < 35)

def _pullback_to_sma_signal(df):
    sma20 = df["Close"].rolling(20).mean()
    close = df["Close"]
    prev  = close.shift(1)
    touch = (prev <= sma20 * 1.01) & (prev >= sma20 * 0.97)
    bounce= close > prev * 1.005
    return touch & bounce

def _bb_squeeze_signal(df):
    mid = df["Close"].rolling(20).mean()
    std = df["Close"].rolling(20).std(ddof=0)
    width = ((mid + 2*std) - (mid - 2*std)) / mid * 100
    was_tight = width.shift(3) < 8
    expanding = width > width.shift(1)
    up_bar = df["Close"] > df["Close"].shift(1)
    return was_tight & expanding & up_bar


STRATEGIES = {
    "EMA Cross (9/21)":    _ema_cross_signal,
    "MACD Cross":          _macd_cross_signal,
    "Volume Surge":        _vol_surge_signal,
    "RSI Bounce (<35)":    _rsi_bounce_signal,
    "Pullback to SMA20":   _pullback_to_sma_signal,
    "BB Squeeze Breakout": _bb_squeeze_signal,
}


# ─── Performance Metrics ──────────────────────────────────────────────────────

def _wilson_interval(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    p = wins / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = z * np.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return max(0.0, center - margin) * 100, min(1.0, center + margin) * 100


def _bootstrap_edge_interval(signal_returns: list, baseline_returns: list,
                             samples: int = 1000) -> tuple[float | None, float | None]:
    if len(signal_returns) < 5 or len(baseline_returns) < 5:
        return None, None
    rng = np.random.default_rng(42)
    signal = np.asarray(signal_returns, dtype=float)
    baseline = np.asarray(baseline_returns, dtype=float)
    edges = np.empty(samples)
    for i in range(samples):
        s = rng.choice(signal, size=len(signal), replace=True).mean()
        b = rng.choice(baseline, size=len(baseline), replace=True).mean()
        edges[i] = s - b
    lo, hi = np.percentile(edges, [2.5, 97.5])
    return round(float(lo), 3), round(float(hi), 3)


def _compute_metrics(returns: list, forward_bars: int = 5,
                     baseline_returns: list | None = None) -> dict:
    if not returns:
        return {}

    n      = len(returns)
    wins   = [r for r in returns if r > 0]
    losses = [r for r in returns if r <= 0]
    # Annualized trade-return Sharpe using the selected holding period.
    mean_r = np.mean(returns)
    std_r  = np.std(returns, ddof=1) if n > 1 else 0.0001
    sharpe = (mean_r / std_r) * np.sqrt(252 / max(1, forward_bars)) if std_r > 0 else 0

    # Max drawdown from equity curve
    equity = np.cumprod(1 + np.array(returns) / 100)
    running_max = np.maximum.accumulate(equity)
    drawdowns = (equity - running_max) / running_max * 100
    max_dd = float(drawdowns.min()) if len(drawdowns) > 0 else 0
    compounded = float((equity[-1] - 1) * 100) if len(equity) else 0

    # Profit factor
    gross_win  = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = gross_win / gross_loss if gross_loss > 0 else float("inf")

    win_lo, win_hi = _wilson_interval(len(wins), n)
    baseline_returns = baseline_returns or []
    baseline_avg = float(np.mean(baseline_returns)) if baseline_returns else None
    edge = float(mean_r - baseline_avg) if baseline_avg is not None else None
    edge_lo, edge_hi = _bootstrap_edge_interval(returns, baseline_returns)
    if n < 30:
        evidence = "INSUFFICIENT_SAMPLE"
    elif edge_lo is not None and edge_lo > 0 and mean_r > 0:
        evidence = "POSITIVE_EVIDENCE"
    elif edge_hi is not None and edge_hi < 0:
        evidence = "NEGATIVE_EVIDENCE"
    else:
        evidence = "INCONCLUSIVE"

    return {
        "trades":         n,
        "win_rate":       round(len(wins) / n * 100, 1),
        "win_rate_ci_low": round(win_lo, 1),
        "win_rate_ci_high": round(win_hi, 1),
        "avg_return":     round(mean_r, 2),
        "avg_win":        round(np.mean(wins),   2) if wins   else 0,
        "avg_loss":       round(np.mean(losses),  2) if losses else 0,
        "total_return":   round(compounded, 2),
        "sharpe":         round(sharpe, 2),
        "max_drawdown":   round(max_dd, 2),
        "profit_factor":  round(profit_factor, 2) if profit_factor != float("inf") else 999,
        "best_trade":     round(max(returns), 2),
        "worst_trade":    round(min(returns), 2),
        "baseline_avg_return": round(baseline_avg, 2) if baseline_avg is not None else None,
        "edge_vs_baseline": round(edge, 2) if edge is not None else None,
        "edge_ci_low": edge_lo,
        "edge_ci_high": edge_hi,
        "evidence_status": evidence,
    }


def evaluate_history(df: pd.DataFrame, signal_fn, forward_bars: int = 5,
                     n_windows: int = 6, warmup_bars: int = 60,
                     cost_model: CostModel | None = None,
                     order_notional: float = 10_000.0) -> dict:
    """Evaluate a fixed signal on non-overlapping, past-warmed time windows."""
    if df is None or df.empty or len(df) < warmup_bars + forward_bars + n_windows:
        return {"trades": [], "rejections": [], "baseline_returns": [], "window_stats": []}

    usable = len(df) - warmup_bars
    window_size = max(1, usable // n_windows)
    trades: list[dict] = []
    rejections: list[dict] = []
    baseline_returns: list[float] = []
    window_stats: list[dict] = []
    next_eligible = warmup_bars
    baseline_next_eligible = warmup_bars

    for window in range(n_windows):
        start = warmup_bars + window * window_size
        end = len(df) if window == n_windows - 1 else min(len(df), start + window_size)
        context_start = max(0, start - warmup_bars)
        context = df.iloc[context_start:end]
        try:
            signals = signal_fn(context).fillna(False)
        except Exception:
            continue

        window_returns = []
        for global_pos in range(start, end):
            exit_pos = global_pos + forward_bars
            if exit_pos >= len(df):
                break

            # Unconditional, non-overlapping reference return for the same window.
            if global_pos >= baseline_next_eligible:
                base_entry = safe_float(df["Close"].iloc[global_pos])
                base_exit = safe_float(df["Close"].iloc[exit_pos])
                if base_entry > 0:
                    adv = None
                    if "Volume" in df.columns:
                        start_adv = max(0, global_pos - 19)
                        adv = float((df["Close"].iloc[start_adv:global_pos + 1] * df["Volume"].iloc[start_adv:global_pos + 1]).mean())
                    baseline_fill = simulate_round_trip(
                        base_entry, base_exit, order_notional=order_notional,
                        holding_days=forward_bars, avg_daily_dollar_volume=adv,
                        model=cost_model,
                    )
                    if baseline_fill.get("fill_status") == "FILLED":
                        baseline_returns.append(baseline_fill["net_return_pct"])
                    baseline_next_eligible = exit_pos

            local_pos = global_pos - context_start
            if global_pos < next_eligible or local_pos >= len(signals) or not bool(signals.iloc[local_pos]):
                continue
            entry = safe_float(df["Close"].iloc[global_pos])
            exit_ = safe_float(df["Close"].iloc[exit_pos])
            if entry <= 0:
                continue
            adv = None
            if "Volume" in df.columns:
                start_adv = max(0, global_pos - 19)
                adv = float((df["Close"].iloc[start_adv:global_pos + 1] * df["Volume"].iloc[start_adv:global_pos + 1]).mean())
            fill = simulate_round_trip(
                entry, exit_, order_notional=order_notional,
                holding_days=forward_bars, avg_daily_dollar_volume=adv,
                model=cost_model,
            )
            if fill.get("fill_status") != "FILLED":
                rejections.append({
                    "entry_date": df.index[global_pos], "window": window + 1,
                    "reason": fill.get("fill_status"),
                    "participation_rate": fill.get("participation_rate"),
                })
                next_eligible = exit_pos
                continue
            ret = fill["net_return_pct"]
            trades.append({
                "entry_date": df.index[global_pos], "exit_date": df.index[exit_pos],
                "entry_price": entry, "exit_price": exit_,
                "gross_return_pct": fill["gross_return_pct"],
                "cost_pct": fill["round_trip_cost_pct"],
                "return_pct": ret, "window": window + 1,
                "order_notional": order_notional,
                "avg_daily_dollar_volume": adv,
                "participation_rate": fill.get("participation_rate"),
            })
            window_returns.append(ret)
            next_eligible = exit_pos

        if window_returns:
            metrics = _compute_metrics(window_returns, forward_bars)
            window_stats.append({"window": window + 1, **metrics})

    return {"trades": trades, "rejections": rejections, "baseline_returns": baseline_returns, "window_stats": window_stats}


# ─── Single-Symbol Backtest ───────────────────────────────────────────────────

def backtest_symbol(symbol: str, strategy_name: str,
                    forward_bars: int = 5,
                    train_bars: int = 180,
                    test_bars:  int = 60) -> dict:
    """
    Walk-forward backtest for one symbol and one strategy.
    Uses last (train_bars + test_bars) of history.
    Signals fired in the test window → compute forward returns.
    Returns performance metrics dict.
    """
    df = get_daily_history(symbol, period="2y")
    if df.empty or len(df) < train_bars + test_bars + forward_bars:
        return {"error": f"Not enough data for {symbol}"}

    signal_fn = STRATEGIES.get(strategy_name)
    if not signal_fn:
        return {"error": f"Unknown strategy: {strategy_name}"}

    validation_df = df.iloc[-(train_bars + test_bars + forward_bars):]
    evaluated = evaluate_history(
        validation_df, signal_fn, forward_bars=forward_bars,
        n_windows=1, warmup_bars=train_bars,
    )
    returns = [trade["return_pct"] for trade in evaluated["trades"]]
    metrics = _compute_metrics(returns, forward_bars, evaluated["baseline_returns"])
    metrics["symbol"]   = symbol
    metrics["strategy"] = strategy_name
    return metrics


# ─── Universe Rolling Validation ─────────────────────────────────────────────

def run_walkforward(symbols: list, strategy_name: str,
                    forward_bars: int = 5,
                    n_windows: int = 6,
                    progress_cb=None,
                    by_sector: bool = True,
                    cost_model: CostModel | None = None,
                    order_notional: float = 10_000.0) -> dict:
    """
    Run rolling fixed-rule validation across a list of symbols.
    Aggregates non-overlapping signal outcomes and baseline comparisons.
    """
    from app.shared.sector_profiles import get_swing_sector_profile

    all_trade_records = []
    all_rejections = []
    all_baseline_returns = []
    per_symbol = []
    window_stats = []
    sector_trades: dict[str, list] = {}
    sector_baselines: dict[str, list] = {}
    validation_inputs: list[pd.DataFrame] = []

    total = len(symbols)
    for i, sym in enumerate(symbols):
        if progress_cb:
            progress_cb(i, total, sym)
        try:
            df = get_daily_history(sym, period="2y")
            if df.empty or len(df) < 100:
                continue

            # Preserve the exact fields used by every fixed rule so the run can
            # be reproduced even if the upstream provider later revises history.
            input_cols = [column for column in ["Close", "Volume"] if column in df.columns]
            input_frame = df[input_cols].reset_index().copy()
            input_frame.insert(0, "symbol", sym)
            validation_inputs.append(input_frame)

            signal_fn = STRATEGIES[strategy_name]
            evaluated = evaluate_history(
                df, signal_fn, forward_bars=forward_bars,
                n_windows=n_windows, warmup_bars=60,
                cost_model=cost_model, order_notional=order_notional,
            )
            sym_records = evaluated["trades"]
            sym_trades = [trade["return_pct"] for trade in sym_records]
            sym_baseline = evaluated["baseline_returns"]

            for trade in sym_records:
                trade.update({"symbol": sym, "strategy": strategy_name})
                all_trade_records.append(trade)
            for rejection in evaluated["rejections"]:
                rejection.update({"symbol": sym, "strategy": strategy_name})
                all_rejections.append(rejection)
            all_baseline_returns.extend(sym_baseline)
            for window_row in evaluated["window_stats"]:
                window_stats.append({"symbol": sym, **window_row})

            if sym_trades:
                sp = get_swing_sector_profile(sym)
                m = _compute_metrics(sym_trades, forward_bars, sym_baseline)
                m["avg_gross_return"] = round(float(np.mean([trade["gross_return_pct"] for trade in sym_records])), 2)
                m["avg_cost_pct"] = round(float(np.mean([trade["cost_pct"] for trade in sym_records])), 3)
                m["symbol"] = sym
                m["sector"] = sp.label
                per_symbol.append(m)
                # Accumulate by sector
                sec = sp.label
                sector_trades.setdefault(sec, []).extend(sym_trades)
                sector_baselines.setdefault(sec, []).extend(sym_baseline)

        except Exception:
            pass

    all_trade_records.sort(key=lambda trade: (trade["entry_date"], trade["symbol"]))
    all_trades = [trade["return_pct"] for trade in all_trade_records]
    aggregate = _compute_metrics(all_trades, forward_bars, all_baseline_returns)
    if all_trade_records:
        aggregate["avg_gross_return"] = round(float(np.mean([trade["gross_return_pct"] for trade in all_trade_records])), 2)
        aggregate["avg_cost_pct"] = round(float(np.mean([trade["cost_pct"] for trade in all_trade_records])), 3)
    aggregate["capacity_rejections"] = len(all_rejections)
    aggregate["symbols_tested"] = len(per_symbol)
    aggregate["strategy"]       = strategy_name
    aggregate["forward_bars"]   = forward_bars

    # Per-sector aggregate
    sector_agg = []
    for sec, trades in sector_trades.items():
        m = _compute_metrics(trades, forward_bars, sector_baselines.get(sec, []))
        m["sector"] = sec
        sector_agg.append(m)

    return {
        "aggregate":    aggregate,
        "per_symbol":   pd.DataFrame(per_symbol) if per_symbol else pd.DataFrame(),
        "window_stats": pd.DataFrame(window_stats) if window_stats else pd.DataFrame(),
        "sector_stats": pd.DataFrame(sector_agg).sort_values("sharpe", ascending=False) if sector_agg else pd.DataFrame(),
        "all_trades":   all_trades,
        "trade_log":    pd.DataFrame(all_trade_records) if all_trade_records else pd.DataFrame(),
        "rejection_log": pd.DataFrame(all_rejections) if all_rejections else pd.DataFrame(),
        "validation_input": pd.concat(validation_inputs, ignore_index=True) if validation_inputs else pd.DataFrame(),
        "methodology":  "POINT_IN_TIME_AWARE_COST_ADJUSTED_ROLLING_VALIDATION",
        "cost_model":   cost_model.to_dict() if cost_model else {},
        "order_notional": order_notional,
    }
