"""
Generate fictional input data for Meridian Data Infrastructure, FY2026.

Creates the four raw inputs the reporting pipeline reads, in the same shape
they would arrive in real life:

  data/raw/budget_input.xlsx         manual Excel budget, maintained by finance
  data/raw/quote_tracker_api/*.json  paged JSON export from the quote tracker API
  data/raw/kpi_scores.csv            monthly KPI scores by region
  data/raw/usage_report.csv          raw usage export (deliberately messy)

All data is fictional. Run from the repo root:  python scripts/generate_data.py
"""

import json
import os

import numpy as np
import pandas as pd

rng = np.random.default_rng(42)  # fixed seed: same data every run

RAW = "data/raw"
API = os.path.join(RAW, "quote_tracker_api")
os.makedirs(API, exist_ok=True)

YEAR = 2026
MONTHS = pd.date_range(f"{YEAR}-01-01", periods=12, freq="MS")

# ---------------------------------------------------------------- reference
SITES = pd.DataFrame({
    "site": ["NYC1", "NJ2", "DAL1", "LON1", "LON2", "FRA1", "SIN1", "TOK1", "SYD1"],
    "region": ["Americas"] * 3 + ["EMEA"] * 3 + ["APAC"] * 3,
    "size": [1.4, 1.0, 0.8, 1.3, 0.9, 0.8, 1.0, 0.9, 0.6],  # relative site scale
})

GL = pd.DataFrame({
    "gl_code": [630010, 630020, 630030, 630045, 630055, 630070, 630080],
    "gl_name": ["Electricity & Utilities", "Cooling Maintenance", "Generator Maintenance",
                "Cleaning", "Building Interior R&M", "Security Services", "Network Cabling"],
    "category": ["BAU", "BAU", "BAU", "BAU", "BAU", "BAU", "BAU Cabling"],
    "annual_base_usd": [900_000, 260_000, 140_000, 90_000, 120_000, 150_000, 220_000],
})

VENDORS = {
    630010: ["GridPower Ltd", "Metro Energy"],
    630020: ["CoolTech Services", "ArcticAir"],
    630030: ["GenServe", "PowerBackup Co"],
    630045: ["BrightClean", "SparkleFM"],
    630055: ["Interiors Plus", "BuildRight"],
    630070: ["SecureGuard", "Sentinel Security"],
    630080: ["FibreLink", "CableWorks", "NetPath Solutions"],
}
USERS = ["asmith", "bjones", "cpatel", "dlee", "ekim", "fgarcia", "gmuller", "htanaka"]

# ---------------------------------------------------------------- 1. budget (manual Excel)
budget_rows = []
for _, s in SITES.iterrows():
    for _, g in GL.iterrows():
        annual = g.annual_base_usd * s["size"] * rng.uniform(0.9, 1.1)
        for m in MONTHS:
            budget_rows.append({
                "Region": s.region, "Site": s.site, "GL Code": g.gl_code,
                "GL Name": g.gl_name, "Category": g.category,
                "Month": m.strftime("%b-%Y"), "Budget (USD)": round(annual / 12, 2),
            })
budget = pd.DataFrame(budget_rows)
budget.to_excel(os.path.join(RAW, "budget_input.xlsx"), index=False, sheet_name="Budget FY2026")

# ---------------------------------------------------------------- 2. quote tracker (paged JSON API)
# Spend runs close to budget, with three built-in stories:
#   - EMEA network cabling overruns (LON1/LON2 upgrade programme)
#   - APAC under-spends (TOK1 and SYD1 projects slipped)
#   - a backlog of quotes still awaiting approval in December
SPEND_FACTOR = {"LON1": 1.05, "LON2": 1.08, "TOK1": 0.82, "SYD1": 0.78}
CABLING_EMEA_FACTOR = 1.45

