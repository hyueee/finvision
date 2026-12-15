"""
Sector-specific scoring profiles.

Every scoring module imports `get_sector_profile(sector, industry)` and uses
the returned SectorProfile to calibrate thresholds. This ensures that:
  - A bank scoring 11% ROE is rewarded (good for a bank)
  - A SaaS company scoring 11% ROE is penalised (low for software)
  - A REIT with 95% payout ratio is not flagged as dangerous
  - A utility growing 4% is treated as healthy, not stagnant
  - A software company with P/E 40 is treated as fair, not stretched

yfinance D/E note: returned as percentage units (MSFT=31 means 31%, not 31x).
All D/E thresholds in this file are in yfinance's percentage units.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SectorProfile:
    name: str

    # ── ROE thresholds ──────────────────────────────────────────────────────
    roe_excellent: float = 20.0   # above this → excellent
    roe_good:      float = 12.0   # above this → good
    roe_fair:      float = 6.0    # above this → fair

    # ── Revenue growth thresholds (%/yr) ────────────────────────────────────
    growth_excellent: float = 20.0
    growth_good:      float = 10.0
    growth_fair:      float = 4.0
    growth_stagnant:  float = 0.0  # below this = shrinking = bad

    # ── Net profit margin (%) ────────────────────────────────────────────────
    margin_excellent: float = 20.0
    margin_good:      float = 10.0
    margin_fair:      float = 4.0
    skip_profit_margin: bool = False   # REITs use FFO, not net income

    # ── Gross margin (%) ────────────────────────────────────────────────────
    gross_margin_excellent: float = 50.0
    gross_margin_good:      float = 30.0
    gross_margin_fair:      float = 15.0
    skip_gross_margin: bool = False    # Banks/financials have no meaningful gross margin

    # ── Trailing PE ─────────────────────────────────────────────────────────
    pe_cheap:     float = 15.0
    pe_fair:      float = 25.0
    pe_expensive: float = 40.0
    skip_pe:      bool  = False    # REITs (use FFO), early-stage biotech

    # ── Price/Book ──────────────────────────────────────────────────────────
    pb_primary:   bool  = False    # Banks: P/B is the main valuation metric
    pb_cheap:     float = 1.5
    pb_fair:      float = 3.0
    pb_expensive: float = 6.0
    skip_pb_if_above: float = 10.0  # Skip P/B for buyback-heavy companies

    # ── Price/Sales ─────────────────────────────────────────────────────────
    ps_primary:   bool  = False    # SaaS: P/S useful when company is unprofitable
    ps_cheap:     float = 2.0
    ps_fair:      float = 8.0
    ps_expensive: float = 15.0

    # ── EV/EBITDA ────────────────────────────────────────────────────────────
    ev_cheap:     float = 10.0
    ev_fair:      float = 20.0
    ev_expensive: float = 35.0

    # ── Debt/Equity (yfinance %, e.g. 100 = 100% = 1.0 ratio) ──────────────
    skip_de:      bool  = False    # Banks/REITs: structural leverage, D/E irrelevant
    de_conservative: float = 50.0
    de_moderate:     float = 100.0
    de_elevated:     float = 200.0
    de_high:         float = 350.0  # above this = genuinely high leverage

    # ── Current ratio ────────────────────────────────────────────────────────
    skip_current_ratio: bool = False  # Banks: not meaningful
    cr_strong: float = 2.0
    cr_good:   float = 1.3
    cr_ok:     float = 1.0

    # ── Dividend expectations ────────────────────────────────────────────────
    dividend_expected:     bool  = False   # True for Utilities, REITs, Telecom
    dividend_yield_good:   float = 3.0     # % — considered a meaningful yield
    dividend_yield_great:  float = 5.0
    payout_ratio_max:      float = 75.0    # above this = stretched payout
    payout_reit_max:       float = 95.0    # REITs must pay 90%+

    # ── Sector stability bonus (added to final total score) ─────────────────
    stability_bonus: float = 0.0    # Utilities, REITs: low growth but reliable

    # ── Growth scoring weight adjustment ────────────────────────────────────
    # Multiplier on growth score before weighting: SaaS = 1.3 (growth matters more)
    # Utilities = 0.5 (low growth is expected and normal)
    growth_weight_mult: float = 1.0

    # ── What this sector is known for (used in coach explanations) ───────────
    sector_description: str = ""
    valuation_note: str = ""


# ── Sector Profiles ─────────────────────────────────────────────────────────

SOFTWARE = SectorProfile(
    name="Software / SaaS",
    roe_excellent=35.0,   roe_good=20.0,    roe_fair=10.0,
    growth_excellent=30.0, growth_good=18.0, growth_fair=8.0, growth_stagnant=0.0,
    margin_excellent=25.0, margin_good=15.0, margin_fair=5.0,
    gross_margin_excellent=70.0, gross_margin_good=55.0, gross_margin_fair=35.0,
    pe_cheap=25.0, pe_fair=45.0, pe_expensive=80.0,
    ps_primary=True, ps_cheap=5.0, ps_fair=12.0, ps_expensive=25.0,
    pb_primary=False, skip_pb_if_above=10.0,
    de_conservative=30.0, de_moderate=80.0, de_elevated=150.0, de_high=300.0,
    dividend_expected=False,
    growth_weight_mult=1.3,
    sector_description="Software companies earn by selling subscriptions or licences. Growth rate is the primary indicator of health.",
    valuation_note="Software companies often trade at high P/E because investors pay for future growth. P/S is often more useful when the company is still investing in growth.",
)

SEMICONDUCTOR = SectorProfile(
    name="Semiconductors",
    roe_excellent=30.0,   roe_good=18.0,    roe_fair=10.0,
    growth_excellent=25.0, growth_good=12.0, growth_fair=3.0, growth_stagnant=-5.0,
    margin_excellent=25.0, margin_good=15.0, margin_fair=6.0,
    gross_margin_excellent=55.0, gross_margin_good=40.0, gross_margin_fair=25.0,
    pe_cheap=18.0, pe_fair=30.0, pe_expensive=50.0,
    de_conservative=50.0, de_moderate=100.0, de_elevated=200.0, de_high=350.0,
    dividend_expected=False,
    growth_weight_mult=1.1,
    sector_description="Chip makers are cyclical — demand fluctuates with the economy. Watch inventory and lead times.",
    valuation_note="Semiconductors are cyclical. Low PE in a downcycle can be misleading — check if earnings are at a trough.",
)

HARDWARE = SectorProfile(
    name="Hardware / Electronics",
    roe_excellent=25.0,   roe_good=15.0,    roe_fair=8.0,
    growth_excellent=15.0, growth_good=8.0,  growth_fair=2.0, growth_stagnant=-2.0,
    margin_excellent=20.0, margin_good=10.0, margin_fair=4.0,
    gross_margin_excellent=45.0, gross_margin_good=30.0, gross_margin_fair=15.0,
    pe_cheap=15.0, pe_fair=25.0, pe_expensive=40.0,
    de_conservative=50.0, de_moderate=120.0, de_elevated=220.0, de_high=400.0,
    dividend_expected=False,
    sector_description="Hardware companies sell physical devices. Margins are typically lower than software.",
)

PHARMA = SectorProfile(
    name="Pharmaceuticals",
    roe_excellent=25.0,   roe_good=15.0,    roe_fair=8.0,
    growth_excellent=15.0, growth_good=8.0,  growth_fair=2.0, growth_stagnant=-3.0,
    margin_excellent=25.0, margin_good=15.0, margin_fair=6.0,
    gross_margin_excellent=70.0, gross_margin_good=55.0, gross_margin_fair=35.0,
    pe_cheap=18.0, pe_fair=28.0, pe_expensive=45.0,
    de_conservative=50.0, de_moderate=100.0, de_elevated=180.0, de_high=300.0,
    dividend_expected=False,
    sector_description="Drug companies earn from patented medicines. Revenue can be lumpy when patents expire or new drugs are approved.",
    valuation_note="Pharma PE can swing dramatically. A drug going off-patent can halve earnings. Pipeline quality matters as much as current financials.",
)

BIOTECH = SectorProfile(
    name="Biotechnology",
    roe_excellent=25.0,   roe_good=15.0,    roe_fair=5.0,
    growth_excellent=30.0, growth_good=15.0, growth_fair=0.0, growth_stagnant=-20.0,
    margin_excellent=30.0, margin_good=15.0, margin_fair=-5.0,  # many are pre-profit
    gross_margin_excellent=80.0, gross_margin_good=60.0, gross_margin_fair=30.0,
    pe_cheap=20.0, pe_fair=40.0, pe_expensive=80.0, skip_pe=True,  # often no earnings
    ps_primary=True, ps_cheap=3.0, ps_fair=10.0, ps_expensive=25.0,
    de_conservative=30.0, de_moderate=80.0, de_elevated=150.0, de_high=250.0,
    dividend_expected=False,
    growth_weight_mult=1.2,
    sector_description="Biotech companies develop new medicines. Many have no profit yet and depend on clinical trial results.",
    valuation_note="Most biotech metrics require specialist knowledge. Cash runway and pipeline stage matter more than PE.",
)

HEALTHCARE_SERVICES = SectorProfile(
    name="Healthcare Services / Devices",
    roe_excellent=22.0,   roe_good=14.0,    roe_fair=7.0,
    growth_excellent=15.0, growth_good=8.0,  growth_fair=3.0, growth_stagnant=0.0,
    margin_excellent=20.0, margin_good=12.0, margin_fair=5.0,
    gross_margin_excellent=55.0, gross_margin_good=38.0, gross_margin_fair=20.0,
    pe_cheap=18.0, pe_fair=28.0, pe_expensive=45.0,
    de_conservative=50.0, de_moderate=120.0, de_elevated=220.0, de_high=350.0,
    dividend_expected=False,
    sector_description="Hospitals, clinics, and device makers. Margins vary widely between facilities and premium devices.",
)

BANK = SectorProfile(
    name="Banking",
    roe_excellent=14.0,   roe_good=10.0,    roe_fair=6.0,
    growth_excellent=10.0, growth_good=6.0,  growth_fair=2.0, growth_stagnant=-1.0,
    margin_excellent=30.0, margin_good=20.0, margin_fair=10.0,
    skip_gross_margin=True,       # no meaningful cost of goods for banks
    pe_cheap=10.0, pe_fair=15.0, pe_expensive=22.0,
    pb_primary=True,
    pb_cheap=0.8, pb_fair=1.5, pb_expensive=2.5,
    skip_de=True,                 # banks use leverage structurally — D/E is meaningless
    skip_current_ratio=True,      # also not applicable
    dividend_expected=True,
    dividend_yield_good=3.0, dividend_yield_great=5.0, payout_ratio_max=60.0,
    growth_weight_mult=0.7,       # low growth is fine for banks
    stability_bonus=5.0,
    sector_description="Banks earn by taking deposits and lending at higher rates. Profitability depends on interest rate spreads and loan quality.",
    valuation_note="Price-to-Book (P/B) is the standard valuation for banks. P/B < 1 means the market values the bank below its net assets — often a warning sign, but can also be an opportunity.",
)

INSURANCE = SectorProfile(
    name="Insurance",
    roe_excellent=14.0,   roe_good=10.0,    roe_fair=6.0,
    growth_excellent=10.0, growth_good=5.0,  growth_fair=2.0, growth_stagnant=0.0,
    margin_excellent=20.0, margin_good=12.0, margin_fair=5.0,
    skip_gross_margin=True,
    pe_cheap=12.0, pe_fair=18.0, pe_expensive=28.0,
    pb_primary=True,
    pb_cheap=1.0, pb_fair=1.8, pb_expensive=3.0,
    skip_de=True,
    skip_current_ratio=True,
    dividend_expected=True,
    dividend_yield_good=2.5, dividend_yield_great=4.5,
    growth_weight_mult=0.7,
    stability_bonus=5.0,
    sector_description="Insurers collect premiums and invest the float. Profitability depends on underwriting discipline and investment returns.",
)

REIT = SectorProfile(
    name="Real Estate / REITs",
    roe_excellent=12.0,   roe_good=8.0,     roe_fair=4.0,
    growth_excellent=8.0,  growth_good=4.0,  growth_fair=1.0, growth_stagnant=-1.0,
    margin_excellent=30.0, margin_good=15.0, margin_fair=5.0,
    skip_profit_margin=False,  # REITs do report net income; just context needed
    gross_margin_excellent=60.0, gross_margin_good=40.0, gross_margin_fair=20.0,
    pe_cheap=20.0, pe_fair=35.0, pe_expensive=60.0,
    pb_primary=False,
    pb_cheap=1.0, pb_fair=1.8, pb_expensive=3.0,
    ps_primary=False,
    skip_de=True,             # high leverage backed by property assets — normal
    skip_current_ratio=True,
    dividend_expected=True,
    dividend_yield_good=4.0, dividend_yield_great=6.0,
    payout_ratio_max=95.0,    # REITs distribute 90%+ by law
    growth_weight_mult=0.5,
    stability_bonus=8.0,
    sector_description="REITs own income-producing real estate. By law they must pay out 90%+ of taxable income as dividends, making them income-focused investments.",
    valuation_note="Standard PE is less useful for REITs. Focus on dividend yield sustainability and the quality of properties in the portfolio.",
)

UTILITY = SectorProfile(
    name="Utilities",
    roe_excellent=12.0,   roe_good=9.0,     roe_fair=6.0,
    growth_excellent=6.0,  growth_good=3.0,  growth_fair=1.0, growth_stagnant=-1.0,
    margin_excellent=20.0, margin_good=12.0, margin_fair=6.0,
    gross_margin_excellent=40.0, gross_margin_good=25.0, gross_margin_fair=12.0,
    pe_cheap=15.0, pe_fair=20.0, pe_expensive=28.0,
    pb_primary=False,
    skip_de=False,
    de_conservative=150.0, de_moderate=250.0, de_elevated=400.0, de_high=550.0,  # utilities carry normal debt
    skip_current_ratio=False,
    cr_strong=1.2, cr_good=0.9, cr_ok=0.7,   # utilities often have CR < 1
    dividend_expected=True,
    dividend_yield_good=3.5, dividend_yield_great=5.5, payout_ratio_max=85.0,
    growth_weight_mult=0.4,   # very low growth is fine for a regulated utility
    stability_bonus=10.0,
    sector_description="Utilities provide electricity, gas, or water. Their returns are regulated by government, which caps both risk and upside.",
    valuation_note="Utilities trade like bonds — their valuation is sensitive to interest rates. When rates rise, utility stocks tend to fall even if the business is unchanged.",
)

CONSUMER_STAPLES = SectorProfile(
    name="Consumer Staples",
    roe_excellent=22.0,   roe_good=14.0,    roe_fair=8.0,
    growth_excellent=8.0,  growth_good=4.0,  growth_fair=1.0, growth_stagnant=-1.0,
    margin_excellent=18.0, margin_good=10.0, margin_fair=4.0,
    gross_margin_excellent=50.0, gross_margin_good=35.0, gross_margin_fair=20.0,
    pe_cheap=18.0, pe_fair=26.0, pe_expensive=38.0,
    de_conservative=80.0, de_moderate=150.0, de_elevated=250.0, de_high=400.0,
    dividend_expected=True,
    dividend_yield_good=2.5, dividend_yield_great=4.0, payout_ratio_max=80.0,
    growth_weight_mult=0.7,
    stability_bonus=5.0,
    sector_description="Consumer staples companies sell necessities — food, beverages, household goods. Demand stays stable even in recessions.",
    valuation_note="Staples command a premium PE because of their reliability. Investors pay up for stability.",
)

CONSUMER_DISCRETIONARY = SectorProfile(
    name="Consumer Discretionary",
    roe_excellent=25.0,   roe_good=15.0,    roe_fair=8.0,
    growth_excellent=15.0, growth_good=8.0,  growth_fair=2.0, growth_stagnant=-2.0,
    margin_excellent=15.0, margin_good=7.0,  margin_fair=2.0,   # retail margins are thin
    gross_margin_excellent=45.0, gross_margin_good=30.0, gross_margin_fair=15.0,
    pe_cheap=15.0, pe_fair=25.0, pe_expensive=40.0,
    de_conservative=80.0, de_moderate=160.0, de_elevated=280.0, de_high=450.0,
    dividend_expected=False,
    growth_weight_mult=1.0,
    sector_description="Discretionary companies sell things people want, not need. Demand is cyclical — it falls when the economy weakens.",
)

ENERGY = SectorProfile(
    name="Energy",
    roe_excellent=18.0,   roe_good=10.0,    roe_fair=5.0,
    growth_excellent=12.0, growth_good=5.0,  growth_fair=0.0, growth_stagnant=-5.0,
    margin_excellent=15.0, margin_good=8.0,  margin_fair=3.0,
    gross_margin_excellent=40.0, gross_margin_good=25.0, gross_margin_fair=12.0,
    pe_cheap=10.0, pe_fair=18.0, pe_expensive=28.0,  # commodity earnings are volatile
    ev_cheap=5.0,  ev_fair=10.0, ev_expensive=20.0,   # EV/EBITDA more stable than PE
    de_conservative=60.0, de_moderate=130.0, de_elevated=220.0, de_high=350.0,
    dividend_expected=True,
    dividend_yield_good=3.0, dividend_yield_great=5.0, payout_ratio_max=80.0,
    growth_weight_mult=0.9,
    sector_description="Energy companies explore, produce, refine, or distribute oil, gas, or renewables. Profits depend heavily on commodity prices.",
    valuation_note="PE for energy companies swings with oil/gas prices. EV/EBITDA is often a better comparison. Free cash flow yield is what serious investors watch.",
)

INDUSTRIALS = SectorProfile(
    name="Industrials",
    roe_excellent=22.0,   roe_good=14.0,    roe_fair=8.0,
    growth_excellent=12.0, growth_good=6.0,  growth_fair=2.0, growth_stagnant=-1.0,
    margin_excellent=18.0, margin_good=10.0, margin_fair=4.0,
    gross_margin_excellent=45.0, gross_margin_good=30.0, gross_margin_fair=15.0,
    pe_cheap=15.0, pe_fair=25.0, pe_expensive=38.0,
    de_conservative=80.0, de_moderate=150.0, de_elevated=260.0, de_high=400.0,
    dividend_expected=False,
    growth_weight_mult=1.0,
    sector_description="Industrials make machinery, aerospace equipment, transportation systems. Often cyclical with long order cycles.",
)

TELECOM = SectorProfile(
    name="Telecommunications",
    roe_excellent=15.0,   roe_good=10.0,    roe_fair=5.0,
    growth_excellent=8.0,  growth_good=3.0,  growth_fair=0.0, growth_stagnant=-3.0,
    margin_excellent=18.0, margin_good=10.0, margin_fair=4.0,
    gross_margin_excellent=55.0, gross_margin_good=40.0, gross_margin_fair=25.0,
    pe_cheap=12.0, pe_fair=18.0, pe_expensive=28.0,
    de_conservative=100.0, de_moderate=200.0, de_elevated=350.0, de_high=500.0,  # capex-heavy
    skip_current_ratio=False,
    cr_strong=1.0, cr_good=0.8, cr_ok=0.6,
    dividend_expected=True,
    dividend_yield_good=3.5, dividend_yield_great=5.5, payout_ratio_max=85.0,
    growth_weight_mult=0.6,
    stability_bonus=5.0,
    sector_description="Telecoms run mobile networks and broadband infrastructure. Growth is slow but cash flows are predictable.",
    valuation_note="Telecoms carry a lot of debt from spectrum licences and network builds. This is expected and does not necessarily signal risk.",
)

MATERIALS = SectorProfile(
    name="Basic Materials",
    roe_excellent=20.0,   roe_good=12.0,    roe_fair=6.0,
    growth_excellent=12.0, growth_good=6.0,  growth_fair=1.0, growth_stagnant=-3.0,
    margin_excellent=18.0, margin_good=10.0, margin_fair=4.0,
    gross_margin_excellent=40.0, gross_margin_good=25.0, gross_margin_fair=12.0,
    pe_cheap=10.0, pe_fair=18.0, pe_expensive=28.0,
    de_conservative=60.0, de_moderate=130.0, de_elevated=220.0, de_high=350.0,
    dividend_expected=False,
    growth_weight_mult=0.9,
    sector_description="Materials companies mine, process, or manufacture raw materials — metals, chemicals, paper. Profits are commodity-price dependent.",
)

DEFAULT = SectorProfile(
    name="General",
    # All defaults represent a reasonable mid-market standard
)


# ── Mapping from yfinance sector/industry strings ───────────────────────────

_SECTOR_MAP: dict[str, SectorProfile] = {
    # Technology sub-types
    "software - infrastructure":      SOFTWARE,
    "software - application":          SOFTWARE,
    "software":                        SOFTWARE,
    "internet content & information":  SOFTWARE,
    "information technology services": SOFTWARE,
    "semiconductor equipment & materials": SEMICONDUCTOR,
    "semiconductors":                  SEMICONDUCTOR,
    "consumer electronics":            HARDWARE,
    "computer hardware":               HARDWARE,
    "electronic components":           HARDWARE,
    "electronics":                     HARDWARE,
    # Healthcare
    "drug manufacturers - general":    PHARMA,
    "drug manufacturers - specialty & generic": PHARMA,
    "pharmaceuticals":                 PHARMA,
    "biotechnology":                   BIOTECH,
    "healthcare facilities":           HEALTHCARE_SERVICES,
    "medical devices":                 HEALTHCARE_SERVICES,
    "medical instruments & supplies":  HEALTHCARE_SERVICES,
    "diagnostics & research":          HEALTHCARE_SERVICES,
    "health information services":     HEALTHCARE_SERVICES,
    # Financials
    "banks - diversified":             BANK,
    "banks - regional":                BANK,
    "banks":                           BANK,
    "islamic banking":                 BANK,
    "insurance - diversified":         INSURANCE,
    "insurance - life":                INSURANCE,
    "insurance - property & casualty": INSURANCE,
    "insurance":                       INSURANCE,
    "capital markets":                 BANK,
    "financial exchanges":             BANK,
    "diversified financials":          BANK,
    # Real Estate
    "reit - specialty":                REIT,
    "reit - retail":                   REIT,
    "reit - residential":              REIT,
    "reit - office":                   REIT,
    "reit - industrial":               REIT,
    "reit - diversified":              REIT,
    "reits":                           REIT,
    "reit":                            REIT,
    "real estate - development":       REIT,
    "real estate - services":          REIT,
    # Utilities
    "utilities - regulated electric":  UTILITY,
    "utilities - regulated gas":       UTILITY,
    "utilities - diversified":         UTILITY,
    "utilities - renewable":           UTILITY,
    "utilities":                       UTILITY,
    "electric utilities":              UTILITY,
    "gas utilities":                   UTILITY,
    # Consumer
    "beverages - non-alcoholic":       CONSUMER_STAPLES,
    "beverages - alcoholic":           CONSUMER_STAPLES,
    "beverages":                       CONSUMER_STAPLES,
    "food products":                   CONSUMER_STAPLES,
    "food distribution":               CONSUMER_STAPLES,
    "household & personal products":   CONSUMER_STAPLES,
    "tobacco":                         CONSUMER_STAPLES,
    "consumer defensive":              CONSUMER_STAPLES,
    "specialty retail":                CONSUMER_DISCRETIONARY,
    "apparel retail":                  CONSUMER_DISCRETIONARY,
    "auto & truck dealerships":        CONSUMER_DISCRETIONARY,
    "restaurants":                     CONSUMER_DISCRETIONARY,
    "leisure":                         CONSUMER_DISCRETIONARY,
    "gambling":                        CONSUMER_DISCRETIONARY,
    "casinos & gaming":                CONSUMER_DISCRETIONARY,
    "lodging":                         CONSUMER_DISCRETIONARY,
    "consumer cyclical":               CONSUMER_DISCRETIONARY,
    # Energy
    "oil & gas integrated":            ENERGY,
    "oil & gas e&p":                   ENERGY,
    "oil & gas midstream":             ENERGY,
    "oil & gas refining & marketing":  ENERGY,
    "oil & gas equipment & services":  ENERGY,
    "energy":                          ENERGY,
    # Industrials
    "farm & heavy construction machinery": INDUSTRIALS,
    "aerospace & defense":             INDUSTRIALS,
    "industrial distribution":         INDUSTRIALS,
    "specialty industrial machinery":  INDUSTRIALS,
    "conglomerates":                   INDUSTRIALS,
    "construction & engineering":      INDUSTRIALS,
    "trucking":                        INDUSTRIALS,
    "railroads":                       INDUSTRIALS,
    "airlines":                        INDUSTRIALS,
    "marine shipping":                 INDUSTRIALS,
    "industrials":                     INDUSTRIALS,
    # Telecom
    "telecom services":                TELECOM,
    "communication services":          TELECOM,
    # Materials
    "aluminium":                       MATERIALS,
    "chemicals":                       MATERIALS,
    "agricultural commodities":        MATERIALS,
    "steel":                           MATERIALS,
    "copper":                          MATERIALS,
    "gold":                            MATERIALS,
    "basic materials":                 MATERIALS,
    "paper & paper products":          MATERIALS,
}

_SECTOR_LEVEL_MAP: dict[str, SectorProfile] = {
    "technology":              SOFTWARE,        # fallback for all tech
    "healthcare":              HEALTHCARE_SERVICES,
    "financial services":      BANK,
    "real estate":             REIT,
    "utilities":               UTILITY,
    "consumer defensive":      CONSUMER_STAPLES,
    "consumer cyclical":       CONSUMER_DISCRETIONARY,
    "energy":                  ENERGY,
    "industrials":             INDUSTRIALS,
    "communication services":  TELECOM,
    "basic materials":         MATERIALS,
}


# ── Swing Technical Sector Profiles ─────────────────────────────────────────
# Different from the fundamental SectorProfile above.
# These tune the *technical* indicator thresholds for each sector:
#   - RSI overbought/oversold (tech runs hotter than utilities)
#   - Volume bar (utilities need less RVOL to be notable)
#   - ATR% ceiling (biotech is normally volatile; utilities aren't)
#   - BB squeeze "tight" threshold
#   - Earnings surprise / short interest context

@dataclass
class SwingSectorProfile:
    label:            str   = "General"
    rsi_ob:           float = 70.0   # RSI overbought level
    rsi_os:           float = 30.0   # RSI oversold level
    rsi_norm_lo:      float = 35.0   # RSI normalize range lower bound
    rsi_norm_hi:      float = 75.0   # RSI normalize range upper bound
    vol_ratio_bar:    float = 1.5    # RVOL bar: what counts as "notable" volume
    atr_risk_hi:      float = 5.0    # ATR% ceiling — above this = wide / hard to manage
    squeeze_tight:    float = 5.0    # BB width% below this = squeeze forming
    eps_beat_rate:    float = 60.0   # typical sector EPS beat rate (benchmark)
    eps_notable_pct:  float = 5.0    # EPS surprise above this = notable beat
    si_elevated_pct:  float = 10.0   # short interest % above this = elevated
    si_high_pct:      float = 15.0   # short interest % above this = potential squeeze
    pead_drift_avg:   float = 5.0    # expected 20d drift after meaningful beat


# Sector profiles for swing / technical analysis
_SWING_PROFILES: dict = {
    "TECH":         SwingSectorProfile("Technology",         rsi_ob=80, rsi_os=30, rsi_norm_lo=35, rsi_norm_hi=78, vol_ratio_bar=1.8, atr_risk_hi=7.0, squeeze_tight=5.0, eps_beat_rate=73, eps_notable_pct=5.0, si_elevated_pct=10, si_high_pct=18, pead_drift_avg=8.0),
    "SEMICONDUCTOR":SwingSectorProfile("Semiconductors",     rsi_ob=78, rsi_os=30, rsi_norm_lo=35, rsi_norm_hi=76, vol_ratio_bar=1.8, atr_risk_hi=7.5, squeeze_tight=5.5, eps_beat_rate=70, eps_notable_pct=5.0, si_elevated_pct=10, si_high_pct=18, pead_drift_avg=9.0),
    "HEALTHCARE":   SwingSectorProfile("Healthcare",         rsi_ob=75, rsi_os=30, rsi_norm_lo=35, rsi_norm_hi=74, vol_ratio_bar=1.6, atr_risk_hi=5.5, squeeze_tight=5.0, eps_beat_rate=68, eps_notable_pct=5.0, si_elevated_pct=12, si_high_pct=20, pead_drift_avg=7.0),
    "BIOTECH":      SwingSectorProfile("Biotechnology",      rsi_ob=75, rsi_os=28, rsi_norm_lo=30, rsi_norm_hi=74, vol_ratio_bar=2.0, atr_risk_hi=10.0,squeeze_tight=6.0, eps_beat_rate=55, eps_notable_pct=8.0, si_elevated_pct=15, si_high_pct=25, pead_drift_avg=10.0),
    "FINANCIALS":   SwingSectorProfile("Financials",         rsi_ob=70, rsi_os=32, rsi_norm_lo=35, rsi_norm_hi=70, vol_ratio_bar=1.5, atr_risk_hi=4.0, squeeze_tight=4.0, eps_beat_rate=72, eps_notable_pct=4.0, si_elevated_pct=8,  si_high_pct=12, pead_drift_avg=4.0),
    "ENERGY":       SwingSectorProfile("Energy",             rsi_ob=72, rsi_os=30, rsi_norm_lo=33, rsi_norm_hi=72, vol_ratio_bar=1.5, atr_risk_hi=6.0, squeeze_tight=5.0, eps_beat_rate=60, eps_notable_pct=6.0, si_elevated_pct=9,  si_high_pct=15, pead_drift_avg=5.0),
    "MATERIALS":    SwingSectorProfile("Materials",          rsi_ob=70, rsi_os=30, rsi_norm_lo=33, rsi_norm_hi=70, vol_ratio_bar=1.5, atr_risk_hi=5.0, squeeze_tight=4.5, eps_beat_rate=60, eps_notable_pct=5.0, si_elevated_pct=8,  si_high_pct=13, pead_drift_avg=4.0),
    "CONSUMER_DISC":SwingSectorProfile("Consumer Discret.",  rsi_ob=72, rsi_os=30, rsi_norm_lo=33, rsi_norm_hi=72, vol_ratio_bar=1.6, atr_risk_hi=5.5, squeeze_tight=5.0, eps_beat_rate=65, eps_notable_pct=5.0, si_elevated_pct=9,  si_high_pct=15, pead_drift_avg=6.0),
    "CONSUMER_STAP":SwingSectorProfile("Consumer Staples",   rsi_ob=68, rsi_os=32, rsi_norm_lo=35, rsi_norm_hi=68, vol_ratio_bar=1.3, atr_risk_hi=3.0, squeeze_tight=3.5, eps_beat_rate=67, eps_notable_pct=3.0, si_elevated_pct=6,  si_high_pct=10, pead_drift_avg=3.0),
    "INDUSTRIALS":  SwingSectorProfile("Industrials",        rsi_ob=70, rsi_os=30, rsi_norm_lo=33, rsi_norm_hi=70, vol_ratio_bar=1.4, atr_risk_hi=4.0, squeeze_tight=4.0, eps_beat_rate=66, eps_notable_pct=4.0, si_elevated_pct=8,  si_high_pct=12, pead_drift_avg=4.0),
    "REALESTATE":   SwingSectorProfile("Real Estate / REIT", rsi_ob=65, rsi_os=32, rsi_norm_lo=33, rsi_norm_hi=65, vol_ratio_bar=1.3, atr_risk_hi=3.0, squeeze_tight=3.0, eps_beat_rate=60, eps_notable_pct=3.0, si_elevated_pct=7,  si_high_pct=12, pead_drift_avg=3.0),
    "UTILITIES":    SwingSectorProfile("Utilities",          rsi_ob=65, rsi_os=33, rsi_norm_lo=35, rsi_norm_hi=65, vol_ratio_bar=1.3, atr_risk_hi=2.5, squeeze_tight=3.0, eps_beat_rate=58, eps_notable_pct=2.0, si_elevated_pct=5,  si_high_pct=8,  pead_drift_avg=2.0),
    "TELECOM":      SwingSectorProfile("Telecom",            rsi_ob=67, rsi_os=32, rsi_norm_lo=33, rsi_norm_hi=67, vol_ratio_bar=1.3, atr_risk_hi=3.0, squeeze_tight=3.5, eps_beat_rate=60, eps_notable_pct=3.0, si_elevated_pct=6,  si_high_pct=10, pead_drift_avg=3.0),
    "ETF":          SwingSectorProfile("ETF",                rsi_ob=70, rsi_os=30, rsi_norm_lo=33, rsi_norm_hi=70, vol_ratio_bar=1.4, atr_risk_hi=4.0, squeeze_tight=4.0, eps_beat_rate=60, eps_notable_pct=5.0, si_elevated_pct=5,  si_high_pct=8,  pead_drift_avg=3.0),
    "GENERAL":      SwingSectorProfile("General",            rsi_ob=70, rsi_os=30, rsi_norm_lo=35, rsi_norm_hi=75, vol_ratio_bar=1.5, atr_risk_hi=5.0, squeeze_tight=5.0, eps_beat_rate=62, eps_notable_pct=5.0, si_elevated_pct=9,  si_high_pct=15, pead_drift_avg=5.0),
}


# ── Static Ticker → Sector Key Map ──────────────────────────────────────────
# Avoids an API call per symbol. Covers the main universe tickers.
TICKER_SECTOR_KEY: dict[str, str] = {
    # Technology / Software
    **{t: "TECH" for t in ["AAPL","MSFT","GOOGL","GOOG","META","ORCL","CRM","NOW","ADBE","IBM","CSCO","ACN","CTSH","EPAM","SHOP","MELI","UBER","LYFT","DASH","ABNB","BKNG","AIRBNB","GDDY","TYL","PAYX","ADP","IT","CDW","VRSN","FFIV","AKAM","FTNT","PANW","CRWD","ZS","DDOG","NET","SNOW","PLTR","SPLK","HUBS","WDAY","VEEV","DOCU","TWLO","MDB","CFLT","TTD","ROKU","SNAP","PINS","MTCH","RBLX","U","SE","BIDU","JD","PDD","NTES","APP","MSTR","NTAP","WDC","STX"]},
    **{t: "SEMICONDUCTOR" for t in ["NVDA","AMD","INTC","AVGO","QCOM","TXN","AMAT","LRCX","KLAC","ADI","MCHP","MPWR","SWKS","NXPI","ON","MU","MRVL","ENTG","ARM","SMCI","SNPS","CDNS","ANSS","KEYS","TEL","APH","SLAB","WOLF","MACOM"]},
    **{t: "TECH" for t in ["HPQ","HPE","DELL","EMC","JNPR","ZBRA","NTAP"]},
    # Communication Services
    **{t: "TELECOM" for t in ["VZ","T","TMUS","CMCSA","CHTR","DIS","NFLX","WBD","PARA","FOXA","FOX","NWSA","NWS","OMC","IPG","LYV","EA","TTWO","SPOT","LUMN"]},
    # Consumer Discretionary
    **{t: "CONSUMER_DISC" for t in ["AMZN","TSLA","HD","LOW","TJX","NKE","LULU","MCD","SBUX","YUM","CMG","DPZ","QSR","BKNG","ORLY","AZO","ROST","BBY","DG","DLTR","TSCO","POOL","CVNA","GPS","M","KSS","NVR","PHM","DHI","LEN","TOL","GM","F","APTV","LKQ","GRMN","HAS","MAT","VFC","RL","TPR","ULTA","PVH","ETSY","EBAY","MAR","HLT","H","RCL","CCL","NCLH","MGM","WYNN","LVS","VICI","RIVN","LCID","XPEV","NIO","LI","W","CVNA"]},
    # Consumer Staples
    **{t: "CONSUMER_STAP" for t in ["PG","KO","PEP","WMT","COST","MDLZ","MO","PM","EL","CL","KR","SYY","TSN","ADM","BG","GIS","KHC","STZ","MKC","K","CHD","CLX","KMB","TAP","MNST","HSY","WBA","CAG","SJM","HRL","CPB","BTI"]},
    # Healthcare / Pharma
    **{t: "HEALTHCARE" for t in ["JNJ","UNH","ABT","TMO","DHR","MDT","SYK","BSX","ISRG","EW","ZTS","IDXX","RMD","DXCM","HOLX","ALGN","MTD","WAT","BDX","IQV","MCK","CAH","ABC","BAX","STE","DGX","LH","DVA","HSIC","PODD","GEHC","CI","CVS","ELV","HCA","HUM","MOH","CNC"]},
    **{t: "PHARMA" for t in ["MRK","PFE","BMY","LLY","ABBV","GILD","REGN","VRTX","AZN","NVO","SNY","RHHBY","INCY","VTRS","OGN","JAZZ"]},
    **{t: "BIOTECH" for t in ["AMGN","BIIB","MRNA","BNTX","NVAX","ALNY","NBIX","SGEN","NTRA","ILMN","EXAS"]},
    # Financials
    **{t: "FINANCIALS" for t in ["JPM","BAC","WFC","GS","MS","C","USB","PNC","TFC","KEY","BLK","SPGI","MCO","CME","ICE","CBOE","NDAQ","V","MA","AXP","COF","SYF","DFS","SCHW","BRK-B","STT","BK","NTRS","RJF","TROW","FDS","MORN","FITB","HBAN","MTB","ZION","CFG","WBS","ALL","PGR","AIG","HIG","WRB","GL","LNC","UNM","CINF","CB","AON","MMC","TRV","PRU","MET","AFL","BX","KKR","APO","CG","ARES","COIN","SQ","PYPL","HOOD","SOFI","AFRM","UPST","IBKR","MKL"]},
    # Industrials / Defense
    **{t: "INDUSTRIALS" for t in ["CAT","DE","HON","MMM","GE","RTX","LMT","BA","NOC","GD","HII","LHX","UNP","CSX","NSC","UPS","FDX","ODFL","JBHT","XPO","CHRW","EXPD","KNX","WM","RSG","CTAS","VRSK","CPRT","ITW","EMR","ROK","PH","XYL","CARR","OTIS","ROP","GNRC","IR","AME","TDG","WAB","FAST","NDSN","MAS","SWK","PNR","GWW","AOS","RRX","HEI","FTV","PCAR","AXON","TRMB","LDOS","SAIC","BAH","CACI","MATX"]},
    # Energy
    **{t: "ENERGY" for t in ["XOM","CVX","COP","EOG","PSX","VLO","MPC","OXY","SLB","HAL","DVN","PXD","FANG","MRO","APA","HES","KMI","WMB","OKE","LNG","BKR","NOV","CTRA","EQT","TPL","ET","EPD","MPLX","GLD","SLV","GDX","GDXJ"]},
    # Materials
    **{t: "MATERIALS" for t in ["LIN","APD","ECL","SHW","PPG","NEM","FCX","NUE","STLD","CLF","X","AA","MOS","CF","NTR","FMC","LYB","DOW","DD","CE","EMN","IFF","RPM","AVY","PKG","IP","WRK","SEE","SON","MLM","VMC"]},
    # Real Estate / REITs
    **{t: "REALESTATE" for t in ["AMT","PLD","EQIX","SPG","O","PSA","DLR","WELL","EXR","AVB","EQR","ESS","UDR","CPT","VNO","SLG","BXP","CUZ","IRM","SBAC","CCI","GLPI","WPC","NNN","ARE","BRX","KIM","REG","HST","CUBE","LSI","NSA","REXR","FR"]},
    # Utilities
    **{t: "UTILITIES" for t in ["NEE","DUK","SO","AEP","EXC","XEL","PEG","WEC","ED","ES","PPL","FE","EIX","PCG","ETR","AEE","AES","LNT","CMS","NI","EVRG","PNW","NRG","AWK","SRE","D","ATO","CNP"]},
    # ETFs
    **{t: "ETF" for t in ["SPY","QQQ","IWM","DIA","VTI","VOO","XLK","XLF","XLE","XLV","XLI","XLB","XLP","XLU","XLRE","XLC","XLY","GLD","SLV","TLT","HYG","LQD","GDX","ARKK","ARKG","SOXX","SMH","VGT","EEM","EFA","FXI","KWEB","EWM"]},
    # Malaysian stocks → General (no sector-specific data from static map)
}


def get_swing_sector_profile(symbol: str) -> SwingSectorProfile:
    """
    Return the SwingSectorProfile for a given ticker.
    Uses static TICKER_SECTOR_KEY map first (fast), falls back to GENERAL.
    """
    key = TICKER_SECTOR_KEY.get(symbol.upper(), "GENERAL")
    return _SWING_PROFILES.get(key, _SWING_PROFILES["GENERAL"])


def get_swing_sector_key(symbol: str) -> str:
    """Return the sector key string for a given ticker."""
    return TICKER_SECTOR_KEY.get(symbol.upper(), "GENERAL")


def get_sector_profile(sector: str, industry: str = "") -> SectorProfile:
    """
    Return the SectorProfile for the given yfinance sector/industry strings.
    Falls back gracefully: industry exact match → sector level match → DEFAULT.
    """
    industry_key = (industry or "").lower().strip()
    sector_key   = (sector   or "").lower().strip()

    if industry_key and industry_key in _SECTOR_MAP:
        return _SECTOR_MAP[industry_key]
    if sector_key and sector_key in _SECTOR_MAP:
        return _SECTOR_MAP[sector_key]
    if sector_key and sector_key in _SECTOR_LEVEL_MAP:
        return _SECTOR_LEVEL_MAP[sector_key]
    return DEFAULT
