import pandas as pd
import numpy as np
from app.shared.utils import safe_float, pct_change


# ─── Core Helpers ─────────────────────────────────────────────────────────────

def _ema(series, period):
    try:
        return series.ewm(span=period, adjust=False).mean()
    except Exception:
        return pd.Series(dtype=float)


def _sma(series, period):
    try:
        return series.rolling(window=period).mean()
    except Exception:
        return pd.Series(dtype=float)


def _rsi(series, period=14):
    try:
        delta = series.diff()
        gain = delta.clip(lower=0).ewm(com=period - 1, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(com=period - 1, adjust=False).mean()
        return 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    except Exception:
        return pd.Series(dtype=float)


def _atr_series(df, period=14):
    try:
        pc = df["Close"].shift(1)
        tr = pd.concat([df["High"] - df["Low"],
                        (df["High"] - pc).abs(),
                        (df["Low"] - pc).abs()], axis=1).max(axis=1)
        return tr.ewm(com=period - 1, adjust=False).mean()
    except Exception:
        return pd.Series(dtype=float)


def _atr(df, period=14):
    s = _atr_series(df, period)
    return safe_float(s.iloc[-1]) if not s.empty else 0.0


# ─── MACD (12/26/9) ──────────────────────────────────────────────────────────

def compute_macd(series, fast=12, slow=26, signal=9):
    try:
        macd_line = series.ewm(span=fast, adjust=False).mean() - series.ewm(span=slow, adjust=False).mean()
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        hist = macd_line - signal_line

        bullish_cross = bearish_cross = False
        for i in range(-1, -4, -1):
            try:
                if macd_line.iloc[i] > signal_line.iloc[i] and macd_line.iloc[i-1] <= signal_line.iloc[i-1]:
                    bullish_cross = True; break
                if macd_line.iloc[i] < signal_line.iloc[i] and macd_line.iloc[i-1] >= signal_line.iloc[i-1]:
                    bearish_cross = True; break
            except Exception:
                pass

        return {
            "macd": round(safe_float(macd_line.iloc[-1]), 4),
            "macd_signal": round(safe_float(signal_line.iloc[-1]), 4),
            "macd_histogram": round(safe_float(hist.iloc[-1]), 4),
            "macd_bullish_cross": bullish_cross,
            "macd_bearish_cross": bearish_cross,
        }
    except Exception:
        return {"macd": 0.0, "macd_signal": 0.0, "macd_histogram": 0.0,
                "macd_bullish_cross": False, "macd_bearish_cross": False}


# ─── Bollinger Bands (20-period, 2σ) ─────────────────────────────────────────

def compute_bollinger_bands(series, period=20, std_dev=2.0):
    try:
        middle = _sma(series, period)
        std = series.rolling(period).std(ddof=0)
        upper = middle + std_dev * std
        lower = middle - std_dev * std

        lc = safe_float(series.iloc[-1])
        lu = safe_float(upper.iloc[-1])
        ll = safe_float(lower.iloc[-1])
        lm = safe_float(middle.iloc[-1])

        width = round((lu - ll) / lm * 100, 2) if lm > 0 else 10.0
        pct_b = round((lc - ll) / (lu - ll), 3) if lu != ll else 0.5

        return {"bb_upper": round(lu, 4), "bb_middle": round(lm, 4), "bb_lower": round(ll, 4),
                "bb_width_pct": width, "bb_pct_b": pct_b}
    except Exception:
        return {"bb_upper": 0.0, "bb_middle": 0.0, "bb_lower": 0.0, "bb_width_pct": 10.0, "bb_pct_b": 0.5}


# ─── ADX + Directional Indicators (14-period) ────────────────────────────────

def compute_adx(df, period=14):
    try:
        high, low, close = df["High"], df["Low"], df["Close"]
        pc = close.shift(1)
        tr = pd.concat([high - low, (high - pc).abs(), (low - pc).abs()], axis=1).max(axis=1)

        up = high.diff()
        dn = -low.diff()
        pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=high.index)
        mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=high.index)

        atr_s = tr.ewm(com=period - 1, adjust=False).mean()
        pdi = (pdm.ewm(com=period - 1, adjust=False).mean() / atr_s.replace(0, np.nan) * 100).fillna(0.0)
        mdi = (mdm.ewm(com=period - 1, adjust=False).mean() / atr_s.replace(0, np.nan) * 100).fillna(0.0)
        dx = ((pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan) * 100).fillna(0.0)
        adx = dx.ewm(com=period - 1, adjust=False).mean()

        adx_val = safe_float(adx.iloc[-1])
        pdi_val = safe_float(pdi.iloc[-1])
        mdi_val = safe_float(mdi.iloc[-1])
        return {"adx_14": round(adx_val, 1), "plus_di": round(pdi_val, 1), "minus_di": round(mdi_val, 1),
                "adx_trending": adx_val > 25, "adx_strong": adx_val > 40}
    except Exception:
        return {"adx_14": 0.0, "plus_di": 0.0, "minus_di": 0.0, "adx_trending": False, "adx_strong": False}


