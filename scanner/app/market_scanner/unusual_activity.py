import pandas as pd
import logging
from app.market_scanner.utils import safe_float

log = logging.getLogger(__name__)


def detect_unusual_activity(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detect unusual trading activity in the scan DataFrame.

    Adds two columns to rows where a signal is detected:
        unusual_signal:      signal name (str or None)
        unusual_explanation: plain-English sentence (str or None)

    Signal priority (highest wins):
        1. BREAKOUT_WITH_VOLUME
        2. GAP_STRENGTH
        3. GAP_WEAKNESS
        4. UNUSUAL_VOLUME_UP
        5. UNUSUAL_VOLUME_DOWN

    Returns the full DataFrame with the two new columns populated.
    """
    if df.empty:
        df["unusual_signal"] = None
        df["unusual_explanation"] = None
        return df

    result = df.copy()

    for col in ["pct_from_20d_high", "volume_ratio", "daily_return_pct"]:
        if col not in result.columns:
            result[col] = None
        result[col] = pd.to_numeric(result[col], errors="coerce")

    signals = []
    explanations = []

    for _, row in result.iterrows():
        pct_from_high  = safe_float(row.get("pct_from_20d_high"))
        vol_ratio      = safe_float(row.get("volume_ratio"))
        daily_ret      = safe_float(row.get("daily_return_pct"))
        ticker         = row.get("ticker", "?")

        signal = None
        explanation = None

        # Priority 1: Breakout with volume
        if (
            pct_from_high is not None and pct_from_high >= -2.0
            and vol_ratio  is not None and vol_ratio >= 1.5
            and daily_ret  is not None and daily_ret > 1.5
        ):
            signal = "BREAKOUT_WITH_VOLUME"
            explanation = (
                f"{ticker} is trading near its 20-day high with "
                f"{vol_ratio:.1f}x normal volume and a {daily_ret:+.1f}% gain today — "
                "a potential breakout worth watching."
            )

        # Priority 2: Gap up
        elif (
            daily_ret is not None and daily_ret > 3.0
            and vol_ratio is not None and vol_ratio >= 1.5
        ):
            signal = "GAP_STRENGTH"
            explanation = (
                f"{ticker} gapped up {daily_ret:+.1f}% today on {vol_ratio:.1f}x normal volume — "
                "unusual upside activity that may reflect new positive information."
            )

        # Priority 3: Gap down
        elif (
            daily_ret is not None and daily_ret < -3.0
            and vol_ratio is not None and vol_ratio >= 1.5
        ):
            signal = "GAP_WEAKNESS"
            explanation = (
                f"{ticker} dropped {daily_ret:+.1f}% today on {vol_ratio:.1f}x normal volume — "
                "significant selling pressure detected."
            )

        # Priority 4: Unusual volume up (less dramatic)
        elif (
            vol_ratio is not None and vol_ratio >= 2.0
            and daily_ret is not None and daily_ret > 0
        ):
            signal = "UNUSUAL_VOLUME_UP"
            explanation = (
                f"{ticker} is trading at {vol_ratio:.1f}x its normal volume with a "
                f"{daily_ret:+.1f}% gain — elevated buying interest noted."
            )

        # Priority 5: Unusual volume down
        elif (
            vol_ratio is not None and vol_ratio >= 2.0
            and daily_ret is not None and daily_ret < -1.5
        ):
            signal = "UNUSUAL_VOLUME_DOWN"
            explanation = (
                f"{ticker} is trading at {vol_ratio:.1f}x its normal volume with a "
                f"{daily_ret:+.1f}% decline — elevated selling pressure noted."
            )

        signals.append(signal)
        explanations.append(explanation)

    result["unusual_signal"] = signals
    result["unusual_explanation"] = explanations

    detected = sum(s is not None for s in signals)
    log.info(f"detect_unusual_activity: {detected} unusual signals found in {len(result)} tickers.")

    return result
