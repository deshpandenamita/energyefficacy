"""
Boston at a glance - the big picture, with each chart answering one plain question
and a one-sentence takeaway calculated from the data.

  1. How much energy do Boston offices use?  (histogram with simple reference lines)
  2. Are older buildings less efficient?     (median energy use by construction era)
  3. Do bigger buildings use more per sq ft? (median energy use by size group)
"""
import pandas as pd
import plotly.express as px
import streamlit as st

import config
from src import analysis
from src.theme import AQUA, BLUE, ORANGE, VIOLET, hero, stat_cards
from src.ui import COLOR_PRIMARY, add_reference_lines, load_data_or_stop, sample_data_note

berdo, report, cbecs, targets, sims = load_data_or_stop()
stats = analysis.summary_stats(berdo)

hero("Boston at a glance",
     f"All <b>{stats['office_count']} office buildings</b> that reported their energy use to the City of Boston: "
     "how much they use, where they are, and whether age or size makes a difference.",
     kicker="The big picture")
stat_cards([
    {"icon": "⚡", "label": "Typical office", "value": f"{stats['median_site_eui']:.0f} kBtu/sf",
     "sub": "median energy use per sq ft per year", "color": BLUE},
    {"icon": "↔️", "label": "Most offices are between", "value": f"{stats['p25_site_eui']:.0f} – {stats['p75_site_eui']:.0f}",
     "sub": "the middle half of all offices", "color": AQUA},
    {"icon": "📐", "label": "Total floor space", "value": f"{berdo['gross_floor_area'].sum() / 1e6:,.0f}M sq ft",
     "sub": f"in {stats['office_count']} buildings", "color": VIOLET},
    {"icon": "🌍", "label": "Yearly emissions", "value": f"{berdo['ghg_emissions'].sum() / 1000:,.0f}k t CO₂",
     "sub": f"≈ {berdo['ghg_emissions'].sum() / config.TONS_CO2_PER_CAR_YEAR / 1000:,.0f}k cars",
     "color": ORANGE} if "ghg_emissions" in berdo else None,
])

# --- 1. Distribution ------------------------------------------------------------
st.subheader("How much energy do Boston offices use?")
t75 = analysis.get_target(targets, "score_75")
cbecs_all = analysis.overall_cbecs(cbecs)
fig = px.histogram(berdo, x="site_eui", nbins=30, color_discrete_sequence=[COLOR_PRIMARY],
                   labels={"site_eui": "Energy use per square foot (kBtu/sf per year), lower is better"})
fig.update_traces(marker_line_width=1, marker_line_color="white",
                  hovertemplate="%{x} kBtu/sf: %{y} buildings<extra></extra>")
fig.update_layout(yaxis_title="Number of buildings", bargap=0.02, height=380)
add_reference_lines(fig, [("Typical US office", cbecs_all["median_site_eui"] if cbecs_all else None),
                          ("ENERGY STAR target", t75["site_eui"] if t75 else None)], "v")
st.plotly_chart(fig, width="stretch")
share_meeting = (berdo["site_eui"] <= t75["site_eui"]).mean() * 100 if t75 else None
if share_meeting is not None:
    st.info(f"**Takeaway:** {share_meeting:.0f}% of Boston offices already meet the ENERGY STAR target. "
            "The long tail to the right is where the biggest savings are.")

