"""
Build the dashboard: one self-contained HTML page from the pipeline outputs.

Reads  data/outputs/*.csv
Writes docs/index.html   (GitHub Pages serves the /docs folder as a website)

Charts are drawn as inline SVG by this script, so the page has no external
dependencies and works anywhere. Run from the repo root after pipeline.py:
    python scripts/build_dashboard.py
"""

import html
import os
from datetime import datetime, timezone

import pandas as pd

OUT = "data/outputs"
DOCS = "docs"
os.makedirs(DOCS, exist_ok=True)

bvc = pd.read_csv(f"{OUT}/budget_vs_committed.csv")
monthly = pd.read_csv(f"{OUT}/monthly_spend.csv")
pre = pd.read_csv(f"{OUT}/pre_approvals.csv")
kpi = pd.read_csv(f"{OUT}/kpi_summary.csv")
dq = pd.read_csv(f"{OUT}/data_quality_report.csv")

REGIONS = ["Americas", "EMEA", "APAC"]
BLUE, AMBER, RED, GREEN, MUTED, GRID = "#4EA8FF", "#F2B134", "#FF5A5F", "#3DD68C", "#9AA8C1", "#24304D"
as_of = pd.to_datetime(monthly["month"].max()).strftime("%B %Y")
generated = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


def usd(v, short=False):
    sign, v = ("-" if v < 0 else ""), abs(v)
    if short and v >= 1e6:
        return f"{sign}${v / 1e6:,.2f}M"
    if short and v >= 1e3:
        return f"{sign}${v / 1e3:,.0f}K"
    return f"{sign}${v:,.0f}"


def esc(s):
    return html.escape(str(s))


def card(label, value, note="", colour="#FFFFFF"):
    return (f'<div class="card kpi"><div class="label">{label}</div>'
            f'<div class="value" style="color:{colour}">{value}</div>'
            f'<div class="note">{note}</div></div>')


# ------------------------------------------------------------------ charts (SVG)
def hbar_pct(rows, width=560, row_h=30, label_w=90):
    """Horizontal bars of % committed, with a 100% budget line."""
    h = row_h * len(rows) + 30
    scale = (width - label_w - 60) / 120
    x100 = label_w + 100 * scale
    out = [f'<svg viewBox="0 0 {width} {h}" role="img" aria-label="Percent of budget committed by site">']
    for i, (name, pct) in enumerate(rows):
        y = i * row_h + 8
        colour = RED if pct > 100 else (AMBER if pct < 90 else BLUE)
        out.append(f'<text x="{label_w - 10}" y="{y + 15}" class="axis" text-anchor="end">{esc(name)}</text>')
        out.append(f'<rect x="{label_w}" y="{y}" width="{min(pct, 120) * scale:.1f}" height="20" rx="3" fill="{colour}">'
                   f'<title>{esc(name)}: {pct:.1f}% of budget committed</title></rect>')
        out.append(f'<text x="{label_w + min(pct, 120) * scale + 6:.1f}" y="{y + 15}" class="val">{pct:.0f}%</text>')
    out.append(f'<line x1="{x100:.1f}" x2="{x100:.1f}" y1="0" y2="{h - 22}" stroke="{MUTED}" stroke-dasharray="4 3"/>')
    out.append(f'<text x="{x100:.1f}" y="{h - 6}" class="axis" text-anchor="middle">100% of budget</text></svg>')
    return "".join(out)


def line_chart(series, labels, width=360, height=200, ymin=None, ymax=None, fmt=usd, ref=None):
    """Simple multi-line chart. series = [(name, values, colour, dashed)]."""
    left, right, top, bottom = 52, 10, 12, 24
    allv = [v for _, vals, _, _ in series for v in vals] + ([ref] if ref is not None else [])
    lo = min(allv) if ymin is None else ymin
    hi = max(allv) if ymax is None else ymax
    sx = (width - left - right) / (len(labels) - 1)
    sy = (height - top - bottom) / ((hi - lo) or 1)
    y = lambda v: height - bottom - (v - lo) * sy
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Monthly trend">']
    for t in [lo, (lo + hi) / 2, hi]:
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="{GRID}"/>')
        out.append(f'<text x="{left - 6}" y="{y(t) + 4:.1f}" class="axis" text-anchor="end">{fmt(t)}</text>')
    for i, lab in enumerate(labels):
        if i % 2 == 0:
            out.append(f'<text x="{left + i * sx:.1f}" y="{height - 6}" class="axis" text-anchor="middle">{lab}</text>')
    if ref is not None:
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y(ref):.1f}" y2="{y(ref):.1f}" '
                   f'stroke="{RED}" stroke-dasharray="4 3"/>')
    for name, vals, colour, dashed in series:
        pts = " ".join(f"{left + i * sx:.1f},{y(v):.1f}" for i, v in enumerate(vals))
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        out.append(f'<polyline points="{pts}" fill="none" stroke="{colour}" stroke-width="2.5"{dash}/>')
        for i, v in enumerate(vals):
            out.append(f'<circle cx="{left + i * sx:.1f}" cy="{y(v):.1f}" r="3" fill="{colour}">'
                       f'<title>{esc(name)} {labels[i]}: {fmt(v)}</title></circle>')
    out.append("</svg>")
    return "".join(out)


