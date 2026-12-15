"""
Candlestick pattern detection — last 1-3 bars.
Returns a list of patterns found and their bullish/bearish bias.
Used for entry/exit timing on top of existing signal scoring.
"""
import pandas as pd
from app.shared.utils import safe_float


def _body(o, c): return abs(c - o)
def _upper_wick(o, c, h): return h - max(o, c)
def _lower_wick(o, c, l): return min(o, c) - l
def _is_bull(o, c): return c > o
def _is_bear(o, c): return c < o
def _range(h, l): return max(h - l, 1e-10)


def detect_candlestick_patterns(df: pd.DataFrame) -> list[dict]:
    """
    Detect candlestick patterns in the last 3 bars.
    Returns list of {name, bias, description, strength} dicts.
    """
    if len(df) < 3:
        return []

    patterns = []

    # Last 3 candles
    bars = []
    for i in [-3, -2, -1]:
        try:
            bars.append({
                'o': safe_float(df['Open'].iloc[i]),
                'h': safe_float(df['High'].iloc[i]),
                'l': safe_float(df['Low'].iloc[i]),
                'c': safe_float(df['Close'].iloc[i]),
            })
        except Exception:
            return []

    b2, b1, b0 = bars[0], bars[1], bars[2]  # 3 bars ago, 2 bars ago, latest

    o0, h0, l0, c0 = b0['o'], b0['h'], b0['l'], b0['c']
    o1, h1, l1, c1 = b1['o'], b1['h'], b1['l'], b1['c']
    o2, h2, l2, c2 = b2['o'], b2['h'], b2['l'], b2['c']

    rng0 = _range(h0, l0)
    body0 = _body(o0, c0)
    uw0   = _upper_wick(o0, c0, h0)
    lw0   = _lower_wick(o0, c0, l0)

    body1 = _body(o1, c1)
    rng1  = _range(h1, l1)

    # ── Single-Bar Patterns ───────────────────────────────────────────────────

    # Doji: body < 10% of range
    if body0 < rng0 * 0.10:
        patterns.append({
            "name": "Doji",
            "bias": "neutral",
            "description": "Open ≈ Close — indecision. In a downtrend = potential reversal. In uptrend = pause.",
            "strength": 1,
        })

    # Hammer (bullish): small body near top, long lower wick ≥ 2× body, little upper wick
    if _is_bull(o0, c0) and lw0 >= body0 * 2.0 and uw0 <= body0 * 0.5 and body0 > 0:
        patterns.append({
            "name": "Hammer",
            "bias": "bullish",
            "description": "Long lower wick = sellers pushed price down but buyers fought back. Potential reversal if at support.",
            "strength": 2,
        })

    # Shooting Star (bearish): small body near bottom, long upper wick ≥ 2× body
    if _is_bear(o0, c0) and uw0 >= body0 * 2.0 and lw0 <= body0 * 0.5 and body0 > 0:
        patterns.append({
            "name": "Shooting Star",
            "bias": "bearish",
            "description": "Price surged intraday but sellers overwhelmed — bears taking control. Warning at resistance.",
            "strength": 2,
        })

    # Marubozu (strong candle): body ≥ 90% of range, very little wick
    if body0 >= rng0 * 0.90:
        bias = "bullish" if _is_bull(o0, c0) else "bearish"
        patterns.append({
            "name": f"{'Bullish' if bias == 'bullish' else 'Bearish'} Marubozu",
            "bias": bias,
            "description": "Powerful directional candle with no wick — one side in complete control all session.",
            "strength": 3,
        })

    # ── Two-Bar Patterns ─────────────────────────────────────────────────────

    # Bullish Engulfing: yesterday bearish, today bullish body fully engulfs
    if (_is_bear(o1, c1) and _is_bull(o0, c0) and
            o0 <= c1 and c0 >= o1 and body0 > body1):
        patterns.append({
            "name": "Bullish Engulfing",
            "bias": "bullish",
            "description": "Today's green candle completely swallows yesterday's red — buyers overwhelmed sellers. Strong reversal signal.",
            "strength": 3,
        })

    # Bearish Engulfing: yesterday bullish, today bearish body fully engulfs
    if (_is_bull(o1, c1) and _is_bear(o0, c0) and
            o0 >= c1 and c0 <= o1 and body0 > body1):
        patterns.append({
            "name": "Bearish Engulfing",
            "bias": "bearish",
            "description": "Today's red candle completely swallows yesterday's green — sellers overwhelmed buyers. Strong reversal warning.",
            "strength": 3,
        })

    # Bullish Harami: large bearish candle, then small bullish body inside it
    if (_is_bear(o1, c1) and _is_bull(o0, c0) and
            o0 > c1 and c0 < o1 and body0 < body1 * 0.5):
        patterns.append({
            "name": "Bullish Harami",
            "bias": "bullish",
            "description": "Small green candle inside a large red — selling pressure slowing. Early reversal hint.",
            "strength": 1,
        })

    # ── Three-Bar Patterns ────────────────────────────────────────────────────

    # Morning Star (bullish reversal): bearish + small body (star) + bullish
    if (_is_bear(o2, c2) and
            _body(o1, c1) < rng1 * 0.3 and  # small middle candle
            _is_bull(o0, c0) and
            c0 > (o2 + c2) / 2):  # closes above midpoint of first candle
        patterns.append({
            "name": "Morning Star",
            "bias": "bullish",
            "description": "3-candle reversal: sell-off → pause → recovery above midpoint. One of the most reliable bullish reversal signals.",
            "strength": 4,
        })

    # Evening Star (bearish reversal): bullish + small body + bearish
    if (_is_bull(o2, c2) and
            _body(o1, c1) < rng1 * 0.3 and
            _is_bear(o0, c0) and
            c0 < (o2 + c2) / 2):
        patterns.append({
            "name": "Evening Star",
            "bias": "bearish",
            "description": "3-candle topping: rally → pause → selloff below midpoint. Strong reversal warning at highs.",
            "strength": 4,
        })

    # Three White Soldiers: 3 consecutive bullish candles, each closing higher
    if (_is_bull(o2, c2) and _is_bull(o1, c1) and _is_bull(o0, c0) and
            c0 > c1 > c2 and o1 > o2 and o0 > o1):
        patterns.append({
            "name": "Three White Soldiers",
            "bias": "bullish",
            "description": "Three consecutive strong green candles — sustained buying pressure. Very bullish momentum signal.",
            "strength": 4,
        })

    # Three Black Crows: 3 consecutive bearish candles, each closing lower
    if (_is_bear(o2, c2) and _is_bear(o1, c1) and _is_bear(o0, c0) and
            c0 < c1 < c2 and o1 < o2 and o0 < o1):
        patterns.append({
            "name": "Three Black Crows",
            "bias": "bearish",
            "description": "Three consecutive strong red candles — sustained selling pressure. Very bearish warning.",
            "strength": 4,
        })

    return patterns
