"""
Monthly reporting pipeline for Meridian Data Infrastructure.

  1. Ingest    read the four raw inputs (Excel, paged JSON API, two CSVs)
  2. Clean     standardise columns, fix dates, text and duplicates
  3. Validate  run data quality checks and stop if a critical one fails
  4. Model     load into a SQLite database and run the SQL in /sql
  5. Output    write report tables as CSV and one Excel workbook

Run from the repo root:  python scripts/pipeline.py
"""

import glob
import json
import os
import sqlite3
import sys

import pandas as pd

RAW = "data/raw"
OUT = "data/outputs"
DB = "data/meridian.db"
SQL_DIR = "sql"
os.makedirs(OUT, exist_ok=True)

VALID_REGIONS = {"Americas", "EMEA", "APAC"}


def log(step, msg):
    print(f"[{step:<8}] {msg}")


# --------------------------------------------------------------------- 1. ingest
def ingest():
    budget = pd.read_excel(os.path.join(RAW, "budget_input.xlsx"))
    log("ingest", f"budget_input.xlsx: {len(budget)} rows")

    # read the quote tracker API page by page, as you would a real paged API
    pages = sorted(glob.glob(os.path.join(RAW, "quote_tracker_api", "quotes_page_*.json")))
    records, expected = [], None
    for path in pages:
        with open(path) as f:
            page = json.load(f)
        expected = page["totalRecords"]
        records.extend(page["results"])
    quotes = pd.DataFrame(records)
    log("ingest", f"quote tracker API: {len(quotes)} records from {len(pages)} pages")

    kpi = pd.read_csv(os.path.join(RAW, "kpi_scores.csv"))
    usage = pd.read_csv(os.path.join(RAW, "usage_report.csv"))
    log("ingest", f"kpi_scores.csv: {len(kpi)} rows, usage_report.csv: {len(usage)} rows")
    return budget, quotes, expected, kpi, usage


# --------------------------------------------------------------------- 2. clean
def clean(budget, quotes, kpi, usage):
    # budget: snake_case columns, Month "Jan-2026" -> "2026-01"
    budget = budget.rename(columns={
        "Region": "region", "Site": "site", "GL Code": "gl_code", "GL Name": "gl_name",
        "Category": "category", "Month": "month", "Budget (USD)": "budget_usd"})
    budget["month"] = pd.to_datetime(budget["month"], format="%b-%Y").dt.strftime("%Y-%m")

    # quotes: snake_case, parse timestamps, add month, region and GL name from reference data
    quotes = quotes.rename(columns={
        "quoteId": "quote_id", "createdBy": "created_by", "createdDate": "created_date",
        "glCode": "gl_code", "amountUsd": "amount_usd", "lomStatus": "lom_status",
        "romStatus": "rom_status"})
    quotes["created_date"] = pd.to_datetime(quotes["created_date"], utc=True).dt.strftime("%Y-%m-%d")
    quotes["month"] = quotes["created_date"].str[:7]
    sites = budget[["site", "region"]].drop_duplicates()
    gls = budget[["gl_code", "gl_name"]].drop_duplicates()
    quotes = quotes.merge(sites, on="site", how="left").merge(gls, on="gl_code", how="left")

    # usage: the messy one
    before = len(usage)
    usage = usage.rename(columns={"Site Name": "site", "Region": "region", "Period": "period",
                                  "Service": "service", "Units": "units", "Unit Cost": "unit_cost"})
    usage["region"] = usage["region"].str.strip().str.upper().map(
        {"AMERICAS": "Americas", "EMEA": "EMEA", "APAC": "APAC"})                   # fix case and spaces
    iso = pd.to_datetime(usage["period"], format="%Y-%m-%d", errors="coerce")       # mixed date formats:
    uk = pd.to_datetime(usage["period"], format="%d/%m/%Y", errors="coerce")        # try each known format
    usage["period"] = iso.fillna(uk)
    usage["month"] = usage["period"].dt.strftime("%Y-%m")
    usage = usage.drop_duplicates(subset=["site", "month", "service"])               # duplicate rows
    missing = usage["units"].isna().sum()
    usage["units"] = usage.groupby(["site", "service"])["units"].transform(
        lambda s: s.fillna(s.median()))                                              # fill gaps with site median
    usage["cost_usd"] = (usage["units"] * usage["unit_cost"]).round(2)
    usage = usage.drop(columns="period")
    log("clean", f"usage: removed {before - len(usage)} duplicates, filled {missing} missing values")
    log("clean", "standardised column names, dates and region labels across all inputs")
    return budget, quotes, kpi, usage


