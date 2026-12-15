"""
Signal Backtest — historical accuracy of predictive signals.

For each signal type, scans through past 90 days of data,
finds every day the signal fired, and checks the 5-day forward return.
Returns win rate, avg return, and per-signal stats.
"""
import pandas as pd
import numpy as np
from app.shared.utils import safe_float


def _ema(s, p):
    return s.ewm(span=p, adjust=False).mean()

def _rsi(s, p=14):
    d = s.diff()
    g = d.clip(lower=0).ewm(com=p-1, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(com=p-1, adjust=False).mean()
    return 100 - (100 / (1 + g / l.replace(0, np.nan)))

def _macd_cross(close):
    macd = _ema(close, 12) - _ema(close, 26)
    sig  = macd.ewm(span=9, adjust=False).mean()
    return (macd > sig) & (macd.shift(1) <= sig.shift(1))

def _ema_cross(close):
    e9, e21 = _ema(close, 9), _ema(close, 21)
    return (e9 > e21) & (e9.shift(1) <= e21.shift(1))

def _vol_surge(close, volume):
    avg20 = volume.rolling(20).mean()
    high20 = close.rolling(20).max()
    return (volume > avg20 * 2) & (close >= high20 * 0.97)

def _rsi_recovery(close):
    rsi = _rsi(close)
    return (rsi >= 35) & (rsi.shift(1) < 35)

def _support_bounce(close):
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    prev  = close.shift(1)
    bounced = close > prev * 1.005
    touch20 = (prev <= sma20 * 1.01) & (prev >= sma20 * 0.97)
    touch50 = (prev <= sma50 * 1.01) & (prev >= sma50 * 0.97)
    return bounced & (touch20 | touch50)


SIGNAL_DETECTORS = {
    "EMA Cross":     _ema_cross,
    "MACD Cross":    lambda c, v: _macd_cross(c),
    "Volume Surge":  _vol_surge,
    "RSI Recovery":  lambda c, v: _rsi_recovery(c),
    "Support Bounce":lambda c, v: _support_bounce(c),
}


def backtest_signals(df: pd.DataFrame, forward_days: int = 5, lookback_days: int = 90) -> list[dict]:
    """
    For each signal, find every firing in the past `lookback_days` bars,
    compute `forward_days` return, aggregate stats.
    """
    if df.empty or len(df) < lookback_days + forward_days:
        return []

    close  = df["Close"]
    volume = df["Volume"]
    window = df.iloc[-(lookback_days + forward_days):]
    wclose = window["Close"]
    wvol   = window["Volume"]

    results = []
    for sig_name, detector in SIGNAL_DETECTORS.items():
        try:
            fired = detector(wclose, wvol).fillna(False)
        except Exception:
            continue

        trades = []
        i = 0
        while i < len(fired) - forward_days:
            if fired.iloc[i]:
                entry = safe_float(wclose.iloc[i])
                exit_ = safe_float(wclose.iloc[i + forward_days])
                if entry > 0:
                    fwd_ret = (exit_ / entry - 1) * 100
                    trades.append(fwd_ret)
                    i += forward_days
                    continue
            i += 1

        if not trades:
            results.append({
                "signal": sig_name, "occurrences": 0,
                "win_rate": None, "avg_return": None,
                "avg_win": None, "avg_loss": None, "best": None, "worst": None,
                "trade_returns": [],
            })
            continue

        wins  = [t for t in trades if t > 0]
        losses= [t for t in trades if t <= 0]
        results.append({
            "signal":      sig_name,
            "occurrences": len(trades),
            "win_rate":    round(len(wins) / len(trades) * 100, 1),
            "avg_return":  round(sum(trades) / len(trades), 2),
            "avg_win":     round(sum(wins) / len(wins), 2) if wins else 0,
            "avg_loss":    round(sum(losses) / len(losses), 2) if losses else 0,
            "best":        round(max(trades), 2),
            "worst":       round(min(trades), 2),
            "trade_returns": trades,
        })

    return results


def backtest_universe(tickers: list, forward_days: int = 5) -> pd.DataFrame:
    """
    Run backtest across multiple tickers, aggregate by signal.
    """
    from app.shared.data_sources import get_daily_history

    all_trades: dict[str, list] = {sig: [] for sig in SIGNAL_DETECTORS}
    tickers_with_signal: dict[str, set] = {sig: set() for sig in SIGNAL_DETECTORS}

    for ticker in tickers:
        try:
            df = get_daily_history(ticker, period="1y")
            if df.empty or len(df) < 120:
                continue
            results = backtest_signals(df, forward_days=forward_days, lookback_days=200)
            for r in results:
                if r["occurrences"] > 0:
                    all_trades[r["signal"]].extend(r.get("trade_returns", []))
                    tickers_with_signal[r["signal"]].add(ticker)
        except Exception:
            pass

    rows = []
    for sig, returns in all_trades.items():
        if not returns:
            continue
        wins = [r for r in returns if r > 0]
        rows.append({
            "Signal":        sig,
            "Tickers Tested": len(tickers_with_signal[sig]),
            "Signal Occurrences": len(returns),
            "Win Rate %":    round(len(wins) / len(returns) * 100, 1),
            "Avg 5D Return": round(sum(returns) / len(returns), 2),
            "Best":          round(max(returns), 2),
            "Worst":         round(min(returns), 2),
        })

    return pd.DataFrame(rows).sort_values("Win Rate %", ascending=False) if rows else pd.DataFrame()
