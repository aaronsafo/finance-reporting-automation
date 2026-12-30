"""
Build the monthly PowerPoint report pack from the pipeline outputs.

Reads  data/outputs/*.csv
Writes data/outputs/Meridian_Monthly_Report.pptx

Charts are native PowerPoint charts, so readers can still edit them.
Run from the repo root after pipeline.py:  python scripts/build_report_pack.py
"""

import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

OUT = "data/outputs"
bvc = pd.read_csv(f"{OUT}/budget_vs_committed.csv")
monthly = pd.read_csv(f"{OUT}/monthly_spend.csv")
pre = pd.read_csv(f"{OUT}/pre_approvals.csv")
kpi = pd.read_csv(f"{OUT}/kpi_summary.csv")
dq = pd.read_csv(f"{OUT}/data_quality_report.csv")

NAVY, BLUE, AMBER = RGBColor(0x0B, 0x1F, 0x3A), RGBColor(0x1F, 0x6F, 0xEB), RGBColor(0xE0, 0x9A, 0x10)
RED, GREEN, GREY, DARK = RGBColor(0xD6, 0x3B, 0x3B), RGBColor(0x1E, 0x9E, 0x5A), RGBColor(0x6B, 0x77, 0x85), RGBColor(0x1B, 0x2A, 0x3A)
REGIONS = ["Americas", "EMEA", "APAC"]
DASHBOARD_URL = "https://aaronsafo.github.io/finance-reporting-automation/"
as_of = pd.to_datetime(monthly["month"].max()).strftime("%B %Y")
months = [pd.to_datetime(m).strftime("%b") for m in sorted(monthly.month.unique())]


def usd(v, short=False):
    sign, v = ("-" if v < 0 else ""), abs(v)
    if short and v >= 1e6:
        return f"{sign}${v / 1e6:,.2f}M"
    if short and v >= 1e3:
        return f"{sign}${v / 1e3:,.0f}K"
    return f"{sign}${v:,.0f}"


prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, value, size=14, bold=False, colour=DARK, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    lines = value if isinstance(value, list) else [value]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        run = p.add_run()
        run.text = line
        run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, colour
        p.space_after = Pt(8)
    return box


def new_slide(title, subtitle=""):
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(1.1))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()
    text(s, 0.5, 0.18, 11, 0.5, title, 26, True, RGBColor(0xFF, 0xFF, 0xFF))
    if subtitle:
        text(s, 0.5, 0.65, 11, 0.4, subtitle, 13, False, RGBColor(0xB8, 0xC4, 0xD0))
    text(s, 0.5, 7.0, 12.3, 0.3, f"Meridian Data Infrastructure · Monthly report · {as_of} · Fictional data",
         9, False, GREY)
    return s


def kpi_tile(slide, x, label, value, note, colour=DARK):
    tile = slide.shapes.add_shape(1, Inches(x), Inches(1.5), Inches(2.9), Inches(1.5))
    tile.fill.solid()
    tile.fill.fore_color.rgb = RGBColor(0xF3, 0xF5, 0xF8)
    tile.line.fill.background()
    text(slide, x + 0.2, 1.6, 2.6, 0.3, label, 11, False, GREY)
    text(slide, x + 0.2, 1.9, 2.6, 0.6, value, 24, True, colour)
    text(slide, x + 0.2, 2.5, 2.6, 0.4, note, 10, False, GREY)


def table(slide, x, y, w, df, col_widths=None, font=11):
    rows, cols = df.shape[0] + 1, df.shape[1]
    shape = slide.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(0.4 * rows))
    t = shape.table
    for j, col in enumerate(df.columns):
        t.cell(0, j).text = str(col)
        if col_widths:
            t.columns[j].width = Inches(col_widths[j])
    for i, row in enumerate(df.itertuples(index=False), start=1):
        for j, val in enumerate(row):
            t.cell(i, j).text = str(val)
    for i in range(rows):
        for j in range(cols):
            for p in t.cell(i, j).text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(font)
                    r.font.bold = i == 0
    return t


def style_chart(chart, legend=True):
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(11)
    chart.font.size = Pt(11)


