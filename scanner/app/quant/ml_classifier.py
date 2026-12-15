"""
ML Signal Classifier — ranks evidence for a >2% gain over a chosen horizon.

Uses XGBoost (falls back to sklearn GradientBoosting).
Features: all technical indicators already computed by the swing scanner.
Training: two-year history per stock, combined across the selected universe.
Validation: purged chronological holdout across calendar dates.
Prediction: uncalibrated classifier score 0-100 for each stock in current scan.
"""
import pandas as pd
import numpy as np
import importlib.util
from app.shared.data_sources import get_daily_history
from app.shared.utils import safe_float

_HAS_SKLEARN = importlib.util.find_spec("sklearn") is not None
_BACKEND = "xgboost" if importlib.util.find_spec("xgboost") is not None else "sklearn_gb" if _HAS_SKLEARN else "none"


FEATURE_COLS = [
    "rsi", "macd_hist", "bb_pct_b", "volume_ratio",
    "adx", "return_20d", "return_60d", "pct_vs_sma50",
    "pct_from_52w_high", "plus_di_minus_di", "obv_rising",
    # Sector one-hot features (added during build)
    "is_tech", "is_healthcare", "is_financials", "is_energy",
    "is_consumer", "is_utilities", "is_materials", "is_industrials",
]

# Sector key → feature flag mapping
_SECTOR_FEATURES = {
    "TECH": "is_tech", "SEMICONDUCTOR": "is_tech",
    "HEALTHCARE": "is_healthcare", "PHARMA": "is_healthcare", "BIOTECH": "is_healthcare",
    "FINANCIALS": "is_financials",
    "ENERGY": "is_energy", "MATERIALS": "is_materials",
    "CONSUMER_DISC": "is_consumer", "CONSUMER_STAP": "is_consumer",
    "UTILITIES": "is_utilities", "REALESTATE": "is_utilities",
    "INDUSTRIALS": "is_industrials", "TELECOM": "is_industrials",
}


def _ema(s, p):
    return s.ewm(span=p, adjust=False).mean()

