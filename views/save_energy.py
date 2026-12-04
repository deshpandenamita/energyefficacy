"""
Ways to save energy - upgrade results in plain language.

Shows the simulation results (from the main tool, DesignBuilder) as one simple
ranked chart with everyday names, plus a card per upgrade type explaining what
it is. Tool comparisons and hand calculations live on the expert page
"Simulation details".
"""
import plotly.express as px
import streamlit as st

import config
from src import analysis
from src.ui import CATEGORY_EXPLAINED, COLOR_PRIMARY, load_data_or_stop, sample_data_note

berdo, report, cbecs, targets, sims = load_data_or_stop()

from src.theme import hero  # noqa: E402

hero("Ways to save energy", "We tested different upgrades on a detailed <b>computer model of a typical Boston "
     "office</b> (an energy simulation). Here is how much energy each one would save.",
     kicker="Upgrades, ranked", art=None)
st.page_link("views/upgrade_model.py", label="See these upgrades on the 3D model and combine them →",
             icon=":material/view_in_ar:")

upgrades = sims[(sims["tool"] == config.PRIMARY_SIM_TOOL) & ~sims["is_baseline"]].copy()
upgrades["type"] = upgrades["upgrade_category"].map(
    lambda cat: " ".join(CATEGORY_EXPLAINED.get(cat, ("⚡", cat, ""))[:2]))

# --- Filter by type (simple clickable chips) -----------------------------------------
types = sorted(upgrades["type"].unique())
chosen = st.pills("Show upgrade types", types, selection_mode="multi", default=types)
view = upgrades[upgrades["type"].isin(chosen or types)].sort_values("percent_savings_vs_baseline")

# --- One simple ranked chart ----------------------------------------------------------
fig = px.bar(view, x="percent_savings_vs_baseline", y="upgrade_description", orientation="h",
             text=view["percent_savings_vs_baseline"].map(lambda v: f"{v:.0f}% less energy"),
             color_discrete_sequence=[COLOR_PRIMARY], hover_data={"type": True},
             labels={"percent_savings_vs_baseline": "Energy saved (%)", "upgrade_description": "",
                     "type": "Type"})
fig.update_traces(textposition="outside", marker_line_width=1, marker_line_color="white", cliponaxis=False)
fig.update_layout(height=max(260, 46 * len(view)), margin=dict(t=10, r=120),
                  xaxis=dict(range=[0, view["percent_savings_vs_baseline"].max() * 1.25]))
st.plotly_chart(fig, width="stretch")

if not view.empty:
    best = view.iloc[-1]
    st.success(f"**Biggest saver:** {best['upgrade_description']}, about "
               f"**{best['percent_savings_vs_baseline']:.0f}%** less energy for the whole building.")

# --- What each type of upgrade means ----------------------------------------------------
st.subheader("What do these upgrades mean?")
cats = [c for c in CATEGORY_EXPLAINED if c in set(view["upgrade_category"])]
cols = st.columns(3)
for i, cat in enumerate(cats):
    icon, name, why = CATEGORY_EXPLAINED[cat]
    best_in_cat = view[view["upgrade_category"] == cat].iloc[-1]
    with cols[i % 3].container(border=True, height="stretch"):
        st.markdown(f"#### {icon} {name}")
        st.write(why)
        st.caption(f"Best option: {best_in_cat['upgrade_description']} "
                   f"({best_in_cat['percent_savings_vs_baseline']:.0f}%)")

st.info("**Good to know:** savings don't simply add up. Doing two upgrades usually saves a bit "
        "less than the two numbers combined, because they affect the same energy. Results are for one "
        "typical model building, so a real building will differ.")
sample_data_note()
st.page_link("views/simulation_details.py", label="For experts: DesignBuilder results, hand-calc checks and model inputs →",
             icon=":material/science:")
