"""
report.py - builds the one-page building summary.

build_report_data() gathers the facts once; to_markdown() and to_pdf() lay
the same facts out in two formats, so the two downloads always agree.
"""
from datetime import date

from fpdf import FPDF

import config
from src import analysis

CAVEAT = ("Upgrade savings come from simulations of ONE representative office building "
          "and are estimates. Actual savings for this building will differ. "
          "'Estimated EUI if applied' simply scales this building's EUI by the simulated "
          "percent savings - a rough indication only.")


def build_report_data(building, berdo, cbecs, targets, sims):
    comp = analysis.building_comparison(building, berdo, cbecs, targets)
    upgrades = []
    for _, row in analysis.top_upgrades(sims, n=3).iterrows():
        pct = row["percent_savings_vs_baseline"]
        upgrades.append({
            "scenario_id": row["scenario_id"],
            "category": row["upgrade_category"],
            "description": row["upgrade_description"],
            "percent_savings": pct,
            "estimated_eui": round(comp["site_eui"] * (1 - pct / 100), 1),
        })
    base = analysis.baseline_row(sims)
    comp["model_baseline_eui"] = None if base is None else base["site_EUI"]
    letter, label = analysis.grade(comp["percentile_all_offices"])
    pct = comp["percentile_all_offices"]
    if pct is None:
        verdict = "Not enough data to grade this building."
    elif pct <= 50:
        verdict = f"Uses less energy per square foot than {100 - pct:.0f}% of Boston offices."
    else:
        verdict = f"Uses more energy per square foot than {pct:.0f}% of Boston offices."
    comp["grade"], comp["grade_label"], comp["verdict"] = letter, label, verdict
    placeholder = any("PLACEHOLDER" in str(s).upper()
                      for s in list(cbecs.get("source", [])) + list(targets.get("source", [])))
    return {"comp": comp, "upgrades": upgrades, "date": date.today().isoformat(),
            "tool": config.PRIMARY_SIM_TOOL, "placeholder_benchmarks": placeholder}


def _n(v, d=1, suffix=""):
    return "n/a" if v is None else f"{v:,.{d}f}{suffix}"


def _signed(v):
    """+70% = uses 70% more energy than the reference."""
    return "n/a" if v is None else f"{v:+.0f}%"


def _benchmark_rows(c):
    """(label, value, note) rows used by both formats."""
    return [
        ("This building", _n(c["site_eui"]), "BERDO"),
        ("Boston office median", _n(c["boston_median_eui"]), f"BERDO; building is at the {analysis.ordinal(c['percentile_all_offices'])} percentile"),
        ("Similar-size Boston offices (median)", _n(c["size_peer_median_eui"]), f"BERDO; {c['size_peer_count']} peers, {analysis.ordinal(c['percentile_size_peers'])} percentile"),
        ("CBECS national benchmark", _n(c["cbecs_benchmark_eui"]), f"CBECS group: {c['cbecs_benchmark_group']}; {_signed(c['pct_vs_cbecs'])} vs. benchmark"),
        ("ENERGY STAR median target", _n(c["target_median_eui"]), "Target Finder"),
        ("ENERGY STAR score 75 target", _n(c["target_75_eui"]), f"Target Finder; {_signed(c['pct_vs_target_75'])} vs. target"),
        ("Simulation model baseline", _n(c.get("model_baseline_eui")), f"{config.PRIMARY_SIM_TOOL} representative model"),
    ]


