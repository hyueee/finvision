from __future__ import annotations

import requests
from typing import Optional

from .models import FilingInfo

_HEADERS = {
    "User-Agent": "FinVisionResearch research@finvision.app",
    "Accept-Encoding": "gzip, deflate",
}
_TIMEOUT = 5
_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
_EDGAR_FILING_BASE = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type={form}&dateb=&owner=include&count=5"


def _get_cik(ticker: str) -> Optional[str]:
    try:
        resp = requests.get(_TICKERS_URL, headers=_HEADERS, timeout=_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        ticker_upper = ticker.upper()
        for _, entry in data.items():
            if isinstance(entry, dict) and entry.get("ticker", "").upper() == ticker_upper:
                cik_raw = str(entry.get("cik_str", "")).strip()
                if cik_raw:
                    return cik_raw
        return None
    except Exception:
        return None


def _pad_cik(cik: str) -> str:
    return cik.zfill(10)


def _build_accession_url(cik: str, accession_number: str) -> str:
    acc_no_dashes = accession_number.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc_no_dashes}/"


def _get_submissions(cik: str) -> Optional[dict]:
    try:
        padded = _pad_cik(cik)
        url = _SUBMISSIONS_URL.format(cik=padded)
        resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def fetch_sec_filings(ticker: str) -> FilingInfo:
    info = FilingInfo()

    cik = _get_cik(ticker)
    if not cik:
        info.recent_filings_summary = "CIK not found — may be a non-US listed security or ticker not registered with SEC EDGAR."
        return info

    info.cik = cik

    submissions = _get_submissions(cik)
    if not submissions:
        info.recent_filings_summary = f"CIK found ({cik}) but could not retrieve submission data from EDGAR."
        return info

    try:
        recent = submissions.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accession_numbers = recent.get("accessionNumber", [])
        filing_dates = recent.get("filingDate", [])
        descriptions = recent.get("primaryDocument", [])

        if not forms:
            info.recent_filings_summary = "No recent filings found in EDGAR submissions."
            return info

        info.filing_count = len(forms)

        # Find latest of each type
        found_10k = False
        found_10q = False
        found_8k = False

        for i, form in enumerate(forms):
            acc = accession_numbers[i] if i < len(accession_numbers) else None
            if not acc:
                continue
            filing_url = _build_accession_url(cik, acc)
            if form == "10-K" and not found_10k:
                info.latest_10k_url = filing_url
                found_10k = True
            elif form == "10-Q" and not found_10q:
                info.latest_10q_url = filing_url
                found_10q = True
            elif form == "8-K" and not found_8k:
                info.latest_8k_url = filing_url
                found_8k = True
            if found_10k and found_10q and found_8k:
                break

        # Build summary of last 5 filings
        summary_lines = []
        for i in range(min(5, len(forms))):
            form = forms[i]
            fd = filing_dates[i] if i < len(filing_dates) else "unknown date"
            desc = descriptions[i] if i < len(descriptions) else ""
            summary_lines.append(f"{form} — filed {fd}" + (f" ({desc})" if desc else ""))

        info.recent_filings_summary = "\n".join(summary_lines) if summary_lines else "No recent filings summary available."

        # EDGAR browse links as fallback if direct links missing
        if not info.latest_10k_url:
            info.latest_10k_url = _EDGAR_FILING_BASE.format(cik=cik, form="10-K")
        if not info.latest_10q_url:
            info.latest_10q_url = _EDGAR_FILING_BASE.format(cik=cik, form="10-Q")
        if not info.latest_8k_url:
            info.latest_8k_url = _EDGAR_FILING_BASE.format(cik=cik, form="8-K")

    except Exception as e:
        info.recent_filings_summary = f"Error parsing EDGAR filings: {str(e)}"

    return info
