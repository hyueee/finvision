"""Resilient market-news aggregation from public RSS metadata and Yahoo.

Only headline metadata and short publisher-provided summaries are retained. Full
articles remain on the original publisher's site.
"""
from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlparse

import pandas as pd
import requests


_HEADERS = {
    "User-Agent": "FinVision/1.0 market-research dashboard (headline metadata reader)",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9,*/*;q=0.5",
}
_SAFE_SCHEMES = {"http", "https"}
_COLUMNS = [
    "published_at_utc", "headline", "publisher", "link", "summary",
    "ticker", "feed", "region", "article_id",
]


def _clean_text(value, limit: int | None = None) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit].rstrip() if limit and len(text) > limit else text


def _safe_url(value) -> str:
    url = str(value or "").strip()
    try:
        return url if urlparse(url).scheme.lower() in _SAFE_SCHEMES else ""
    except Exception:
        return ""


def _published_utc(value) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            # Yahoo has used both seconds and milliseconds.
            seconds = float(value) / 1000 if float(value) > 10_000_000_000 else float(value)
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        dt = parsedate_to_datetime(str(value))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except Exception:
        try:
            stamp = pd.Timestamp(value)
            stamp = stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp.tz_convert("UTC")
            return stamp.to_pydatetime()
        except Exception:
            return None


def _article_id(headline: str, publisher: str, link: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", headline.lower()).strip()
    seed = f"{normalized}|{publisher.lower().strip()}|{link}".encode("utf-8")
    return hashlib.sha256(seed).hexdigest()[:20]


def _rss_url(*, query: str | None = None, region: str = "US") -> str:
    region = region.upper()
    if region == "MY":
        locale = "hl=en-MY&gl=MY&ceid=MY:en"
    else:
        locale = "hl=en-US&gl=US&ceid=US:en"
    if query:
        return f"https://news.google.com/rss/search?q={quote_plus(query)}&{locale}"
    return f"https://news.google.com/rss/headlines/section/topic/BUSINESS?{locale}"


def _fetch_rss(url: str, *, feed: str, region: str, ticker: str = "",
               timeout: float = 12) -> tuple[list[dict], str | None]:
    try:
        response = requests.get(url, headers=_HEADERS, timeout=timeout)
        response.raise_for_status()
        root = ET.fromstring(response.content)
        rows = []
        for item in root.findall(".//item"):
            source_node = item.find("source")
            headline = _clean_text(item.findtext("title"), 500)
            publisher = _clean_text(source_node.text if source_node is not None else "Unknown", 120)
            link = _safe_url(item.findtext("link"))
            published = _published_utc(item.findtext("pubDate"))
            if not headline or not link or published is None:
                continue
            summary = _clean_text(item.findtext("description"), 600)
            rows.append({
                "published_at_utc": published, "headline": headline,
                "publisher": publisher, "link": link, "summary": summary,
                "ticker": ticker, "feed": feed, "region": region,
                "article_id": _article_id(headline, publisher, link),
            })
        return rows, None
    except Exception as exc:
        return [], f"{feed}: {type(exc).__name__}: {exc}"


def _nested(record: dict, *paths, default=None):
    for path in paths:
        value = record
        try:
            for key in path.split("."):
                value = value[key]
            if value not in (None, ""):
                return value
        except (KeyError, TypeError):
            continue
    return default


def _fetch_yahoo(symbol: str, count: int = 20) -> tuple[list[dict], str | None]:
    try:
        import yfinance as yf

        records = yf.Ticker(symbol).get_news(count=count, tab="news") or []
        rows = []
        for record in records:
            content = record.get("content", record) if isinstance(record, dict) else {}
            headline = _clean_text(_nested(content, "title", default=""), 500)
            publisher = _clean_text(
                _nested(content, "provider.displayName", "publisher", default="Yahoo Finance"), 120
            )
            link = _safe_url(_nested(
                content, "canonicalUrl.url", "clickThroughUrl.url", "link", default=""
            ))
            published = _published_utc(_nested(
                content, "pubDate", "displayTime", "providerPublishTime", default=None
            ))
            if not headline or not link or published is None:
                continue
            rows.append({
                "published_at_utc": published, "headline": headline,
                "publisher": publisher, "link": link,
                "summary": _clean_text(_nested(content, "summary", "description", default=""), 600),
                "ticker": symbol, "feed": "Yahoo ticker news", "region": "MY" if symbol.endswith(".KL") else "US",
                "article_id": _article_id(headline, publisher, link),
            })
        return rows, None
    except Exception as exc:
        return [], f"Yahoo {symbol}: {type(exc).__name__}: {exc}"


def fetch_latest_news(*, symbols: list[str] | None = None,
                      query: str = "", regions: list[str] | None = None,
                      lookback_days: int = 7, max_items: int = 200,
                      yahoo_per_symbol: int = 12) -> tuple[pd.DataFrame, list[str]]:
    """Return deduplicated, newest-first headline metadata and isolated feed errors."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=max(1, int(lookback_days)))
    regions = [str(region).upper() for region in (regions or ["US", "MY"])]
    symbols = list(dict.fromkeys(
        str(symbol).strip().upper() for symbol in (symbols or []) if str(symbol).strip()
    ))
    rows: list[dict] = []
    errors: list[str] = []

    for region in regions:
        if region not in {"US", "MY"}:
            continue
        rss_rows, error = _fetch_rss(
            _rss_url(query=query or None, region=region),
            feed=f"Google News {'search' if query else 'business'}", region=region,
        )
        rows.extend(rss_rows)
        if error:
            errors.append(error)

    for symbol in symbols:
        yahoo_rows, error = _fetch_yahoo(symbol, yahoo_per_symbol)
        rows.extend(yahoo_rows)
        if error:
            errors.append(error)
        # RSS is a fallback and adds publishers Yahoo may not surface.
        rss_rows, rss_error = _fetch_rss(
            _rss_url(query=f'"{symbol}" stock', region="MY" if symbol.endswith(".KL") else "US"),
            feed="Google News ticker search",
            region="MY" if symbol.endswith(".KL") else "US", ticker=symbol,
        )
        rows.extend(rss_rows)
        if rss_error:
            errors.append(rss_error)

    if not rows:
        return pd.DataFrame(columns=_COLUMNS), errors

    frame = pd.DataFrame(rows)
    frame["published_at_utc"] = pd.to_datetime(frame["published_at_utc"], utc=True, errors="coerce")
    frame = frame.dropna(subset=["published_at_utc", "headline", "link"])
    frame = frame[frame["published_at_utc"] >= pd.Timestamp(cutoff)]
    # Prefer the first/newest copy of syndications with equivalent normalized headlines.
    frame["headline_key"] = frame["headline"].str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
    frame = frame.sort_values("published_at_utc", ascending=False)
    frame = frame.drop_duplicates("article_id").drop_duplicates("headline_key")
    frame = frame.head(max(1, int(max_items))).drop(columns="headline_key")
    return frame[_COLUMNS].reset_index(drop=True), errors