def legend(items):
    return '<div class="legend">' + "".join(
        f'<span><i style="background:{c}"></i>{n}</span>' for n, c in items) + "</div>"


# ------------------------------------------------------------------ tab 1: budget overview
tb, tc = bvc["budget_usd"].sum(), bvc["committed_usd"].sum()
pend_val, pend_n = pre["amount_usd"].sum(), len(pre)
over_n = (pre["budget_check"] == "Over budget").sum()

overview_cards = "".join([
    card("Total budget", usd(tb), "FY2026, all regions"),
    card("Committed spend", usd(tc), f"{tc / tb:.1%} of budget", BLUE),
    card("Budget remaining", usd(tb - tc), "Budget less committed", GREEN if tb > tc else RED),
    card("Awaiting approval", f"{pend_n} quotes", f"{usd(pend_val)} · {over_n} would exceed budget", AMBER),
])

reg_cat = bvc.pivot_table(index="region", columns="category", values=["budget_usd", "committed_usd"], aggfunc="sum")
rows = ""
for r in REGIONS + ["Total"]:
    sub = bvc if r == "Total" else bvc[bvc.region == r]
    b, c = sub.budget_usd.sum(), sub.committed_usd.sum()
    bau = sub[sub.category == "BAU"]
    cab = sub[sub.category == "BAU Cabling"]
    pct = c / b * 100
    cls = ' class="total"' if r == "Total" else ""
    rows += (f"<tr{cls}><td>{r}</td><td>{usd(bau.budget_usd.sum())}</td><td>{usd(bau.committed_usd.sum())}</td>"
             f"<td>{usd(cab.budget_usd.sum())}</td><td>{usd(cab.committed_usd.sum())}</td>"
             f"<td>{usd(b)}</td><td>{usd(c)}</td>"
             f'<td style="color:{RED if pct > 100 else MUTED}">{pct:.1f}%</td></tr>')
region_table = ("<table><thead><tr><th>Region</th><th>BAU budget</th><th>BAU committed</th><th>Cabling budget</th>"
                "<th>Cabling committed</th><th>Total budget</th><th>Total committed</th><th>% used</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>")

site = bvc.groupby("site")[["budget_usd", "committed_usd"]].sum()
site_rows = [(s, v.committed_usd / v.budget_usd * 100) for s, v in site.sort_values(
    "committed_usd", ascending=False).iterrows()]
site_rows.sort(key=lambda x: -x[1])

gl = bvc.groupby("gl_name")[["budget_usd", "committed_usd"]].sum()
gl["pct"] = gl.committed_usd / gl.budget_usd * 100
gl_rows = [(n, v.pct) for n, v in gl.sort_values("pct", ascending=False).iterrows()]

tab_overview = f"""
<div class="grid4">{overview_cards}</div>
<div class="card"><h2>Budget and committed spend by region</h2>{region_table}</div>
<div class="grid2">
  <div class="card"><h2>Budget used by site</h2><p class="sub">Red = over budget · amber = under 90%</p>{hbar_pct(site_rows)}</div>
  <div class="card"><h2>Budget used by GL code</h2><p class="sub">Network cabling is the only line over budget</p>{hbar_pct(gl_rows, label_w=170)}</div>
</div>"""

# ------------------------------------------------------------------ tab 2: monthly spend
labels = [pd.to_datetime(m).strftime("%b") for m in sorted(monthly.month.unique())]
spend_charts = ""
for r in REGIONS:
    m = monthly[monthly.region == r].sort_values("month")
    b_end, c_end = m.cumulative_budget_usd.iloc[-1], m.cumulative_committed_usd.iloc[-1]
    gap = c_end - b_end
    note = f"{usd(abs(gap), True)} {'over' if gap > 0 else 'under'} budget"
    spend_charts += (f'<div class="card"><h2>{r}</h2><p class="sub" style="color:{RED if gap > 0 else GREEN}">{note}</p>'
                     + line_chart([("Cumulative budget", list(m.cumulative_budget_usd), MUTED, True),
                                   ("Cumulative committed", list(m.cumulative_committed_usd), BLUE, False)],
                                  labels, fmt=lambda v: usd(v, True), ymin=0) + "</div>")
