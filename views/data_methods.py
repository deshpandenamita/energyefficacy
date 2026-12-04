"""
Data & methods (for experts) - where the data comes from and how it was cleaned.
Useful for the methods section of the course report. Also offers all cleaned
tables as one download for Power BI / Excel / Tableau.
"""
import streamlit as st

import config
from src import ai_assistant, export
from src.data_loader import load_model_data
from src.ui import has_sample_values, load_data_or_stop

berdo, report, cbecs, targets, sims = load_data_or_stop()
inputs, end_uses, params = load_model_data()

from src.theme import hero  # noqa: E402

hero("Data & methods", "Where every number comes from, how the Boston data was cleaned, and a one-click "
     "download of all tables for Power BI or Excel.", kicker="For experts", art=None)

# --- Sources ---------------------------------------------------------------------
st.subheader("Where the data comes from")
st.markdown(f"""
| Data | Source | Status |
|---|---|---|
| Boston office buildings | City of Boston BERDO disclosure, data.boston.gov, {config.BERDO_DATA_YEAR} | ✅ Real |
| Year built | City of Boston Property Assessment (`YR_BUILT`), matched by tax parcel ID | ✅ Real |
| National office benchmarks | EIA CBECS | {'⏳ Placeholder' if any('PLACEHOLDER' in str(s).upper() for s in cbecs['source']) else '✅ Real'} |
| ENERGY STAR targets | ENERGY STAR Target Finder | {'⏳ Placeholder' if any('PLACEHOLDER' in str(s).upper() for s in targets['source']) else '✅ Real'} |
| Upgrade savings | DesignBuilder (EnergyPlus) simulations of one office building | {'⏳ Sample' if has_sample_values() else '✅ Real'} |
""")
if not ai_assistant.get_api_key():
    st.info(f"AI assistant: no API key found. Set `{config.PERPLEXITY_API_KEY_ENV}` to enable it (see README).")

# --- Cleaning ------------------------------------------------------------------------
st.subheader("How the BERDO data was cleaned")
c1, c2, c3 = st.columns(3)
c1.metric("Rows in the BERDO file", f"{report['rows_in_file']:,}", border=True)
c2.metric("Offices kept", f"{report['rows_kept']:,}", border=True)
c3.metric("Rows removed", f"{report['rows_removed']:,}", border=True,
          help="Most are not offices (housing, labs, schools…); the rest have missing or implausible values.")
st.dataframe(report["steps"], hide_index=True, width="stretch")
for note in report.get("notes", []):
    st.info(note)
if report["missing_year_built"]:
    st.caption(f"{report['missing_year_built']} kept offices have no year built; they are kept but left out of age charts.")
st.caption(f"Limits (in config.py): site EUI between {config.MIN_SITE_EUI} and {config.MAX_SITE_EUI} kBtu/sf, "
           f"floor area at least {config.MIN_GROSS_FLOOR_AREA:,} sf, medical offices "
           f"{'included' if config.INCLUDE_MEDICAL_OFFICE else 'excluded'}.")

with st.expander("Column mapping (which column in the BERDO file became which standard column)"):
    st.table({"Standard name": list(report["column_mapping"].keys()),
              "Column in berdo.csv": list(report["column_mapping"].values())})

with st.expander("How the A–E grade works"):
    st.write("A building's grade comes from its percentile among Boston offices: the share of offices that "
             "use less energy per square foot.")
    st.table({"Grade": [b[1] for b in config.GRADE_BANDS], "Label": [b[2] for b in config.GRADE_BANDS],
              "Percentile up to": [b[0] for b in config.GRADE_BANDS]})

# --- Export for Power BI / Excel ------------------------------------------------------
st.subheader("Use this data in Power BI or Excel")
st.write("Download every cleaned table (offices with grades and percentiles already calculated, simulation "
         "results, benchmarks, model inputs, end uses, and hand calculations) as CSV files in one zip. In Power BI "
         "Desktop: **Get Data → Text/CSV**, then pick each file.")
tables = export.build_tables(berdo, cbecs, targets, sims, inputs, end_uses, params)
st.download_button("⬇️ Download all tables (zip of CSV files)", export.to_zip(tables),
                   file_name="boston_office_energy_tables.zip", mime="application/zip", type="primary")
st.caption("Files: " + ", ".join(tables.keys()))