# ------------------------------------------------------------------ 1. title
s = prs.slides.add_slide(BLANK)
bg = s.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height)
bg.fill.solid()
bg.fill.fore_color.rgb = NAVY
bg.line.fill.background()
text(s, 0.8, 2.4, 11, 1, "Global Budget & Spend Report", 40, True, RGBColor(0xFF, 0xFF, 0xFF))
text(s, 0.8, 3.3, 11, 0.6, f"Meridian Data Infrastructure · FY2026 · Data as of {as_of}", 18, False,
     RGBColor(0xB8, 0xC4, 0xD0))
text(s, 0.8, 5.6, 11, 0.8, ["Produced automatically by the monthly reporting pipeline.",
                            f"Live dashboard: {DASHBOARD_URL}"], 12, False, RGBColor(0xB8, 0xC4, 0xD0))

# ------------------------------------------------------------------ 2. summary
tb, tc = bvc.budget_usd.sum(), bvc.committed_usd.sum()
over_n = (pre.budget_check == "Over budget").sum()
reg = bvc.groupby("region")[["budget_usd", "committed_usd"]].sum()
reg["pct"] = reg.committed_usd / reg.budget_usd * 100
worst_site = bvc.groupby("site")[["budget_usd", "committed_usd"]].sum().eval("committed_usd / budget_usd").idxmax()
kpi_ytd = kpi.groupby("region").avg_score_pct.mean()

s = new_slide("Summary", f"FY2026 position as of {as_of}")
kpi_tile(s, 0.5, "Total budget", usd(tb, True), "FY2026, all regions")
kpi_tile(s, 3.6, "Committed spend", usd(tc, True), f"{tc / tb:.1%} of budget", BLUE)
kpi_tile(s, 6.7, "Budget remaining", usd(tb - tc, True), "Budget less committed", GREEN)
kpi_tile(s, 9.8, "Awaiting approval", f"{len(pre)} quotes", f"{usd(pre.amount_usd.sum(), True)} · {over_n} over budget", AMBER)
messages = [
    f"• EMEA is {reg.loc['EMEA', 'pct'] - 100:.1f}% over budget, driven by network cabling. {worst_site} is the highest site at "
    f"{bvc[bvc.site == worst_site].committed_usd.sum() / bvc[bvc.site == worst_site].budget_usd.sum():.0%} of budget.",
    f"• APAC has used only {reg.loc['APAC', 'pct']:.0f}% of its budget, leaving {usd(reg.loc['APAC', 'budget_usd'] - reg.loc['APAC', 'committed_usd'], True)} unspent.",
    f"• {over_n} of the {len(pre)} quotes awaiting approval would take their budget line over. Review these before sign-off.",
    f"• APAC KPI performance is below target at {kpi_ytd['APAC']:.1f}% year to date, against 90%.",
]
text(s, 0.5, 3.4, 12.3, 3.2, ["Key messages"] + messages, 15)

# ------------------------------------------------------------------ 3. budget by region
s = new_slide("Budget vs committed spend by region", "Full year, USD")
rows = []
for r in REGIONS + ["Total"]:
    sub = bvc if r == "Total" else bvc[bvc.region == r]
    b, c = sub.budget_usd.sum(), sub.committed_usd.sum()
    rows.append([r, usd(b), usd(c), usd(sub.pending_usd.sum()), usd(b - c), f"{c / b:.1%}"])
table(s, 0.5, 1.5, 12.3, pd.DataFrame(rows, columns=["Region", "Budget", "Committed", "Pending approval",
                                                     "Remaining", "% used"]), font=14)

# ------------------------------------------------------------------ 4. by site
s = new_slide("Budget used by site", "Committed spend as a % of full-year budget")
site = bvc.groupby("site")[["budget_usd", "committed_usd"]].sum()
site["pct"] = (site.committed_usd / site.budget_usd * 100).round(1)
site = site.sort_values("pct")
cd = CategoryChartData()
cd.categories = list(site.index)
cd.add_series("% of budget used", list(site.pct))
chart = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.5), Inches(1.4), Inches(8.3), Inches(5.4), cd).chart
style_chart(chart, legend=False)
plot = chart.plots[0]
plot.has_data_labels = True
plot.data_labels.number_format, plot.data_labels.number_format_is_linked = '0"%"', False
for i, pct in enumerate(site.pct):
    point = plot.series[0].points[i]
    point.format.fill.solid()
    point.format.fill.fore_color.rgb = RED if pct > 100 else (AMBER if pct < 90 else BLUE)
