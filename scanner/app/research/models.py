from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime


@dataclass
class ResearchRequest:
    ticker: Optional[str] = None
    mode: Optional[str] = None
    peer_tickers: Optional[List[str]] = None


@dataclass
class EventInfo:
    has_upcoming_earnings: Optional[bool] = None
    earnings_date: Optional[str] = None
    days_to_earnings: Optional[int] = None
    event_tag: Optional[str] = None
    event_note: Optional[str] = None


@dataclass
class FilingInfo:
    cik: Optional[str] = None
    latest_10k_url: Optional[str] = None
    latest_10q_url: Optional[str] = None
    latest_8k_url: Optional[str] = None
    recent_filings_summary: Optional[str] = None
    filing_count: Optional[int] = None


@dataclass
class ScoreBreakdown:
    quality_score: Optional[float] = None
    growth_score: Optional[float] = None
    valuation_score: Optional[float] = None
    balance_sheet_score: Optional[float] = None
    profitability_score: Optional[float] = None
    event_score: Optional[float] = None
    total_score: Optional[float] = None
    signal_quality: Optional[str] = None
    mode_used: Optional[str] = None


@dataclass
class CompanySnapshot:
    # Identity
    ticker: Optional[str] = None
    company_name: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    country: Optional[str] = None
    currency: Optional[str] = None
    exchange: Optional[str] = None
    long_business_summary: Optional[str] = None

    # Market / Price
    current_price: Optional[float] = None
    market_cap: Optional[float] = None
    beta: Optional[float] = None
    fifty_two_week_high: Optional[float] = None
    fifty_two_week_low: Optional[float] = None
    daily_return_pct: Optional[float] = None
    shares_outstanding: Optional[float] = None

    # Trend / Technical
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    ema_21: Optional[float] = None
    rsi_14: Optional[float] = None
    atr_14: Optional[float] = None
    return_20d_pct: Optional[float] = None
    return_60d_pct: Optional[float] = None
    return_1y_pct: Optional[float] = None
    pct_vs_sma50: Optional[float] = None
    pct_vs_sma200: Optional[float] = None
    pct_from_52w_high: Optional[float] = None
    pct_from_52w_low: Optional[float] = None

    # Fundamentals — Growth
    revenue: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    trailing_eps: Optional[float] = None
    forward_eps: Optional[float] = None

    # Fundamentals — Margins
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    profit_margin: Optional[float] = None

    # Fundamentals — Returns
    roe: Optional[float] = None
    roa: Optional[float] = None

    # Fundamentals — Cash
    free_cash_flow: Optional[float] = None
    operating_cash_flow: Optional[float] = None

    # Balance Sheet
    total_cash: Optional[float] = None
    total_debt: Optional[float] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    quick_ratio: Optional[float] = None

    # Valuation
    trailing_pe: Optional[float] = None
    forward_pe: Optional[float] = None
    peg_ratio: Optional[float] = None
    price_to_book: Optional[float] = None
    price_to_sales: Optional[float] = None
    ev_to_ebitda: Optional[float] = None

    # Dividend
    dividend_yield: Optional[float] = None
    payout_ratio: Optional[float] = None

    # Analyst
    target_mean_price: Optional[float] = None
    analyst_count: Optional[int] = None

    # Events
    has_upcoming_earnings: Optional[bool] = None
    earnings_date: Optional[str] = None
    days_to_earnings: Optional[int] = None
    event_tag: Optional[str] = None

    # Scoring
    quality_score: Optional[float] = None
    growth_score: Optional[float] = None
    valuation_score: Optional[float] = None
    balance_sheet_score: Optional[float] = None
    profitability_score: Optional[float] = None
    event_score: Optional[float] = None
    total_score: Optional[float] = None
    signal_quality: Optional[str] = None
    mode_used: Optional[str] = None

    # Research / Classification
    investment_bucket: Optional[str] = None
    strategy_hint: Optional[str] = None
    thesis: Optional[str] = None
    investment_note: Optional[str] = None
    signal_regime: Optional[str] = None
    caution_flags: Optional[List[str]] = field(default=None)
    caution_note: Optional[str] = None

    # Filings
    cik: Optional[str] = None
    latest_10k_url: Optional[str] = None
    latest_10q_url: Optional[str] = None
    latest_8k_url: Optional[str] = None
    recent_filings_summary: Optional[str] = None
    filing_count: Optional[int] = None

    # Report generation meta
    report_generated_at: Optional[str] = None
    report_mode: Optional[str] = None


@dataclass
class ResearchReport:
    snapshot: Optional[CompanySnapshot] = None
    markdown_text: Optional[str] = None
    txt_text: Optional[str] = None
    generated_at: Optional[str] = None
    mode: Optional[str] = None