def _rsi_s(s, p=14):
    d = s.diff()
    g = d.clip(lower=0).ewm(com=p-1, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(com=p-1, adjust=False).mean()
    return 100 - (100 / (1 + g / l.replace(0, np.nan)))

def _add_sector_features(feats: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Add one-hot sector columns so the model learns sector-specific patterns."""
    from app.shared.sector_profiles import get_swing_sector_key
    key = get_swing_sector_key(symbol)
    flag = _SECTOR_FEATURES.get(key, None)
    for col in [f for f in FEATURE_COLS if f.startswith("is_")]:
        feats[col] = 1.0 if col == flag else 0.0
    return feats


def _compute_features(df: pd.DataFrame, symbol: str = "") -> pd.DataFrame:
    """Compute all ML features for every bar in df."""
    close, high, low, vol = df["Close"], df["High"], df["Low"], df["Volume"]
    n = len(df)

    feats = pd.DataFrame(index=df.index)
    feats["rsi"]         = _rsi_s(close).fillna(50)
    macd = _ema(close, 12) - _ema(close, 26)
    sig  = macd.ewm(span=9, adjust=False).mean()
    feats["macd_hist"]   = (macd - sig).fillna(0)

    mid = close.rolling(20).mean()
    std = close.rolling(20).std(ddof=0).replace(0, 1)
    bb_u = mid + 2 * std
    bb_l = mid - 2 * std
    feats["bb_pct_b"]    = ((close - bb_l) / (bb_u - bb_l)).fillna(0.5).clip(0, 1)

    avg_vol = vol.rolling(20).mean().replace(0, 1)
    feats["volume_ratio"] = (vol / avg_vol).fillna(1.0).clip(0, 10)

    # ADX
    pc = close.shift(1)
    tr = pd.concat([high-low, (high-pc).abs(), (low-pc).abs()], axis=1).max(axis=1)
    up = high.diff(); dn = -low.diff()
    pdm = pd.Series(np.where((up>dn)&(up>0), up, 0.0), index=high.index)
    mdm = pd.Series(np.where((dn>up)&(dn>0), dn, 0.0), index=high.index)
    atr_s = tr.ewm(com=13, adjust=False).mean()
    pdi = (pdm.ewm(com=13, adjust=False).mean() / atr_s.replace(0,np.nan) * 100).fillna(0)
    mdi = (mdm.ewm(com=13, adjust=False).mean() / atr_s.replace(0,np.nan) * 100).fillna(0)
    dx  = ((pdi-mdi).abs() / (pdi+mdi).replace(0,np.nan) * 100).fillna(0)
    feats["adx"]             = dx.ewm(com=13, adjust=False).mean().fillna(20)
    feats["plus_di_minus_di"]= (pdi - mdi).fillna(0)

    # Returns
    feats["return_20d"]  = close.pct_change(20).fillna(0) * 100
    feats["return_60d"]  = close.pct_change(60).fillna(0) * 100

    # SMA positions
    sma50  = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    h52    = close.rolling(252).max()
    feats["pct_vs_sma50"]      = ((close / sma50  - 1) * 100).fillna(0)
    feats["pct_from_52w_high"] = ((close / h52    - 1) * 100).fillna(0)

    # OBV trend
    direction = close.diff().apply(lambda x: 1 if x > 0 else (-1 if x < 0 else 0))
    obv = (direction * vol).cumsum()
    obv_ma = obv.rolling(20).mean()
    feats["obv_rising"] = (obv > obv_ma).astype(float).fillna(0.5)

    return feats.dropna()


def _build_training_data(symbols: list, forward_bars: int = 5,
                          threshold_pct: float = 2.0) -> tuple:
    """
    For each symbol, compute features for every bar + forward return label.
    Label = 1 if forward_bars return > threshold_pct%, else 0.
    Returns (X, y) arrays.
    """
    X_all, y_all = [], []
    for sym in symbols:
        try:
            df = get_daily_history(sym, period="2y")
            if df.empty or len(df) < 100:
                continue
            feats = _compute_features(df, sym)
            feats = _add_sector_features(feats, sym)
            close = df["Close"].reindex(feats.index)
            fwd = close.shift(-forward_bars) / close - 1
            fwd = fwd * 100
            # Preserve unknown future outcomes. Comparing NaN to the threshold
            # would otherwise silently turn the final bars into false negatives.
            valid = feats.index.intersection(fwd[fwd.notna()].index)
            if len(valid) < 20:
                continue
            X_all.append(feats.loc[valid])
            y_all.append((fwd.loc[valid] > threshold_pct).astype(int))
        except Exception:
            pass

    if not X_all:
        return None, None
    return pd.concat(X_all), pd.concat(y_all)


def train_and_predict(train_symbols: list, predict_symbols: list,
                      forward_bars: int = 5,
                      progress_cb=None) -> dict:
    """
    Train ML model on train_symbols, predict probability for predict_symbols.
    Returns: model_stats, predictions_df.
    """
    if not _HAS_SKLEARN and _BACKEND == "none":
        return {"error": "scikit-learn not installed. Run: pip install scikit-learn"}

    from sklearn.metrics import roc_auc_score, accuracy_score, brier_score_loss

    if progress_cb:
        progress_cb(0, 3, "Building training data...")
    X_train, y_train = _build_training_data(train_symbols, forward_bars)
    if X_train is None:
        return {"error": "Not enough training data."}

    # Purged chronological split across the whole universe. A gap equal to the
    # forecast horizon prevents training labels from reaching into test dates.
    dates = pd.DatetimeIndex(pd.to_datetime(X_train.index)).tz_localize(None)
    unique_dates = dates.unique().sort_values()
    if len(unique_dates) < forward_bars * 3:
        return {"error": "Not enough unique dates for purged chronological validation."}
    split_pos = max(forward_bars + 1, int(len(unique_dates) * 0.80))
    split_pos = min(split_pos, len(unique_dates) - 1)
    test_start = unique_dates[split_pos]
    train_end = unique_dates[max(0, split_pos - forward_bars)]
    train_mask = dates < train_end
    test_mask = dates >= test_start
    X_tr, X_te = X_train.loc[train_mask], X_train.loc[test_mask]
    y_tr, y_te = y_train.loc[train_mask], y_train.loc[test_mask]
    if len(X_tr) < 100 or len(X_te) < 30 or y_tr.nunique() < 2 or y_te.nunique() < 2:
        return {"error": "Chronological train/test samples are insufficient or contain only one class."}

    if progress_cb:
        progress_cb(1, 3, "Training model...")
    try:
        if _BACKEND == "xgboost":
            import xgboost as xgb
            model = xgb.XGBClassifier(
                n_estimators=200, max_depth=4, learning_rate=0.05,
                subsample=0.8, colsample_bytree=0.8,
                eval_metric="logloss", use_label_encoder=False,
                verbosity=0,
            )
        else:
            from sklearn.ensemble import GradientBoostingClassifier
            model = GradientBoostingClassifier(n_estimators=200, max_depth=3, learning_rate=0.05)

        model.fit(X_tr[FEATURE_COLS], y_tr)

        # Evaluate
        y_pred_prob = model.predict_proba(X_te[FEATURE_COLS])[:, 1]
        y_pred = (y_pred_prob > 0.5).astype(int)
        auc   = round(roc_auc_score(y_te, y_pred_prob), 3)
        acc   = round(accuracy_score(y_te, y_pred) * 100, 1)
        positive_rate = float(y_te.mean())
        baseline = round(max(positive_rate, 1 - positive_rate) * 100, 1)
        brier = round(float(brier_score_loss(y_te, y_pred_prob)), 4)

        # Feature importance
        if _BACKEND == "xgboost":
            importance = dict(zip(FEATURE_COLS, model.feature_importances_))
        else:
            importance = dict(zip(FEATURE_COLS, model.feature_importances_))
        importance = {k: round(float(v) * 100, 1) for k, v in
                      sorted(importance.items(), key=lambda x: -x[1])}

    except Exception as e:
        return {"error": str(e)}

    if progress_cb:
        progress_cb(2, 3, "Generating predictions...")

    # Predict on current state of predict_symbols
    preds = []
    for sym in predict_symbols:
        try:
            from app.shared.sector_profiles import get_swing_sector_profile, get_swing_sector_key
            df = get_daily_history(sym, period="1y")
            if df.empty or len(df) < 60:
                continue
            feats = _compute_features(df, sym)
            feats = _add_sector_features(feats, sym)
            if feats.empty:
                continue
            # Ensure all expected feature cols exist
            for col in FEATURE_COLS:
                if col not in feats.columns:
                    feats[col] = 0.0
            latest = feats[FEATURE_COLS].iloc[[-1]]
            prob   = float(model.predict_proba(latest)[0, 1])
            sp  = get_swing_sector_profile(sym)
            preds.append({
                "Symbol":       sym,
                "Sector":       sp.label,
                "ML Score %":   round(prob * 100, 1),
                "Signal":       "HIGH_MODEL_SCORE" if prob > 0.60 else "RESEARCH" if prob > 0.45 else "LOW_MODEL_SCORE",
                "RSI":          round(float(feats["rsi"].iloc[-1]), 1),
                "Vol Ratio":    round(float(feats["volume_ratio"].iloc[-1]), 2),
                "Return 20D %": round(float(feats["return_20d"].iloc[-1]), 2),
            })
        except Exception:
            pass

    pred_df = pd.DataFrame(preds).sort_values("ML Score %", ascending=False) if preds else pd.DataFrame()

    return {
        "model_backend":   _BACKEND,
        "train_samples":   len(X_train),
        "test_samples":    len(X_te),
        "accuracy_pct":    acc,
        "auc_roc":         auc,
        "baseline_pct":    baseline,
        "brier_score":     brier,
        "test_start_date": str(pd.Timestamp(test_start).date()),
        "train_end_date":  str(pd.Timestamp(train_end).date()),
        "feature_importance": importance,
        "predictions":     pred_df,
        "lift":            round(acc - baseline, 1),
        "score_type":      "UNCALIBRATED_CLASSIFIER_SCORE",
    }