def to_markdown(data):
    c = data["comp"]
    lines = [
        f"# Building Energy Summary: {c['building_name']}",
        "",
        f"*Generated {data['date']} by the Boston Office Building Performance Dashboard*",
        "",
        "## At a glance",
        f"**Grade {c['grade']} ({c['grade_label']}).** {c['verdict']}",
        "",
        "## Building",
        f"- **ID:** {c['building_id']}",
        f"- **Address:** {c['address'] or 'n/a'}",
        f"- **Year built:** {c['year_built'] or 'n/a'}",
        f"- **Gross floor area:** {_n(c['gross_floor_area_sf'], 0)} sf",
        f"- **Site EUI:** {_n(c['site_eui'])} kBtu/sf/yr",
        f"- **GHG emissions:** {_n(c['ghg_emissions_mtco2e'])} metric tons CO2e",
        "",
        "## Performance vs. benchmarks (site EUI, kBtu/sf/yr)",
        "",
        "| Comparison | Site EUI | Notes |",
        "|---|---:|---|",
    ]
    lines += [f"| {a} | {b} | {n} |" for a, b, n in _benchmark_rows(c)]
    if data["placeholder_benchmarks"]:
        lines += ["", "> Note: CBECS and/or Target Finder values are still PLACEHOLDERS."]
    lines += [
        "",
        f"## Top 3 recommended upgrades ({data['tool']} simulation results)",
        "",
        "| # | Scenario | Category | Simulated savings | Estimated EUI if applied |",
        "|---|---|---|---:|---:|",
    ]
    for i, u in enumerate(data["upgrades"], 1):
        lines.append(f"| {i} | {u['scenario_id']}: {u['description']} | {u['category']} | "
                     f"{u['percent_savings']:.1f}% | {u['estimated_eui']:.1f} |")
    lines += ["", f"*{CAVEAT}*", ""]
    return "\n".join(lines)


def _latin1(text):
    """The built-in PDF fonts only support basic Latin characters."""
    return str(text).encode("latin-1", "replace").decode("latin-1")


def to_pdf(data):
    """Return the report as PDF bytes (for the download button)."""
    c = data["comp"]
    pdf = FPDF(format="Letter")
    pdf.set_margins(18, 16, 18)
    pdf.add_page()
    width = pdf.w - pdf.l_margin - pdf.r_margin

    def heading(text, size=13):
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", size)
        pdf.cell(width, 8, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    def body(text, size=10, style=""):
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(width, 5, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    def table(header, rows, col_widths):
        pdf.set_font("Helvetica", "B", 9)
        for h, w in zip(header, col_widths):
            pdf.cell(w, 6, _latin1(h), border="B")
        pdf.ln()
        pdf.set_font("Helvetica", "", 9)
        for row in rows:
            for val, w in zip(row, col_widths):
                text = _latin1(val)
                while text and pdf.get_string_width(text) > w - 2:  # trim text that won't fit
                    text = text[:-1]
                pdf.cell(w, 6, text)
            pdf.ln()

    heading(f"Building Energy Summary: {c['building_name']}", 16)
    body(f"Generated {data['date']} by the Boston Office Building Performance Dashboard", 9, "I")

    heading("At a glance")
    body(f"Grade {c['grade']} ({c['grade_label']}). {c['verdict']}", 11, "B")

    heading("Building")
    body(f"ID: {c['building_id']}    Address: {c['address'] or 'n/a'}\n"
         f"Year built: {c['year_built'] or 'n/a'}    Gross floor area: {_n(c['gross_floor_area_sf'], 0)} sf\n"
         f"Site EUI: {_n(c['site_eui'])} kBtu/sf/yr    GHG: {_n(c['ghg_emissions_mtco2e'])} metric tons CO2e")

    heading("Performance vs. benchmarks (site EUI, kBtu/sf/yr)")
    table(["Comparison", "Site EUI", "Notes"], _benchmark_rows(c), [64, 18, width - 82])
    if data["placeholder_benchmarks"]:
        pdf.ln(1)
        body("Note: CBECS and/or Target Finder values are still PLACEHOLDERS.", 9, "I")

    heading(f"Top 3 recommended upgrades ({data['tool']} simulation results)")
    rows = [(str(i), f"{u['scenario_id']}: {u['description']}", u["category"],
             f"{u['percent_savings']:.1f}%", f"{u['estimated_eui']:.1f}")
            for i, u in enumerate(data["upgrades"], 1)]
    table(["#", "Scenario", "Category", "Savings", "Est. EUI"], rows, [8, width - 74, 26, 20, 20])

    pdf.ln(4)
    body(CAVEAT, 8, "I")
    return bytes(pdf.output())
