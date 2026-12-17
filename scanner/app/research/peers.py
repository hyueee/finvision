from __future__ import annotations

from typing import List, Optional

import pandas as pd
import yfinance as yf

from .config import PEER_MAP, SECTOR_PEERS
from .utils import safe_float, fmt_pct, fmt_num, fmt_money


def get_peers(ticker: str, sector: str, n: int = 5) -> List[str]:
    ticker_upper = ticker.upper()

    # Check direct peer map first
    if ticker_upper in PEER_MAP:
        peers = [p for p in PEER_MAP[ticker_upper] if p != ticker_upper]
        return peers[:n]

    # Fallback to sector peers
    sector_list = SECTOR_PEERS.get(sector, [])
    peers = [p for p in sector_list if p != ticker_upper]
    return peers[:n]


def _safe_info(fn, sym):
    try:
        return fn(sym) or {}
    except Exception:
        return {}


def fetch_peer_data(peers: List[str]) -> pd.DataFrame:
    if not peers:
        return pd.DataFrame()

    from app.shared.data_sources import get_ticker_info
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(8, len(peers))) as pool:  # cached a day on disk
        infos = dict(zip(peers, pool.map(lambda p: _safe_info(get_ticker_info, p), peers)))

    rows = []
    for peer in peers:
        row: dict = {"ticker": peer}
        try:
            info = infos.get(peer) or {}
            row["marketCap"] = safe_float(info.get("marketCap"))
            row["trailingPE"] = safe_float(info.get("trailingPE"))
            raw_rev_growth = safe_float(info.get("revenueGrowth"))
            row["revenueGrowth"] = (raw_rev_growth * 100.0) if raw_rev_growth is not None and abs(raw_rev_growth) < 5 else raw_rev_growth
            raw_pm = safe_float(info.get("profitMargins"))
            row["profitMargins"] = (raw_pm * 100.0) if raw_pm is not None and abs(raw_pm) < 5 else raw_pm
            raw_roe = safe_float(info.get("returnOnEquity"))
            row["returnOnEquity"] = (raw_roe * 100.0) if raw_roe is not None and abs(raw_roe) < 5 else raw_roe
            raw_dy = safe_float(info.get("dividendYield"))
            row["dividendYield"] = (raw_dy * 100.0) if raw_dy is not None and abs(raw_dy) < 5 else raw_dy
        except Exception:
            row["marketCap"] = None
            row["trailingPE"] = None
            row["revenueGrowth"] = None
            row["profitMargins"] = None
            row["returnOnEquity"] = None
            row["dividendYield"] = None
        rows.append(row)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df.set_index("ticker", inplace=True)
    return df


def peer_comparison(ticker: str, ticker_data: dict, peers_df: pd.DataFrame) -> str:
    if peers_df is None or peers_df.empty:
        return (
            f"Peer comparison data is not available for {ticker.upper()}. "
            "This may be due to network limitations or an absence of mapped peers for this sector."
        )

    name = ticker_data.get("long_name") or ticker_data.get("company_name") or ticker.upper()
    sector = ticker_data.get("sector", "its sector")
    parts = []

    valid_peers = peers_df.dropna(how="all")
    peer_count = len(valid_peers)
    partial = peer_count < len(peers_df)

    parts.append(
        f"{name} is compared against {peer_count} peer{'s' if peer_count != 1 else ''} in the {sector} space"
        + (" (partial peer data available)." if partial else ".")
    )

    # PE comparison
    try:
        t_pe = safe_float(ticker_data.get("trailing_pe"))
        peer_pe_series = peers_df["trailingPE"].dropna()
        if t_pe is not None and not peer_pe_series.empty:
            avg_pe = peer_pe_series.mean()
            if t_pe < avg_pe * 0.85:
                parts.append(
                    f"On a trailing P/E basis ({fmt_num(t_pe)}x vs peer average {fmt_num(avg_pe)}x), "
                    f"{name} appears relatively undervalued compared to peers."
                )
            elif t_pe > avg_pe * 1.15:
                parts.append(
                    f"The trailing P/E of {fmt_num(t_pe)}x is above the peer average of {fmt_num(avg_pe)}x, "
                    f"suggesting a valuation premium is priced in."
                )
            else:
                parts.append(
                    f"P/E of {fmt_num(t_pe)}x is broadly in line with the peer group average of {fmt_num(avg_pe)}x."
                )
    except Exception:
        pass

    # Margin comparison
    try:
        t_pm = safe_float(ticker_data.get("profit_margins")) or safe_float(ticker_data.get("profit_margin"))
        peer_pm_series = peers_df["profitMargins"].dropna()
        if t_pm is not None and not peer_pm_series.empty:
            # Normalise ticker margin if decimal
            if abs(t_pm) < 5:
                t_pm = t_pm * 100.0
            avg_pm = peer_pm_series.mean()
            if t_pm > avg_pm + 3:
                parts.append(
                    f"Net profit margin of {fmt_pct(t_pm)} is above the peer average of {fmt_pct(avg_pm)}, "
                    f"pointing to stronger profitability."
                )
            elif t_pm < avg_pm - 3:
                parts.append(
                    f"Net profit margin of {fmt_pct(t_pm)} trails the peer average of {fmt_pct(avg_pm)}, "
                    f"indicating a profitability gap to close."
                )
    except Exception:
        pass

    # Revenue growth
    try:
        t_rg = safe_float(ticker_data.get("revenue_growth"))
        peer_rg_series = peers_df["revenueGrowth"].dropna()
        if t_rg is not None and not peer_rg_series.empty:
            if abs(t_rg) < 5:
                t_rg = t_rg * 100.0
            avg_rg = peer_rg_series.mean()
            if t_rg > avg_rg + 5:
                parts.append(
                    f"Revenue growth of {fmt_pct(t_rg)} outpaces the peer group average of {fmt_pct(avg_rg)}, a positive differentiation."
                )
            elif t_rg < avg_rg - 5:
                parts.append(
                    f"Revenue growth of {fmt_pct(t_rg)} lags behind the peer average of {fmt_pct(avg_rg)}."
                )
    except Exception:
        pass

    if partial:
        parts.append("Note: some peer metrics could not be retrieved and were excluded from averages.")

    return " ".join(parts)