tab_monthly = (f'{legend([("Cumulative committed", BLUE), ("Cumulative budget", MUTED)])}'
               f'<div class="grid3">{spend_charts}</div>')

# ------------------------------------------------------------------ tab 3: pre-approvals
pre_cards = "".join([
    card("Awaiting approval", str(pend_n), "Submitted quotes"),
    card("Value awaiting", usd(pend_val), "All regions", AMBER),
    card("ROM approved, awaiting LOM", str((pre.rom_status == "Approved").sum()), "One sign-off away"),
    card("Would exceed budget", str(over_n), "Against remaining budget for the line", RED),
])
pre_rows = ""
for _, q in pre.iterrows():
    badge = "bad" if q.budget_check == "Over budget" else "ok"
    pre_rows += (f'<tr data-region="{q.region}"><td>{esc(q.quote_id)}</td><td>{esc(q.created_date)}</td>'
                 f"<td>{q.region}</td><td>{q.site}</td><td>{q.gl_code} · {esc(q.gl_name)}</td><td>{esc(q.vendor)}</td>"
                 f"<td>{usd(q.amount_usd)}</td><td>{usd(q.budget_remaining_usd)}</td>"
                 f'<td>{q.lom_status}</td><td>{q.rom_status}</td><td><span class="badge {badge}">{q.budget_check}</span></td></tr>')
tab_pre = f"""
<div class="grid4">{pre_cards}</div>
<div class="card"><div class="row"><h2>Quotes awaiting approval</h2>
<label>Region <select id="regionFilter"><option>All regions</option>{''.join(f'<option>{r}</option>' for r in REGIONS)}</select></label></div>
<div class="scroll"><table id="preTable"><thead><tr><th>Quote</th><th>Created</th><th>Region</th><th>Site</th><th>GL code</th><th>Vendor</th>
<th>Amount</th><th>Budget remaining</th><th>LOM</th><th>ROM</th><th>Budget check</th></tr></thead><tbody>{pre_rows}</tbody></table></div></div>"""

# ------------------------------------------------------------------ tab 4: KPI
kpi_cards, kpi_charts = "", ""
for r in REGIONS:
    k = kpi[kpi.region == r].sort_values("month")
    ytd = k.avg_score_pct.mean()
    colour = GREEN if ytd >= 93 else (AMBER if ytd >= 90 else RED)
    kpi_cards += card(f"{r} · YTD score", f"{ytd:.1f}%", f"{k.kpis_failed.sum()} KPIs below target this year", colour)
    kpi_charts += (f'<div class="card"><h2>{r}</h2><p class="sub">Monthly average score vs 90% target</p>'
                   + line_chart([(r, list(k.avg_score_pct), BLUE, False)], labels, ymin=70, ymax=100,
                                fmt=lambda v: f"{v:.0f}%", ref=90) + "</div>")
worst = kpi.sort_values("avg_score_pct").head(1).iloc[0]
tab_kpi = f"""
<div class="grid3">{kpi_cards}</div>
<div class="card callout">Lowest month: <b>{worst.region}, {pd.to_datetime(worst.month).strftime('%B')}</b> at
<b>{worst.avg_score_pct:.1f}%</b>, with {int(worst.kpis_failed)} of {int(worst.kpis_measured)} KPIs below target.</div>
<div class="grid3">{kpi_charts}</div>"""

# ------------------------------------------------------------------ tab 5: data quality
dq_rows = "".join(f'<tr><td>{esc(c.check)}</td><td>{"Critical" if c.critical else "Warning"}</td>'
                  f'<td><span class="badge {"ok" if c.passed else "bad"}">{"Pass" if c.passed else "Fail"}</span></td></tr>'
                  for c in dq.itertuples())
tab_dq = f"""
<div class="card"><h2>Data quality checks</h2><p class="sub">Run automatically before every report. If a critical
check fails, the pipeline stops and no report is published.</p>
<table><thead><tr><th>Check</th><th>Severity</th><th>Result</th></tr></thead><tbody>{dq_rows}</tbody></table></div>"""

# ------------------------------------------------------------------ page
TABS = [("overview", "Budget overview", tab_overview), ("monthly", "Monthly spend", tab_monthly),
        ("pre", "Pre-approvals", tab_pre), ("kpi", "KPI performance", tab_kpi), ("dq", "Data quality", tab_dq)]
nav = "".join(f'<button class="tab{" active" if i == 0 else ""}" data-tab="{k}">{n}</button>'
              for i, (k, n, _) in enumerate(TABS))
