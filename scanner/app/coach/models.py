from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AnalysisRequest:
    ticker: str
    # No mode — the coach is always beginner-friendly


@dataclass
class CoachingSection:
    title: str
    raw_data: dict
    simple_explanation: str
    why_it_matters: str
    beginner_reflection: str
    coaching_questions: list
    analogy: str = ""


@dataclass
class ScoreBreakdown:
    business_quality_score: float = 0.0
    growth_score: float = 0.0
    valuation_score: float = 0.0
    financial_strength_score: float = 0.0
    profitability_score: float = 0.0
    event_risk_score: float = 0.0
    total_score: float = 0.0
    signal_quality: str = "D"
    rating_label: str = ""


@dataclass
class AnalysisReport:
    ticker: str
    company_name: str
    stock_category: str
    total_score: float
    signal_quality: str
    rating_label: str
    sections: dict
    final_verdict: str
    questions_to_ask_yourself: list
    markdown_report: str = ""
    generated_at: str = ""