# ─── OBV + Divergence ────────────────────────────────────────────────────────

def compute_obv(df, trend_period=20):
    try:
        close, volume = df["Close"], df["Volume"]
        direction = close.diff().apply(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
        obv = (direction * volume).cumsum()

        if len(obv) < trend_period * 2:
            return {"obv_rising": True, "obv_bearish_divergence": False, "obv_bullish_divergence": False}

        rec_obv = safe_float(obv.iloc[-trend_period:].mean())
        pri_obv = safe_float(obv.iloc[-trend_period * 2:-trend_period].mean())
        rec_px  = safe_float(close.iloc[-trend_period:].mean())
        pri_px  = safe_float(close.iloc[-trend_period * 2:-trend_period].mean())

        return {
            "obv_rising": rec_obv > pri_obv,
            "obv_bearish_divergence": rec_px > pri_px * 1.02 and rec_obv < pri_obv,
            "obv_bullish_divergence": rec_px < pri_px * 0.98 and rec_obv > pri_obv,
        }
    except Exception:
        return {"obv_rising": True, "obv_bearish_divergence": False, "obv_bullish_divergence": False}


# ─── RSI Divergence ──────────────────────────────────────────────────────────

def detect_rsi_divergence(close_series, rsi_series, lookback=10):
    try:
        if len(close_series) < lookback * 2:
            return {"rsi_bullish_divergence": False, "rsi_bearish_divergence": False}

        rc = close_series.iloc[-lookback:]
        pc = close_series.iloc[-lookback * 2:-lookback]
        rr = rsi_series.iloc[-lookback:]
        pr = rsi_series.iloc[-lookback * 2:-lookback]

        bear = safe_float(rc.max()) > safe_float(pc.max()) and safe_float(rr.max()) < safe_float(pr.max()) - 2
        bull = safe_float(rc.min()) < safe_float(pc.min()) and safe_float(rr.min()) > safe_float(pr.min()) + 2
        return {"rsi_bearish_divergence": bear, "rsi_bullish_divergence": bull}
    except Exception:
        return {"rsi_bullish_divergence": False, "rsi_bearish_divergence": False}


# ─── Trade Setup (1.5× ATR stop, 3× ATR target, 1% risk / $10k) ──────────────

def compute_trade_setup(price, atr, account_size=10_000.0, risk_pct=0.01):
    if price <= 0 or atr <= 0:
        return {"stop_loss": 0.0, "target_1r": 0.0, "target_2r": 0.0,
                "risk_per_share": 0.0, "reward_per_share_2r": 0.0,
                "max_shares_1pct_risk": 0, "atr_pct_of_price": 0.0}
    risk = 1.5 * atr
    return {
        "stop_loss": round(price - risk, 2),
        "target_1r": round(price + risk, 2),
        "target_2r": round(price + 3.0 * atr, 2),
        "risk_per_share": round(risk, 2),
        "reward_per_share_2r": round(3.0 * atr, 2),
        "max_shares_1pct_risk": max(0, int((account_size * risk_pct) / risk)),
        "atr_pct_of_price": round(atr / price * 100, 2),
    }


# ─── Signal Confluence ────────────────────────────────────────────────────────

def compute_signal_confluence(data):
    lc  = safe_float(data.get("latest_close"))
    rsi = safe_float(data.get("rsi_14", 50))
    s20 = safe_float(data.get("sma_20"))
    s50 = safe_float(data.get("sma_50"))
    s200 = safe_float(data.get("sma_200"))
    e9  = safe_float(data.get("ema_9"))
    e21 = safe_float(data.get("ema_21"))

    sigs = []
    if s20 > 0 and lc > s20:   sigs.append("Above SMA20")
    if s50 > 0 and lc > s50:   sigs.append("Above SMA50")
    if s50 > 0 and s200 > 0 and s50 > s200: sigs.append("Golden Cross")
    if e9 > 0 and e21 > 0 and e9 > e21:     sigs.append("EMA9>EMA21")
    if data.get("adx_trending"):             sigs.append(f"ADX Trending ({data.get('adx_14',0):.0f})")
    pdi = safe_float(data.get("plus_di"))
    mdi = safe_float(data.get("minus_di"))
    if pdi > mdi and pdi > 0:              sigs.append("+DI>-DI")
    if 45 < rsi < 70:                       sigs.append(f"RSI Healthy ({rsi:.0f})")
    if data.get("macd_bullish_cross"):       sigs.append("MACD Bull Cross")
    elif safe_float(data.get("macd_histogram")) > 0: sigs.append("MACD Positive")
    if safe_float(data.get("return_20d_pct")) > 5:   sigs.append("Strong 20D")
    if safe_float(data.get("volume_ratio", 1)) > 1.5: sigs.append("High RVOL")
    if data.get("obv_rising"):               sigs.append("OBV Rising")

    warns = []
    if data.get("macd_bearish_cross"):         warns.append("MACD Bear Cross")
    if data.get("obv_bearish_divergence"):     warns.append("OBV Bear Div")
    if data.get("rsi_bearish_divergence"):     warns.append("RSI Bear Div")
    if rsi > 78:                               warns.append(f"RSI Overbought ({rsi:.0f})")
    if safe_float(data.get("adx_14")) > 25 and mdi > pdi: warns.append("ADX Bear Dir")

    net = len(sigs) - len(warns)
    tier = "HIGH" if net >= 7 else "MEDIUM" if net >= 4 else "LOW" if net >= 1 else "AGAINST"

    return {
        "signal_confluence": net,
        "confluence_signals": ", ".join(sigs),
        "conviction_tier": tier,
    }


# ─── Anchored VWAP ───────────────────────────────────────────────────────────

def compute_anchored_vwap(df: pd.DataFrame, anchor_bar: int = -60) -> dict:
    """
    Anchored VWAP from a specific bar (default: ~60 bars ago ≈ 3 months).
    Also computes VWAP from the 52-week high date.
    Returns current AVWAP value and whether price is above/below.
    """
    try:
        if len(df) < abs(anchor_bar):
            anchor_bar = -min(20, len(df) - 1)

        window = df.iloc[anchor_bar:]
        typical = (window["High"] + window["Low"] + window["Close"]) / 3
        avwap = (typical * window["Volume"]).cumsum() / window["Volume"].cumsum()
        last_avwap = safe_float(avwap.iloc[-1])
        last_close = safe_float(df["Close"].iloc[-1])

        # 52w high date anchored VWAP
        high_52w_idx = df["High"].iloc[-252:].idxmax() if len(df) >= 252 else df["High"].idxmax()
        try:
            loc = df.index.get_loc(high_52w_idx)
            anchor_52w = df.iloc[loc:]
            typ_52w = (anchor_52w["High"] + anchor_52w["Low"] + anchor_52w["Close"]) / 3
            avwap_52w = (typ_52w * anchor_52w["Volume"]).cumsum() / anchor_52w["Volume"].cumsum()
            avwap_52w_val = safe_float(avwap_52w.iloc[-1])
        except Exception:
            avwap_52w_val = 0.0

        return {
            "avwap_3m":        round(last_avwap, 4),
            "avwap_52w_high":  round(avwap_52w_val, 4),
            "above_avwap_3m":  last_close > last_avwap,
            "above_avwap_52w": last_close > avwap_52w_val if avwap_52w_val > 0 else None,
        }
    except Exception:
        return {"avwap_3m": 0.0, "avwap_52w_high": 0.0, "above_avwap_3m": False, "above_avwap_52w": None}


# ─── Main Metrics ─────────────────────────────────────────────────────────────

def compute_swing_metrics(df: pd.DataFrame) -> dict:
    result = {k: 0.0 for k in [
        "latest_close", "prev_close", "daily_return_pct", "return_5d_pct",
        "return_20d_pct", "return_60d_pct", "volume", "avg_volume_20d", "avg_volume_50d",
        "volume_ratio", "rsi_14", "atr_14", "sma_20", "sma_50", "sma_200",
        "ema_9", "ema_21", "high_20d", "low_20d", "high_52w", "low_52w",
        "pct_from_20d_high", "pct_from_20d_low", "pct_from_52w_high", "pct_from_52w_low",
        "pct_vs_sma50", "pct_vs_sma200",
        "macd", "macd_signal", "macd_histogram",
        "bb_upper", "bb_middle", "bb_lower", "bb_width_pct", "bb_pct_b",
        "adx_14", "plus_di", "minus_di",
        "stop_loss", "target_1r", "target_2r",
        "risk_per_share", "reward_per_share_2r", "max_shares_1pct_risk", "atr_pct_of_price",
    ]}
    result.update({"rsi_14": 50.0, "volume_ratio": 1.0, "bb_pct_b": 0.5, "bb_width_pct": 10.0,
                   "macd_bullish_cross": False, "macd_bearish_cross": False,
                   "adx_trending": False, "adx_strong": False,
                   "obv_rising": True, "obv_bearish_divergence": False, "obv_bullish_divergence": False,
                   "rsi_bullish_divergence": False, "rsi_bearish_divergence": False})

    if df.empty or len(df) < 5:
        return result

    close = df["Close"]
    vol   = df["Volume"]
    last  = safe_float(close.iloc[-1])
    prev  = safe_float(close.iloc[-2]) if len(close) >= 2 else 0.0

    result["latest_close"] = last
    result["prev_close"]   = prev
    result["daily_return_pct"] = round(pct_change(last, prev), 2)
    result["volume"] = safe_float(vol.iloc[-1])

    def _ret(n):
        return round(pct_change(last, safe_float(close.iloc[-(n+1)])), 2) if len(close) >= n + 1 else 0.0

    result["return_5d_pct"]  = _ret(5)
    result["return_20d_pct"] = _ret(20)
    result["return_60d_pct"] = _ret(60)

    avg20 = safe_float(vol.iloc[:-1].rolling(20).mean().iloc[-1]) if len(vol) > 20 else safe_float(vol.mean())
    avg50 = safe_float(vol.iloc[:-1].rolling(50).mean().iloc[-1]) if len(vol) > 50 else safe_float(vol.mean())
    result["avg_volume_20d"] = avg20
    result["avg_volume_50d"] = avg50
    result["volume_ratio"]   = round(last and avg20 and result["volume"] / avg20 or 1.0, 2) if avg20 > 0 else 1.0

    rsi_s = _rsi(close, 14)
    if not rsi_s.empty:
        result["rsi_14"] = round(safe_float(rsi_s.iloc[-1], 50.0), 1)

    atr_val = _atr(df, 14)
    result["atr_14"] = round(atr_val, 4)

    for period, key in [(20, "sma_20"), (50, "sma_50"), (200, "sma_200")]:
        if len(close) >= period:
            result[key] = round(safe_float(_sma(close, period).iloc[-1]), 4)

    if result["sma_50"]  > 0: result["pct_vs_sma50"]  = round(pct_change(last, result["sma_50"]),  2)
    if result["sma_200"] > 0: result["pct_vs_sma200"] = round(pct_change(last, result["sma_200"]), 2)

    for period, hk, lk, hpk, lpk in [
        (20,  "high_20d",  "low_20d",  "pct_from_20d_high",  "pct_from_20d_low"),
        (252, "high_52w",  "low_52w",  "pct_from_52w_high",  "pct_from_52w_low"),
    ]:
        n = min(period, len(df))
        h = safe_float(df["High"].iloc[-n:].max())
        l = safe_float(df["Low"].iloc[-n:].min())
        result[hk]  = h
        result[lk]  = l
        result[hpk] = round(pct_change(last, h), 2) if h > 0 else 0.0
        result[lpk] = round(pct_change(last, l), 2) if l > 0 else 0.0

    for period, key in [(9, "ema_9"), (21, "ema_21")]:
        s = _ema(close, period)
        if not s.empty:
            result[key] = round(safe_float(s.iloc[-1]), 4)

    result.update(compute_macd(close))
    result.update(compute_bollinger_bands(close))
    if len(df) >= 28:
        result.update(compute_adx(df))
    result.update(compute_obv(df))
    if not rsi_s.empty:
        result.update(detect_rsi_divergence(close, rsi_s))
    result.update(compute_trade_setup(last, atr_val))
    result.update(compute_anchored_vwap(df))

    return result
