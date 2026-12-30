"""
AgCredit Covenant Monitor — SQL & Python Agricultural Loan Portfolio Surveillance
Author: Sara Elizabeth Lipscomb, MSF

Automates multi-commodity cash-flow stress testing, Debt Service Coverage Ratio (DSCR) and
Loan-to-Value (LTV) covenant exception tracking, and USDA Farm Service Agency (FSA) guaranteed
exposure calculations across Dairy, Poultry, Row-Crop (Corn/Soybean), and Timber/Forestry borrowers.
"""

from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd


def generate_ag_loan_portfolio(n_loans: int = 60, seed: int = 2019) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    segments = [
        ("Dairy_ClassIII_Milk", 0.25, 19.80, "USD/cwt"),
        ("Poultry_Contract_Broiler", 0.32, 0.72, "USD/lb_live"),
        ("RowCrop_Corn_Soy_Rotation", 0.28, 4.65, "USD/bu_corn_eq"),
        ("Forestry_Hardwood_Sawtimber", 0.15, 310.0, "USD/MBF"),
    ]
    counties = ["Rockingham", "Augusta", "Shenandoah", "Page", "Frederick", "Albemarle", "Culpeper"]

    rows = []
    for i in range(1, n_loans + 1):
        seg, _, base_price, unit = segments[i % len(segments)]
        county = str(rng.choice(counties))
        commitment_usd = round(float(rng.uniform(350_000, 2_450_000)), -3)
        appraised_collateral = round(commitment_usd / float(rng.uniform(0.52, 0.76)), -3)
        annual_debt_service = round(commitment_usd * float(rng.uniform(0.088, 0.118)), 2)

        # Baseline net farm operating income before debt service
        base_dscr = float(rng.uniform(1.16, 1.78))
        gross_revenue = round(annual_debt_service * base_dscr / float(rng.uniform(0.24, 0.36)), 2)
        operating_expenses = round(gross_revenue - (annual_debt_service * base_dscr), 2)

        # USDA / FSA Guaranteed Loan Program (typically 80% or 90% guarantee on eligible farm credits)
        fsa_guaranteed = bool(base_dscr < 1.30 or (commitment_usd / appraised_collateral) > 0.68)
        fsa_guarantee_pct = 0.90 if fsa_guaranteed else 0.00
        days_past_due = int(rng.choice([0, 0, 0, 0, 15, 35, 65], p=[0.74, 0.08, 0.05, 0.03, 0.05, 0.03, 0.02]))

        rows.append(
            {
                "loan_id": f"FCV-{i:04d}",
                "county": county,
                "ag_segment": seg,
                "benchmark_unit": unit,
                "baseline_commodity_price": base_price,
                "outstanding_balance_usd": commitment_usd,
                "appraised_collateral_usd": appraised_collateral,
                "gross_farm_revenue_usd": gross_revenue,
                "operating_expense_usd": operating_expenses,
                "annual_debt_service_usd": annual_debt_service,
                "dscr_covenant_min": 1.20,
                "ltv_covenant_max": 0.75,
                "fsa_guarantee_pct": fsa_guarantee_pct,
                "days_past_due": days_past_due,
            }
        )
    return pd.DataFrame(rows)


def run_sql_covenant_and_commodity_surveillance(loans_df: pd.DataFrame, db_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Loads loan tape into SQLite and executes SQL covenant-exception & commodity-downside queries."""
    commodity_shocks = pd.DataFrame(
        [
            {"ag_segment": "Dairy_ClassIII_Milk", "price_shock_pct": -0.14, "feed_cost_shock_pct": 0.06},
            {"ag_segment": "Poultry_Contract_Broiler", "price_shock_pct": -0.05, "feed_cost_shock_pct": 0.03},
            {"ag_segment": "RowCrop_Corn_Soy_Rotation", "price_shock_pct": -0.16, "feed_cost_shock_pct": 0.05},
            {"ag_segment": "Forestry_Hardwood_Sawtimber", "price_shock_pct": -0.10, "feed_cost_shock_pct": 0.02},
        ]
    )

    with sqlite3.connect(db_path) as conn:
        loans_df.to_sql("ag_loans", conn, if_exists="replace", index=False)
        commodity_shocks.to_sql("commodity_stress", conn, if_exists="replace", index=False)

        surveillance_sql = """
        WITH metrics AS (
            SELECT
                l.loan_id,
                l.county,
                l.ag_segment,
                l.outstanding_balance_usd,
                ROUND(l.outstanding_balance_usd * (1.0 - l.fsa_guarantee_pct), 2) AS net_uninsured_exposure_usd,
                ROUND((l.gross_farm_revenue_usd - l.operating_expense_usd) / l.annual_debt_service_usd, 3) AS baseline_dscr,
                ROUND(
                    (l.gross_farm_revenue_usd * (1.0 + s.price_shock_pct)
                     - l.operating_expense_usd * (1.0 + s.feed_cost_shock_pct))
                    / l.annual_debt_service_usd,
                    3
                ) AS stressed_dscr,
                ROUND(l.outstanding_balance_usd / l.appraised_collateral_usd, 3) AS current_ltv,
                l.dscr_covenant_min,
                l.ltv_covenant_max,
                l.fsa_guarantee_pct,
                l.days_past_due
            FROM ag_loans AS l
            INNER JOIN commodity_stress AS s ON l.ag_segment = s.ag_segment
        )
        SELECT
            *,
            CASE
                WHEN days_past_due >= 30 OR stressed_dscr < 1.00 THEN 'CRITICIZED_SUBSTANDARD'
                WHEN stressed_dscr < dscr_covenant_min OR current_ltv > ltv_covenant_max THEN 'COVENANT_WATCH_EXCEPTION'
                ELSE 'PASS_PERFORMING'
            END AS credit_action_tier
        FROM metrics
        ORDER BY stressed_dscr ASC;
        """
        exceptions_df = pd.read_sql_query(surveillance_sql, conn)

        segment_rollup_sql = """
        SELECT
            ag_segment,
            COUNT(*) AS loan_count,
            ROUND(SUM(outstanding_balance_usd), 2) AS total_balance_usd,
            ROUND(SUM(outstanding_balance_usd * (1.0 - fsa_guarantee_pct)), 2) AS net_bank_exposure_usd,
            ROUND(AVG((gross_farm_revenue_usd - operating_expense_usd) / annual_debt_service_usd), 3) AS avg_baseline_dscr,
            SUM(CASE WHEN days_past_due >= 30 THEN 1 ELSE 0 END) AS delinquent_30plus_count
        FROM ag_loans
        GROUP BY ag_segment
        ORDER BY total_balance_usd DESC;
        """
        segment_df = pd.read_sql_query(segment_rollup_sql, conn)

    return segment_df, exceptions_df


def main() -> None:
    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)

    loans = generate_ag_loan_portfolio()
    seg_df, exc_df = run_sql_covenant_and_commodity_surveillance(loans, out_dir / "agcredit_surveillance.sqlite")

    seg_df.to_csv(out_dir / "segment_portfolio_exposure.csv", index=False)
    exc_df.to_csv(out_dir / "covenant_exception_watchlist.csv", index=False)

    print("=== Agricultural Loan Portfolio Segment Summary ===")
    print(seg_df.to_string(index=False))
    print("\n=== Stressed Commodity Covenant Watchlist Counts ===")
    print(exc_df["credit_action_tier"].value_counts().to_string())


if __name__ == "__main__":
    main()
