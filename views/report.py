"""
Get a report - a one-page summary for one building, downloadable as PDF or Markdown.

Contents: a plain-language verdict with the A-E grade, building facts,
performance vs. benchmarks, and the top 3 upgrades from the simulations.
"""
import streamlit as st

from src import report
from src.ui import building_picker, load_data_or_stop

berdo, cleaning, cbecs, targets, sims = load_data_or_stop()

from src.theme import hero  # noqa: E402

hero("Get a report", "A one-page summary of any building that you can download, print, or share.",
     kicker="PDF & Markdown", art=None)
building = building_picker(berdo, key="report")

data = report.build_report_data(building, berdo, cbecs, targets, sims)
markdown_text = report.to_markdown(data)
safe_id = str(data["comp"]["building_id"]).replace("/", "-")

d1, d2, _ = st.columns([1, 1, 3])
d1.download_button("⬇️ Download PDF", report.to_pdf(data), file_name=f"report_{safe_id}.pdf",
                   mime="application/pdf", type="primary")
d2.download_button("Download as text (Markdown)", markdown_text, file_name=f"report_{safe_id}.md",
                   mime="text/markdown")

st.markdown("##### Preview")
with st.container(border=True):
    st.markdown(markdown_text)
