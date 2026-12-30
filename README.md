# AgCredit Covenant Monitor — SQL & Python Farm-Loan Portfolio Surveillance

**Author:** Sara Elizabeth Lipscomb, M.S. Finance  
**Domain:** Agricultural Lending · Commercial Covenant Surveillance (`DSCR` / `LTV`) · USDA/FSA Credit Risk

## Overview

`agcredit-covenant-monitor` is an automated SQL and Python portfolio-monitoring pipeline tailored to rural and agribusiness credit portfolios across **Class III Dairy**, **Contract Broiler Poultry**, **Corn/Soybean Row-Crop Rotations**, and **Hardwood Forestry**.

The pipeline loads borrower cash-flow and collateral schedules into a relational SQLite database and executes CTE-based SQL surveillance queries to:
1. Recompute **Debt Service Coverage Ratios ($\text{DSCR}$)** under simultaneous commodity price drawdowns ($-14\%$ milk, $-16\%$ row-crop grain equivalent) and input/feed cost inflation.
2. Flag technical **$\text{DSCR} < 1.20\times$** and **$\text{LTV} > 75\%$** covenant exceptions alongside $30+$ day delinquency triggers into `PASS_PERFORMING`, `COVENANT_WATCH_EXCEPTION`, and `CRITICIZED_SUBSTANDARD` action tiers.
3. Net **USDA Farm Service Agency (FSA)** $90\%$ loan guarantees against gross unpaid principal balance to report true uninsured loss-at-risk exposure by commodity vertical.

---

## Quick Start

```bash
git clone [https://github.com/slipscomb-fin/agcredit-covenant-monitor.git](https://github.com/slipscomb-fin/agcredit-covenant-monitor.git)
cd agcredit-covenant-monitor
pip install -r requirements.txt
python agcredit_monitor.py
```

### Generated Surveillance Reports (`./output/`)
- `segment_portfolio_exposure.csv` — Gross balance, FSA-adjusted net bank exposure, average baseline DSCR, and $30+$ DPD counts across commodity segments.
- `covenant_exception_watchlist.csv` — Borrower-level baseline vs. commodity-stressed DSCR, current LTV, and automated credit-review action tier.
- `agcredit_surveillance.sqlite` — Relational SQLite database ready for Power BI / Tableau dashboard connections.
