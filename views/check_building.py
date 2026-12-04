"""
Check a building - the main page for non-experts.

Pick a building and get, from top to bottom:
  1. a letter grade (A-E) with one plain sentence,
  2. a strip showing where it sits among all Boston offices,
  3. simple comparisons (typical Boston office, typical US office, ENERGY STAR target),
  4. key facts in everyday terms (size, age, emissions as "cars on the road"),
  5. what the top upgrades could do for it, including the grade it could reach.
Technical numbers are tucked into an expandable section at the bottom.
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from src import analysis
from src.data_loader import load_model_data
from src.ui import (CATEGORY_EXPLAINED, COLOR_PRIMARY, COLOR_REF, COLOR_SECONDARY, FUEL_COLORS,
                    building_picker, grade_card, load_data_or_stop, rank_strip, sample_data_note)

berdo, report, cbecs, targets, sims = load_data_or_stop()

from src.theme import hero  # noqa: E402

hero("Check a building", "Pick any Boston office (type an address to search) and get a simple grade from "
     "<b>A (excellent)</b> to <b>E (poor)</b>, with plain-English comparisons.", kicker="Real Boston offices", art=None)
building = building_picker(berdo, key="check")
c = analysis.building_comparison(building, berdo, cbecs, targets)
pct = c["percentile_all_offices"]
letter, label = analysis.grade(pct)

# --- 1. The verdict ---------------------------------------------------------------
better_than = 100 - pct  # % of offices that use MORE energy than this one
if better_than >= 50:
    headline = f"Uses less energy than {better_than:.0f}% of Boston offices"
else:
    headline = f"Uses more energy than {pct:.0f}% of Boston offices"
median = c["boston_median_eui"]
diff = (c["site_eui"] / median - 1) * 100
detail = (f"It uses {c['site_eui']:.0f} kBtu per square foot per year, "
          f"{abs(diff):.0f}% {'more' if diff > 0 else 'less'} than a typical Boston office ({median:.0f}).")
grade_card(letter, label, headline, detail)

# --- 2. Where it stands -----------------------------------------------------------
st.markdown("##### Where it stands among all Boston offices")
st.plotly_chart(rank_strip(berdo, c["site_eui"], extra_markers=[("Typical Boston office", median)]),
                width="stretch")

# --- 3. Simple comparisons ----------------------------------------------------------
st.markdown("##### How it compares")


def compare_line(name, ref, explanation):
    """One row: comparison name, plain verdict, and a short explanation."""
    if ref is None:
        return
    d = (c["site_eui"] / ref - 1) * 100
    if abs(d) < 5:
        verdict = "≈ about the same"
    elif d < 0:
        verdict = f"✅ {abs(d):.0f}% better"
    else:
        verdict = f"⚠️ {d:.0f}% worse"
    col1, col2, col3 = st.columns([2, 1.2, 3])
    col1.markdown(f"**{name}**  \n{ref:.0f} kBtu/sf")
    col2.markdown(f"**{verdict}**")
    col3.caption(explanation)


with st.container(border=True):
    compare_line("Typical Boston office", median, "The middle of all Boston offices in this data.")
    compare_line("Typical office of similar size", c["size_peer_median_eui"],
                 f"{c['size_peer_count']} Boston offices between half and twice this building's size.")
    compare_line("Typical US office", c["cbecs_benchmark_eui"],
                 f"National average for offices of similar age and size ({c['cbecs_benchmark_group']}).")
    compare_line("ENERGY STAR target", c["target_75_eui"],
                 "The level a building needs for a top ENERGY STAR rating (score 75).")

# --- 4. Key facts in everyday terms -------------------------------------------------
st.markdown("##### Key facts")
f1, f2, f3, f4 = st.columns(4)
f1.metric("Size", f"{c['gross_floor_area_sf']:,} sq ft", border=True,
          help=f"About {c['gross_floor_area_sf'] / 57600:.0f} American football fields of floor space.")
f2.metric("Built in", c["year_built"] or "unknown", border=True,
          help="From the City of Boston property records.")
ess = building.get("energy_star_score")
f3.metric("ENERGY STAR score", "not reported" if pd.isna(ess) else f"{int(ess)} / 100", border=True,
          help="Reported by the owner. 50 = national median, 75+ = top performer.")
if c["ghg_emissions_mtco2e"]:
    cars = c["ghg_emissions_mtco2e"] / config.TONS_CO2_PER_CAR_YEAR
    f4.metric("Climate impact per year", f"≈ {cars:,.0f} cars", border=True,
              help=f"{c['ghg_emissions_mtco2e']:,.0f} metric tons CO2e, the same as about {cars:,.0f} "
                   f"cars driven for a year ({config.TONS_CO2_PER_CAR_YEAR} t per car, US EPA).")

# --- 5. What upgrades could do -------------------------------------------------------
st.markdown("##### What could make it better?")
st.write("Estimated effect of the three most effective upgrades from our energy simulations:")
cols = st.columns(3)
for col, (_, u) in zip(cols, analysis.top_upgrades(sims, n=3).iterrows()):
    new_eui = c["site_eui"] * (1 - u["percent_savings_vs_baseline"] / 100)
    new_letter, new_label = analysis.grade(analysis.percentile_rank(new_eui, berdo["site_eui"]))
    icon, name, why = CATEGORY_EXPLAINED.get(u["upgrade_category"], ("⚡", u["upgrade_category"], ""))
    with col.container(border=True, height="stretch"):
        st.markdown(f"#### {icon} {name}")
        st.write(u["upgrade_description"])
        st.markdown(f"**About {u['percent_savings_vs_baseline']:.0f}% less energy**")
        if new_letter != letter:
            st.markdown(f"Grade could go from **{letter}** → **{new_letter}** ({new_label})")
        else:
            st.markdown(f"Grade stays **{letter}**, but energy use still drops")
        st.caption(why)
st.caption("These are rough estimates: savings were simulated on one typical office model and simply "
           "scaled to this building. A real energy audit would give building-specific numbers.")
sample_data_note()

# --- Technical details (for experts) --------------------------------------------------
with st.expander("Technical details"):
    st.write(f"BERDO ID {c['building_id']} · Address: {c['address'] or 'n/a'} · "
             f"Year built source: {building.get('year_built_source', 'BERDO')}")
    t1, t2, t3 = st.columns(3)
    t1.metric("Site EUI (kBtu/sf/yr)", c["site_eui"])
    t2.metric("Percentile, all offices", analysis.ordinal(pct),
              help="Percent of offices with a LOWER EUI.")
    t3.metric("Percentile, similar size", analysis.ordinal(c["percentile_size_peers"]))

    bars = [("This building", c["site_eui"], COLOR_SECONDARY),
            ("Boston median", median, COLOR_PRIMARY),
            ("Similar-size median", c["size_peer_median_eui"], COLOR_PRIMARY),
            (f"CBECS ({c['cbecs_benchmark_group']})", c["cbecs_benchmark_eui"], COLOR_REF),
            ("ENERGY STAR median", c["target_median_eui"], COLOR_REF),
            ("ENERGY STAR 75", c["target_75_eui"], COLOR_REF)]
    bars = [b for b in bars if b[1] is not None]
    fig = go.Figure(go.Bar(x=[b[1] for b in bars], y=[b[0] for b in bars], orientation="h",
                           marker_color=[b[2] for b in bars], text=[f"{b[1]:.1f}" for b in bars],
                           textposition="outside"))
    fig.update_layout(xaxis_title="Site EUI (kBtu/sf/yr)", yaxis=dict(autorange="reversed"),
                      height=300, margin=dict(t=10, r=40))
    st.plotly_chart(fig, width="stretch")

    st.markdown("**This building vs. the simulation model (energy by fuel)**")
    inputs, _, _ = load_model_data()
    rows = analysis.fuel_breakdown_per_sf(building, sims, inputs)
    fig2 = go.Figure()
    for fuel, color in FUEL_COLORS.items():
        fig2.add_trace(go.Bar(name=fuel, y=[r["source"] for r in rows], x=[r[fuel] for r in rows],
                              orientation="h", marker=dict(color=color, line=dict(width=1, color="white"))))
    fig2.update_layout(barmode="stack", xaxis_title="kBtu/sf/yr", yaxis=dict(autorange="reversed"),
                       height=240, margin=dict(t=30), legend=dict(orientation="h", y=1.2, x=0))
    st.plotly_chart(fig2, width="stretch")
    if rows[0]["Other (district/oil)"] > 0.2 * c["site_eui"]:
        st.warning("This building gets much of its energy from district steam/chilled water or oil. "
                   "The model uses only electricity and gas, so heating upgrades may not transfer directly.")