panels = "".join(f'<section id="{k}" class="panel{" active" if i == 0 else ""}">{body}</section>'
                 for i, (k, _, body) in enumerate(TABS))

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Meridian · Global Budget & Spend Overview FY2026</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;font-family:"Segoe UI",Inter,system-ui,sans-serif;color:#E6ECF5;
background:linear-gradient(135deg,#0B1224,#16213A);min-height:100vh}}
header{{padding:24px 32px 0;display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end;justify-content:space-between}}
.brand{{display:flex;gap:14px;align-items:center}}
.logo{{width:44px;height:44px;border-radius:10px;background:linear-gradient(135deg,#4EA8FF,#7B61FF);
display:flex;align-items:center;justify-content:center;font-weight:700;font-size:20px}}
h1{{margin:0;font-size:24px}} .meta{{font-size:13px;color:{MUTED}}}
nav{{padding:18px 32px 0;display:flex;flex-wrap:wrap;gap:6px;border-bottom:1px solid {GRID}}}
.tab{{background:none;border:0;color:{MUTED};font:inherit;font-size:14px;padding:12px 16px;cursor:pointer;
border-bottom:3px solid transparent;min-height:44px}}
.tab.active{{color:#fff;border-bottom-color:{BLUE};font-weight:600}}
main{{padding:24px 32px 48px;max-width:1500px}}
.panel{{display:none}} .panel.active{{display:block}}
.card{{background:#16213A;border:1px solid {GRID};border-radius:10px;padding:18px 20px;margin-bottom:16px}}
.grid2,.grid3,.grid4{{display:grid;gap:16px}}
.grid2{{grid-template-columns:repeat(auto-fit,minmax(420px,1fr))}}
.grid3{{grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}}
.grid4{{grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}}
.kpi .label{{font-size:13px;color:{MUTED}}} .kpi .value{{font-size:28px;font-weight:700;margin:6px 0}}
.kpi .note{{font-size:12px;color:{MUTED}}}
h2{{margin:0 0 6px;font-size:16px}} .sub{{margin:0 0 12px;font-size:12px;color:{MUTED}}}
table{{width:100%;border-collapse:collapse;font-size:13px}}
th{{text-align:left;color:{MUTED};font-weight:600;font-size:12px;padding:10px 8px;border-bottom:1px solid {GRID}}}
td{{padding:9px 8px;border-bottom:1px solid rgba(36,48,77,.6)}}
tr.total td{{font-weight:700;border-top:1px solid {GRID}}}
.scroll{{overflow-x:auto}}
svg{{width:100%;height:auto}} .axis{{fill:{MUTED};font-size:11px}} .val{{fill:#E6ECF5;font-size:11px}}
.legend{{display:flex;gap:18px;margin:0 0 12px;font-size:12px;color:{MUTED}}}
.legend i{{display:inline-block;width:12px;height:3px;margin-right:6px;vertical-align:middle}}
.badge{{padding:3px 9px;border-radius:12px;font-size:12px;white-space:nowrap}}
.badge.ok{{background:rgba(61,214,140,.15);color:{GREEN}}} .badge.bad{{background:rgba(255,90,95,.15);color:{RED}}}
.row{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:10px}}
select{{background:#0F1830;color:#E6ECF5;border:1px solid {GRID};border-radius:6px;padding:8px 10px;font:inherit;min-height:40px}}
.callout{{border-left:0;background:rgba(78,168,255,.08);border-color:rgba(78,168,255,.3);font-size:14px}}
footer{{padding:0 32px 32px;font-size:12px;color:{MUTED}}}
</style></head><body>
<header><div class="brand"><div class="logo">M</div><div><h1>Global Budget &amp; Spend Overview FY2026</h1>
<div class="meta">Meridian Data Infrastructure · Data as of {as_of}</div></div></div>
<div class="meta">Generated automatically {generated}</div></header>
<nav>{nav}</nav>
<main>{panels}</main>
<footer>Fictional data for portfolio purposes. Built by Aaron Safo · Python, SQL, GitHub Actions.</footer>
<script>
document.querySelectorAll('.tab').forEach(function (b) {{
  b.addEventListener('click', function () {{
    document.querySelectorAll('.tab,.panel').forEach(function (e) {{ e.classList.remove('active'); }});
    b.classList.add('active');
    document.getElementById(b.dataset.tab).classList.add('active');
  }});
}});
document.getElementById('regionFilter').addEventListener('change', function (e) {{
  var v = e.target.value;
  document.querySelectorAll('#preTable tbody tr').forEach(function (r) {{
    r.style.display = (v === 'All regions' || r.dataset.region === v) ? '' : 'none';
  }});
}});
</script></body></html>"""

with open(os.path.join(DOCS, "index.html"), "w", encoding="utf-8") as f:
    f.write(page)
print(f"[dashboard] wrote {DOCS}/index.html (data as of {as_of})")
