from __future__ import annotations
import pandas as pd
import yfinance as yf
from .config import PEER_MAP, SECTOR_PEERS
from .utils import safe_float, safe_str, fmt_num


def get_peers(ticker: str, sector: str, n: int = 4) -> list:
    """
    Return a list of peer tickers for comparison.
    First checks PEER_MAP, then falls back to SECTOR_PEERS.
    Excludes the ticker itself. Returns up to n peers.
    """
    t = ticker.upper()
    candidates = []

    # Check direct peer map first
    if t in PEER_MAP:
        candidates = [p for p in PEER_MAP[t] if p != t]

    # Fallback to sector peers
    if not candidates and sector:
        for sec_key, sec_peers in SECTOR_PEERS.items():
            if sec_key.lower() in sector.lower() or sector.lower() in sec_key.lower():
                candidates = [p for p in sec_peers if p != t]
                break

    # Further fallback: general Technology peers
    if not candidates:
        candidates = [p for p in SECTOR_PEERS.get("Technology", []) if p != t]

    return candidates[:n]


def fetch_peer_data(peers: list) -> pd.DataFrame:
    """
    Fetch fundamental data for a list of peer tickers from Yahoo Finance.
    Returns a DataFrame with one row per peer.
    """
    rows = []
    for p in peers:
        row = {"ticker": p}
        try:
            info = yf.Ticker(p).info or {}
        except Exception:
            info = {}

        for field, key in [
            ("trailingPE", "trailingPE"),
            ("revenueGrowth", "revenueGrowth"),
            ("profitMargins", "profitMargins"),
            ("returnOnEquity", "returnOnEquity"),
            ("marketCap", "marketCap"),
            ("dividendYield", "dividendYield"),
        ]:
            try:
                row[field] = safe_float(info.get(key))
            except Exception:
                row[field] = None

        # Normalise percentages
        for pct_field in ["revenueGrowth", "profitMargins", "returnOnEquity", "dividendYield"]:
            v = row.get(pct_field)
            if v is not None and abs(v) < 5:
                row[pct_field] = v * 100

        rows.append(row)

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


def peer_summary(ticker: str, ticker_data: dict, peers_df: pd.DataFrame) -> str:
    """
    Generate a 3-4 sentence plain-English comparison of the ticker vs peers.
    """
    if peers_df is None or peers_df.empty:
        return (
            f"Peer comparison data is not available for {ticker.upper()} right now. "
            "It is always a good idea to compare a company against similar businesses "
            "before making any investment decision."
        )

    company_name = safe_str(
        ticker_data.get("company_name") or ticker_data.get("long_name"), default=ticker.upper()
    )
    t = ticker.upper()

    # Key comparison metrics
    my_pe = safe_float(ticker_data.get("trailing_pe"))
    my_pm = safe_float(ticker_data.get("profit_margin"))
    my_rg = safe_float(ticker_data.get("revenue_growth"))
    my_roe = safe_float(ticker_data.get("roe"))

    # Peer averages
    peer_pe_avg = None
    peer_pm_avg = None
    peer_rg_avg = None
    peer_roe_avg = None

    try:
        pes = peers_df["trailingPE"].dropna()
        if not pes.empty:
            peer_pe_avg = safe_float(pes.mean())
    except Exception:
        pass

    try:
        pms = peers_df["profitMargins"].dropna()
        if not pms.empty:
            peer_pm_avg = safe_float(pms.mean())
    except Exception:
        pass

    try:
        rgs = peers_df["revenueGrowth"].dropna()
        if not rgs.empty:
            peer_rg_avg = safe_float(rgs.mean())
    except Exception:
        pass

    try:
        roes = peers_df["returnOnEquity"].dropna()
        if not roes.empty:
            peer_roe_avg = safe_float(roes.mean())
    except Exception:
        pass

    peer_names = ", ".join(peers_df["ticker"].tolist())
    sentences = [
        f"Compared to similar companies in the same industry ({peer_names}), here is how {company_name} stacks up."
    ]

    # PE comparison
    if my_pe is not None and peer_pe_avg is not None and my_pe > 0 and peer_pe_avg > 0:
        if my_pe < peer_pe_avg * 0.85:
            pe_note = f"cheaper than its peers on a price-to-earnings basis (PE: {fmt_num(my_pe,1)} vs peer average {fmt_num(peer_pe_avg,1)})"
        elif my_pe > peer_pe_avg * 1.15:
            pe_note = f"more expensive than its peers on a price-to-earnings basis (PE: {fmt_num(my_pe,1)} vs peer average {fmt_num(peer_pe_avg,1)})"
        else:
            pe_note = f"priced similarly to its peers on a PE basis (PE: {fmt_num(my_pe,1)} vs peer average {fmt_num(peer_pe_avg,1)})"
        sentences.append(f"{company_name} appears {pe_note}.")

    # Profitability comparison
    if my_pm is not None and peer_pm_avg is not None:
        if my_pm > peer_pm_avg * 1.1:
            sentences.append(
                f"Its profit margin of {fmt_num(my_pm,1)}% is above the peer average of {fmt_num(peer_pm_avg,1)}%, "
                f"suggesting it runs a more profitable business than most of its competitors."
            )
        elif my_pm < peer_pm_avg * 0.9:
            sentences.append(
                f"Its profit margin of {fmt_num(my_pm,1)}% is below the peer average of {fmt_num(peer_pm_avg,1)}%, "
                f"which means it keeps less profit from each dollar of revenue than typical peers."
            )
        else:
            sentences.append(
                f"Its profit margin of {fmt_num(my_pm,1)}% is roughly in line with the peer average of {fmt_num(peer_pm_avg,1)}%."
            )

    # Growth comparison
    if my_rg is not None and peer_rg_avg is not None:
        if my_rg > peer_rg_avg + 5:
            sentences.append(
                f"Revenue is growing faster than most peers ({fmt_num(my_rg,1)}% vs {fmt_num(peer_rg_avg,1)}% average), "
                f"which is a positive sign."
            )
        elif my_rg < peer_rg_avg - 5:
            sentences.append(
                f"Revenue growth of {fmt_num(my_rg,1)}% is lagging behind the peer average of {fmt_num(peer_rg_avg,1)}%, "
                f"worth watching to see if it closes the gap."
            )

    if len(sentences) == 1:
        sentences.append(
            "Not enough data was available to make a detailed comparison, "
            "but it is always worth comparing a company to its closest competitors before investing."
        )

    return " ".join(sentences)
