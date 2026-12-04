"""
Home page - a friendly, website-style starting point.

Hero banner, four headline numbers, a live 3D preview of the simulation model,
and colorful shortcuts to the most common tasks.
"""
import streamlit as st

import config
from src import analysis, building_model
from src.data_loader import load_model_data
from src.theme import AQUA, BLUE, ORANGE, VIOLET, feature_card, hero, section, stat_cards
from src.ui import CATEGORY_EXPLAINED, load_data_or_stop, sample_data_note

berdo, report, cbecs, targets, sims = load_data_or_stop()
inputs, _, _ = load_model_data()
stats = analysis.summary_stats(berdo)
best = analysis.top_upgrades(sims, n=1)
grades = berdo["site_eui"].map(lambda v: analysis.grade(analysis.percentile_rank(v, berdo["site_eui"]))[0])

hero("How energy-efficient are Boston's office buildings?",
     f"Real energy data for <b>{stats['office_count']} Boston offices</b>, turned into simple grades, clear "
     "pictures and a 3D model you can upgrade, so anyone can see where energy is wasted and how to save it.",
     kicker=f"Boston BERDO data · {config.BERDO_DATA_YEAR}")

cards = [
    {"icon": "🏢", "label": "Office buildings analysed", "value": f"{stats['office_count']}",
     "sub": "real Boston offices", "color": BLUE},
    {"icon": "⚡", "label": "A typical office uses", "value": f"{stats['median_site_eui']:.0f} kBtu/sf",
     "sub": "energy per sq ft per year", "color": AQUA},
    {"icon": "📐", "label": "Floor space covered", "value": f"{berdo['gross_floor_area'].sum() / 1e6:,.0f}M sq ft",
     "sub": f"≈ {berdo['gross_floor_area'].sum() / 57_600:,.0f} football fields", "color": VIOLET},
]
if not best.empty:
    top = best.iloc[0]
    icon, name, _ = CATEGORY_EXPLAINED.get(top["upgrade_category"], ("⚡", top["upgrade_category"], ""))
    cards.append({"icon": icon, "label": "Biggest single saving", "value": f"−{top['percent_savings_vs_baseline']:.0f}%",
                  "sub": top["upgrade_description"].split("(")[0], "color": ORANGE})
stat_cards(cards)

# --- What would you like to do? ------------------------------------------------------
section("What would you like to do?", kicker="Start here", color=BLUE)
shortcuts = [
    ("🔍", "Check a building", "Pick any Boston office and get a grade from A to E.", BLUE, "views/check_building.py"),
    ("🧊", "Upgrade the model in 3D", "Add insulation, heat pumps, LEDs… and watch the building change.", AQUA,
     "views/upgrade_model.py"),
    ("💡", "Find ways to save", "Which upgrades save the most energy, ranked.", ORANGE, "views/save_energy.py"),
    ("💬", "Ask a question", "Ask in plain English; answers come from this data only.", VIOLET, "views/ask_ai.py"),
]
cols = st.columns(4)
for col, (icon, title, text, color, page) in zip(cols, shortcuts):
    with col:
        feature_card(icon, title, text, color)
        st.page_link(page, label=f"Open: {title} →")

# --- 3D preview + grade mix ---------------------------------------------------------------------
left, right = st.columns([1.5, 1], gap="large")
with left:
    section("Meet the model building", "The office modelled in DesignBuilder. Drag to turn it.",
            kicker="3D model", color=AQUA)
    fig, _ = building_model.build_figure(inputs, {}, "normal", show_labels=False, height=380)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
    st.page_link("views/upgrade_model.py", label="Try upgrades on this model →", icon=":material/view_in_ar:")
with right:
    section("How Boston's offices score", "Every office gets a grade from its energy use per sq ft.",
            kicker="Grades", color=ORANGE)
    import plotly.graph_objects as go
    from src.ui import GRADE_COLORS
    counts = grades.value_counts().reindex([b[1] for b in config.GRADE_BANDS]).fillna(0)
    names = {b[1]: b[2] for b in config.GRADE_BANDS}
    bar = go.Figure(go.Bar(x=counts.index, y=counts.values, text=[f"{int(v)}" for v in counts.values],
                           textposition="outside", marker=dict(color=[GRADE_COLORS[g] for g in counts.index],
                                                               cornerradius=6),
                           customdata=[names[g] for g in counts.index],
                           hovertemplate="Grade %{x} (%{customdata}): %{y} offices<extra></extra>"))
    bar.update_layout(height=330, margin=dict(l=10, r=10, t=20, b=10), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", yaxis=dict(visible=False, range=[0, counts.max() * 1.25]),
                      xaxis=dict(tickfont=dict(size=16)), bargap=0.35)
    st.plotly_chart(bar, width="stretch")
    st.caption("A = Excellent · B = Good · C = Average · D = Below average · E = Poor. "
               "Grades are relative: each band holds about a fifth of Boston's offices.")

st.divider()
sample_data_note()
st.caption("New to the terms? Open **“What do these words mean?”** in the sidebar (☰ top-left).")