text(s, 9.1, 1.6, 3.8, 4, ["What this shows",
                           "Red sites are over budget, amber sites have used less than 90%.",
                           "The three EMEA sites are over budget. TOK1 and SYD1 have the most headroom."], 13)

# ------------------------------------------------------------------ 5. monthly trend
s = new_slide("Monthly spend vs budget", "Cumulative committed spend against cumulative budget")
for i, r in enumerate(REGIONS):
    m = monthly[monthly.region == r].sort_values("month")
    cd = CategoryChartData()
    cd.categories = months
    cd.add_series("Committed", [round(v / 1e6, 2) for v in m.cumulative_committed_usd])
    cd.add_series("Budget", [round(v / 1e6, 2) for v in m.cumulative_budget_usd])
    chart = s.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(0.4 + i * 4.2), Inches(1.6), Inches(4.1), Inches(4.6),
                               cd).chart
    style_chart(chart)
    chart.has_title = True
    chart.chart_title.text_frame.text = f"{r} ($M)"
    chart.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(14)
    chart.series[0].format.line.color.rgb = BLUE
    chart.series[1].format.line.color.rgb = GREY
    gap = m.cumulative_committed_usd.iloc[-1] - m.cumulative_budget_usd.iloc[-1]
    text(s, 0.6 + i * 4.2, 6.25, 3.8, 0.4, f"{usd(abs(gap), True)} {'over' if gap > 0 else 'under'} budget",
         13, True, RED if gap > 0 else GREEN, PP_ALIGN.CENTER)

# ------------------------------------------------------------------ 6. pre-approvals
s = new_slide("Quotes awaiting approval", f"{len(pre)} quotes worth {usd(pre.amount_usd.sum())} · "
                                          f"{over_n} would take their budget line over")
top = pre[pre.budget_check == "Over budget"].head(10)
tbl = pd.DataFrame({
    "Quote": top.quote_id, "Site": top.site, "GL code": top.gl_name, "Vendor": top.vendor,
    "Amount": top.amount_usd.map(usd), "Budget left": top.budget_remaining_usd.map(usd),
    "LOM": top.lom_status, "ROM": top.rom_status})
table(s, 0.5, 1.4, 12.3, tbl, [1.2, 0.9, 2.6, 2.0, 1.4, 1.5, 1.3, 1.4], font=11)
text(s, 0.5, 6.2, 12.3, 0.5, f"Showing quotes that would exceed budget. The full list is on the dashboard: {DASHBOARD_URL}",
     11, False, GREY)

# ------------------------------------------------------------------ 7. KPI
s = new_slide("KPI performance", "Monthly average KPI score by region, target 90%")
cd = CategoryChartData()
cd.categories = months
for r in REGIONS:
    cd.add_series(r, list(kpi[kpi.region == r].sort_values("month").avg_score_pct))
cd.add_series("Target", [90] * len(months))
chart = s.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(0.5), Inches(1.4), Inches(8.5), Inches(5.4), cd).chart
style_chart(chart)
chart.value_axis.minimum_scale, chart.value_axis.maximum_scale = 80, 100
for ser, col in zip(chart.series, [BLUE, AMBER, RED, GREY]):
    ser.format.line.color.rgb = col
fails = kpi.groupby("region").kpis_failed.sum()
text(s, 9.3, 1.6, 3.6, 4.5, ["Year to date"] + [f"{r}: {kpi_ytd[r]:.1f}% average, {fails[r]} KPIs below target"
                                                for r in REGIONS], 13)

# ------------------------------------------------------------------ 8. data quality
s = new_slide("Data quality", "Checks run automatically before this report was produced")
dq_tbl = pd.DataFrame({"Check": dq.check, "Severity": dq.critical.map({True: "Critical", False: "Warning"}),
                       "Result": dq.passed.map({True: "Pass", False: "Fail"})})
table(s, 0.5, 1.4, 12.3, dq_tbl, [8.3, 2.0, 2.0], font=12)

path = f"{OUT}/Meridian_Monthly_Report.pptx"
prs.save(path)
print(f"[pack     ] wrote {path} ({len(prs.slides)} slides)")