# --------------------------------------------------------------------- 3. validate
def validate(budget, quotes, expected, kpi, usage):
    checks = [
        ("API returned every record", len(quotes) == expected, True),
        ("No duplicate quote IDs", quotes["quote_id"].is_unique, True),
        ("Every quote maps to a known site", quotes["region"].notna().all(), True),
        ("Every quote maps to a budgeted GL code", quotes["gl_name"].notna().all(), True),
        ("No negative quote amounts", (quotes["amount_usd"] >= 0).all(), True),
        ("Budget has 12 months for every site and GL", budget.groupby(["site", "gl_code"]).size().eq(12).all(), True),
        ("Regions are valid in all inputs",
         set(budget["region"]) | set(kpi["region"]) | set(usage["region"]) <= VALID_REGIONS, True),
        ("KPI scores between 0 and 100", kpi["score_pct"].between(0, 100).all(), False),
        ("No missing usage after cleaning", usage["units"].notna().all(), False),
        ("Usage has 12 months for every site and service",
         usage.groupby(["site", "service"]).size().eq(12).all(), False),
    ]
    report = pd.DataFrame(checks, columns=["check", "passed", "critical"])
    report.to_csv(os.path.join(OUT, "data_quality_report.csv"), index=False)
    for c, ok, crit in checks:
        log("validate", f"{'PASS' if ok else 'FAIL'}  {c}")
    if not report.loc[report["critical"], "passed"].all():
        log("validate", "critical check failed: stopping before any report is produced")
        sys.exit(1)


# --------------------------------------------------------------------- 4. model
def model(budget, quotes, kpi, usage):
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    for name, df in [("budget", budget), ("quotes", quotes), ("kpi", kpi), ("usage", usage)]:
        df.to_sql(name, con, index=False)
    results = {}
    for path in sorted(glob.glob(os.path.join(SQL_DIR, "*.sql"))):
        name = os.path.splitext(os.path.basename(path))[0]
        with open(path) as f:
            results[name] = pd.read_sql_query(f.read(), con)
        log("model", f"{name}.sql -> {len(results[name])} rows")
    con.close()
    return results


# --------------------------------------------------------------------- 5. output
def output(results):
    for name, df in results.items():
        df.to_csv(os.path.join(OUT, f"{name}.csv"), index=False)
    with pd.ExcelWriter(os.path.join(OUT, "monthly_report_tables.xlsx")) as xl:
        for name, df in results.items():
            df.to_excel(xl, sheet_name=name[:31], index=False)

    bvc = results["budget_vs_committed"]
    budget, committed = bvc["budget_usd"].sum(), bvc["committed_usd"].sum()
    pending = results["pre_approvals"]
    log("output", f"wrote {len(results)} tables to {OUT}/ (CSV and Excel)")
    log("output", f"FY budget ${budget:,.0f} | committed ${committed:,.0f} "
                  f"({committed / budget:.1%}) | {len(pending)} quotes awaiting approval")


if __name__ == "__main__":
    budget, quotes, expected, kpi, usage = ingest()
    budget, quotes, kpi, usage = clean(budget, quotes, kpi, usage)
    validate(budget, quotes, expected, kpi, usage)
    results = model(budget, quotes, kpi, usage)
    output(results)