quotes = []
qid = 10_000
for _, s in SITES.iterrows():
    for _, g in GL.iterrows():
        month_budget = budget[(budget.Site == s.site) & (budget["GL Code"] == g.gl_code)]["Budget (USD)"].iloc[0]
        factor = SPEND_FACTOR.get(s.site, 1.0)
        if g.gl_code == 630080 and s.region == "EMEA":
            factor *= CABLING_EMEA_FACTOR
        for m in MONTHS:
            target = month_budget * factor * rng.normal(1.0, 0.08)
            n = rng.integers(2, 5)  # quotes per site / GL / month
            weights = rng.dirichlet(np.ones(n))
            for w in weights:
                qid += 1
                created = m + pd.Timedelta(days=int(rng.integers(0, 27)))
                amount = round(target * w, 2)
                if m.month == 12 and rng.random() < 0.25:
                    status, lom, rom = "Submitted", "Awaiting", rng.choice(["Awaiting", "Approved"])
                elif rng.random() < 0.04:
                    status, lom, rom = "Cancelled", "Rejected", "Rejected"
                else:
                    status, lom, rom = "Approved", "Approved", "Approved"
                quotes.append({
                    "quoteId": f"Q-{qid}",
                    "createdBy": str(rng.choice(USERS)),
                    "createdDate": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "site": s.site,
                    "glCode": int(g.gl_code),
                    "vendor": str(rng.choice(VENDORS[g.gl_code])),
                    "description": f"{g.gl_name} - {s.site} - {created.strftime('%b %Y')}",
                    "amountUsd": amount,
                    "status": status,
                    "lomStatus": lom,
                    "romStatus": str(rom),
                })

# write as an API would serve it: pages of 250 records with paging metadata
PAGE = 250
pages = [quotes[i:i + PAGE] for i in range(0, len(quotes), PAGE)]
for i, page in enumerate(pages, start=1):
    with open(os.path.join(API, f"quotes_page_{i:02d}.json"), "w") as f:
        json.dump({"page": i, "totalPages": len(pages), "totalRecords": len(quotes),
                   "results": page}, f, indent=1)

# ---------------------------------------------------------------- 3. KPI scores (CSV)
KPIS = ["Planned maintenance on time", "Reactive response within SLA", "Cooling uptime",
        "Power uptime", "Security incidents closed", "Cleaning audit score",
        "Work orders closed in month", "Vendor invoices on time"]
REGION_LEVEL = {"Americas": 0.95, "EMEA": 0.93, "APAC": 0.90}
kpi_rows = []
for region, level in REGION_LEVEL.items():
    for m in MONTHS:
        for k in KPIS:
            score = min(100.0, max(60.0, rng.normal(level * 100, 4)))
            if region == "APAC" and m.month in (7, 8) and k == "Reactive response within SLA":
                score -= 15  # a visible dip for the dashboard to surface
            kpi_rows.append({"month": m.strftime("%Y-%m"), "region": region, "kpi": k,
                             "target_pct": 90, "score_pct": round(score, 1)})
pd.DataFrame(kpi_rows).to_csv(os.path.join(RAW, "kpi_scores.csv"), index=False)

# ---------------------------------------------------------------- 4. usage report (messy CSV)
SERVICES = {"Power (kWh)": 0.14, "Cooling (ton-hrs)": 0.09, "Rack space (U)": 45.0}
usage_rows = []
for _, s in SITES.iterrows():
    for m in MONTHS:
        for svc, rate in SERVICES.items():
            base = {"Power (kWh)": 450_000, "Cooling (ton-hrs)": 300_000, "Rack space (U)": 900}[svc]
            units = round(base * s["size"] * rng.normal(1, 0.06))
            usage_rows.append({"Site Name": s.site, "Region": s.region, "Period": m,
                               "Service": svc, "Units": units, "Unit Cost": rate})
usage = pd.DataFrame(usage_rows)

# make it messy, the way real exports are
idx = usage.sample(frac=0.15, random_state=1).index
usage.loc[idx, "Region"] = usage.loc[idx, "Region"].str.upper() + " "           # inconsistent case, stray spaces
fmt = rng.random(len(usage)) < 0.5
usage["Period"] = np.where(fmt, usage["Period"].dt.strftime("%d/%m/%Y"),          # mixed date formats
                           usage["Period"].dt.strftime("%Y-%m-%d"))
usage.loc[usage.sample(frac=0.02, random_state=2).index, "Units"] = np.nan        # missing values
usage = pd.concat([usage, usage.sample(n=12, random_state=3)])                     # duplicate rows
usage.to_csv(os.path.join(RAW, "usage_report.csv"), index=False)

# ---------------------------------------------------------------- summary
print(f"budget_input.xlsx     {len(budget):>6} rows   total ${budget['Budget (USD)'].sum():,.0f}")
print(f"quote_tracker_api     {len(quotes):>6} quotes in {len(pages)} pages")
print(f"kpi_scores.csv        {len(kpi_rows):>6} rows")
print(f"usage_report.csv      {len(usage):>6} rows (messy on purpose)")
