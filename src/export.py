"""
export.py - tidy tables for Power BI, Excel, or Tableau.

build_tables() returns clean, analysis-ready tables (one row per thing, plain
column names, grades and percentiles already calculated). to_zip() packs them
as CSV files into one zip for a single download.

In Power BI Desktop: Get Data > Text/CSV > pick each file. The tables can be
related on scenario_id (simulation tables) - the offices table stands alone.
"""
import io
import zipfile

import pandas as pd

from src import analysis, quick_calc


def build_tables(berdo, cbecs, targets, sims, inputs, end_uses, params):
    # Offices: add percentile and grade so Power BI users don't have to recompute them
    offices = berdo.copy()
    offices["percentile_vs_boston_offices"] = offices["site_eui"].map(
        lambda v: analysis.percentile_rank(v, berdo["site_eui"]))
    grades = offices["percentile_vs_boston_offices"].map(analysis.grade)
    offices["grade"] = grades.map(lambda g: g[0])
    offices["grade_label"] = grades.map(lambda g: g[1])
    offices = offices.rename(columns={
        "building_id": "berdo_id", "site_eui": "site_eui_kbtu_per_sf", "gross_floor_area": "gross_floor_area_sf",
        "ghg_emissions": "ghg_metric_tons_co2e", "total_energy_kbtu": "total_site_energy_kbtu"})

    tables = {
        "boston_offices.csv": offices,
        "simulation_results.csv": sims.drop(columns="is_baseline"),
        "cbecs_benchmarks.csv": cbecs,
        "energy_star_targets.csv": targets,
    }
    if not inputs.empty:
        tables["model_inputs.csv"] = inputs
    if not end_uses.empty:
        tables["simulation_end_uses.csv"] = end_uses
    qc = quick_calc.calculate_all(params, inputs, analysis.baseline_row(sims))
    if not qc.empty:
        tables["quick_hand_calcs.csv"] = qc
    return tables


def to_zip(tables):
    """All tables as CSV files inside one zip (bytes, for st.download_button)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df in tables.items():
            z.writestr(name, df.to_csv(index=False))
    return buffer.getvalue()
