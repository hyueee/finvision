# FinVision

FinVision is a local financial-research dashboard for US and Bursa Malaysia equities. It is a **Python + Streamlit** application that retrieves market data through `yfinance` and provides intraday, swing, long-term, options, market, valuation, and research tools.

> Research and educational use only; it is not financial advice.

## Requirements

- Python 3.10 or later (Python 3.11 is a good default)
- An internet connection for live market data

No API key is required for the scanner currently included in this repository.

## Run locally (Windows PowerShell)

From the project directory:

```powershell
cd path\to\finvision

# Create an isolated Python environment (first time only)
py -m venv .venv

# Activate it
.\.venv\Scripts\Activate.ps1

# Install dependencies (first time only, or after dependencies change)
python -m pip install --upgrade pip
python -m pip install -r scanner\requirements.txt

# Start the dashboard
python -m streamlit run scanner\app.py
```

Streamlit will open the dashboard in your browser. If it does not, open the local URL shown in the terminal (normally <http://localhost:8501>).

To stop the server, return to the PowerShell window and press `Ctrl+C`.

### Later runs

Once dependencies are installed, only activate the environment and start Streamlit:

```powershell
cd path\to\finvision
.\.venv\Scripts\Activate.ps1
python -m streamlit run scanner\app.py
```

## macOS / Linux

```bash
cd /path/to/finvision
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r scanner/requirements.txt
python -m streamlit run scanner/app.py
```

## Using the dashboard

- Use the tabs at the top to choose a research workflow.
- Use **Settings** to edit the watchlist; one ticker per line. Bursa Malaysia symbols use Yahoo's `.KL` suffix (for example, `1155.KL`).
- Default/blank scanner scopes cover the full locally available universe. Entering custom tickers or using a custom watchlist intentionally narrows that scope.
- In **Options → Opportunity Scanner**, select a candidate and click **Analyze**, or use the **Analyze** button in its research card, to route to the Single Stock Options Analyzer with the ticker prefilled.
- **Latest News** aggregates recent US/Malaysia business headlines and optional watchlist or custom-ticker news. It stores headline metadata and short feed summaries only, deduplicates syndicated stories, links to the original publisher, and preserves each refresh in the point-in-time registry.
- The **Today → Risk Radar** consolidates “Avoid for Now” warnings, daily risk changes, and safer same-sector comparisons from saved scanner results. It is a research caution tool, not a sell signal.
- Most scans download live data, so broad scans can take several minutes and may be affected by Yahoo Finance availability or rate limits.
- Results are saved locally under `scanner/data/outputs/` for later viewing.

### Scoring integrity

- Missing fundamentals remain neutral and reduce the displayed data-confidence/completeness level; they are never treated as zero debt, cheap valuation, or a passed health check.
- Market results use a two-pass process so final totals include measured sector strength. Negative unusual activity is still surfaced as an alert but receives reduced positive contribution.
- Options liquidity, bid-ask spread, event safety, and risk safety are independent dimensions. Absolute IV is labeled as an IV environment score, not IV Rank.
- Predictive and short-squeeze outputs are uncalibrated **setup-evidence indexes**, not probabilities or trade instructions.
- Today → Score Quality Diagnostics checks each saved scanner for weak dispersion, score saturation, missing scores, low resolution, and highly correlated components.
- Quant Lab rolling signal validation uses past-only indicator warm-up, non-overlapping same-stock positions, cost-adjusted unconditional baseline returns, minimum sample rules, and bootstrap confidence intervals. Its configurable execution model includes commission, bid-ask spread, slippage, square-root market impact, ADV capacity rejection, and short-borrow cost.
- Every validation run receives an experiment ID linked to immutable universe, price/volume input, and trade-log snapshots plus its assumptions and code fingerprint. Scanner and option-chain saves are also captured in the local point-in-time registry under `data/validation/`.
- A `CAPTURED_AS_OF` grade means FinVision can reproduce what it stored from that moment onward. Current Yahoo history is not licensed reconstructed point-in-time fundamentals, index membership, delisted securities, or option-chain history; institutional claims still require an appropriate vendor and independent review.
- Pair scanning evaluates the complete selected universe and labels statistically interesting divergences as research candidates rather than trade signals.
- ML training now uses the full selected universe, excludes bars without known forward outcomes, and evaluates on a forecast-horizon-purged chronological holdout. Its 0–100 output is an uncalibrated classifier score, not a probability.
- Regression checks are available with `python -m unittest discover -s scanner/tests -v`.

## Troubleshooting

| Issue | What to do |
| --- | --- |
| `py` is not recognized | Install Python from [python.org](https://www.python.org/downloads/) and select **Add Python to PATH**, then open a new terminal. |
| PowerShell blocks activation | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then run the activation command again. This affects only the current terminal. |
| `ModuleNotFoundError` | Confirm `(.venv)` appears at the start of the prompt, then rerun `python -m pip install -r scanner\requirements.txt`. |
| Port 8501 is busy | Run `python -m streamlit run scanner\app.py --server.port 8502` and open the URL printed by Streamlit. |
| A scan returns incomplete data | Retry later, reduce the watchlist, and verify your internet connection; live data comes from Yahoo Finance. |

## Project layout

```text
scanner/
  app.py              Streamlit entry point
  requirements.txt    Python dependencies
  watchlist.txt       Optional user watchlist (one ticker per line)
  app/                Scanner, analysis, and output modules
  data/outputs/       Locally saved scan results
```

The top-level `package-lock.json` does not currently contain an installable Node/Next.js application. Use the Streamlit commands above to run the project.