# --- Neighborhoods (treemap) -------------------------------------------------------------
if "zip_code" in berdo.columns:
    st.subheader("Where are the offices, and which areas use the most?")
    hoods = berdo.assign(neighborhood=berdo["zip_code"].map(analysis.neighborhood))
    by_hood = hoods.groupby("neighborhood").agg(floor_area=("gross_floor_area", "sum"),
                                                median_eui=("site_eui", "median"),
                                                buildings=("building_id", "count")).reset_index()
    tree = px.treemap(by_hood, path=[px.Constant("Boston"), "neighborhood"], values="floor_area",
                      color="median_eui", color_continuous_scale=["#f3ede1", "#a9bbd9", "#3f6aa8", "#1f3a68"],
                      custom_data=["buildings", "median_eui"])
    tree.update_traces(
        texttemplate="<b>%{label}</b><br>%{customdata[0]} offices · %{customdata[1]:.0f} kBtu/sf",
        hovertemplate="<b>%{label}</b><br>%{customdata[0]} offices<br>Floor space: %{value:,.0f} sq ft"
                      "<br>Typical energy use: %{customdata[1]:.0f} kBtu/sf<extra></extra>",
        marker=dict(cornerradius=6, line=dict(color="white", width=2)), root_color="#f3ede1")
    tree.update_layout(height=430, margin=dict(l=0, r=0, t=10, b=0),
                       coloraxis_colorbar=dict(title="Typical<br>kBtu/sf", thickness=12))
    st.plotly_chart(tree, width="stretch")
    big = by_hood.sort_values("floor_area", ascending=False).iloc[0]
    hungry = by_hood[by_hood["buildings"] >= 5].sort_values("median_eui", ascending=False)
    msg = (f"**Takeaway:** box size = office floor space, color = typical energy use (darker = more). "
           f"**{big['neighborhood']}** has the most office space ({big['floor_area'] / 1e6:,.0f}M sq ft).")
    if not hungry.empty:
        msg += (f" Among areas with at least 5 offices, **{hungry.iloc[0]['neighborhood']}** uses the most per sq ft "
                f"({hungry.iloc[0]['median_eui']:.0f}).")
    st.info(msg)

left, right = st.columns(2, gap="large")

# --- 2. Age -------------------------------------------------------------------------
with left:
    st.subheader("Are older buildings less efficient?")
    eras = pd.cut(berdo["year_built"], bins=[0, 1919, 1949, 1979, 1999, 2100],
                  labels=["Before 1920", "1920–1949", "1950–1979", "1980–1999", "2000 or later"])
    by_era = berdo.groupby(eras, observed=True)["site_eui"].agg(["median", "count"]).reset_index()
    fig2 = px.bar(by_era, x="year_built", y="median", text=by_era["median"].round(0),
                  color_discrete_sequence=[COLOR_PRIMARY],
                  labels={"year_built": "Built", "median": "Typical energy use (kBtu/sf)"},
                  hover_data={"count": True})
    fig2.update_traces(textposition="outside", marker_line_width=1, marker_line_color="white")
    fig2.update_layout(height=340, margin=dict(t=20))
    st.plotly_chart(fig2, width="stretch")
    lo, hi = by_era.loc[by_era["median"].idxmin()], by_era.loc[by_era["median"].idxmax()]
    st.info(f"**Takeaway:** buildings from **{hi['year_built']}** use the most energy per sq ft "
            f"({hi['median']:.0f}); **{lo['year_built']}** use the least ({lo['median']:.0f}). "
            "Age matters, but how a building is run and upgraded matters too.")

# --- 3. Size -------------------------------------------------------------------------
with right:
    st.subheader("Do bigger buildings use more per sq ft?")
    sizes = pd.cut(berdo["gross_floor_area"], bins=[0, 50_000, 100_000, 250_000, 500_000, 1e9],
                   labels=["Under 50k", "50k–100k", "100k–250k", "250k–500k", "Over 500k"])
    by_size = berdo.groupby(sizes, observed=True)["site_eui"].agg(["median", "count"]).reset_index()
    fig3 = px.bar(by_size, x="gross_floor_area", y="median", text=by_size["median"].round(0),
                  color_discrete_sequence=[COLOR_PRIMARY],
                  labels={"gross_floor_area": "Floor area (sq ft)", "median": "Typical energy use (kBtu/sf)"},
                  hover_data={"count": True})
    fig3.update_traces(textposition="outside", marker_line_width=1, marker_line_color="white")
    fig3.update_layout(height=340, margin=dict(t=20))
    st.plotly_chart(fig3, width="stretch")
    lo, hi = by_size.loc[by_size["median"].idxmin()], by_size.loc[by_size["median"].idxmax()]
    st.info(f"**Takeaway:** the **{hi['gross_floor_area']} sq ft** group uses the most energy per sq ft "
            f"({hi['median']:.0f}); the **{lo['gross_floor_area']} sq ft** group uses the least ({lo['median']:.0f}).")

st.caption(f"Bars show the median (typical) building in each group; hover to see how many buildings. "
           f"{int(berdo['year_built'].isna().sum())} buildings with unknown age are left out of the age chart.")
sample_data_note()
