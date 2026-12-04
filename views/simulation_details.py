"""
Simulation details (for experts) - everything about the DesignBuilder model, in three tabs:

  1. Savings: DesignBuilder | quick hand calc side by side, with the model inputs next to the chart
  2. One upgrade vs. baseline: energy, gas and end uses before and after a single upgrade
  3. Model inputs: the full input table of the model
"""
import pandas as pd
import plotly.express as px
import streamlit as st

import config
from src import analysis, quick_calc
from src.data_loader import load_model_data
from src.theme import CORAL, hero
from src.ui import COLOR_REF, TOOL_COLORS, load_data_or_stop, model_panel, sample_data_note

berdo, report, cbecs, targets, sims = load_data_or_stop()
inputs, end_uses, params = load_model_data()
base = analysis.baseline_row(sims)
qc = quick_calc.calculate_all(params, inputs, base)  # hand calcs for every upgrade

hero("Simulation details", "The engineering detail behind <b>Ways to save energy</b>: the DesignBuilder results, "
     "hand-calculation cross-checks and the model inputs. All results come from one office model.",
     kicker="For experts", art=None)
if base:
    st.caption(f"{config.PRIMARY_SIM_TOOL} baseline: {base['site_EUI']} kBtu/sf/yr · "
               f"{base['electricity_kWh']:,.0f} kWh · {base['gas_therms']:,.0f} therms")
sample_data_note()

tab_savings, tab_one, tab_inputs = st.tabs(
    ["Savings: DesignBuilder vs. hand calc", "One upgrade vs. baseline", "Model inputs"])

# ===========================================================================
# Tab 1 - savings, with hand calcs as a cross-check and model inputs next to the chart
# ===========================================================================
with tab_savings:
    upgrades = sims[~sims["is_baseline"]]
    categories = sorted(upgrades["upgrade_category"].unique())
    f1, f2 = st.columns([3, 1])
    chosen = f1.multiselect("Upgrade category", categories, default=categories)
    show_calc = f2.toggle("Show quick hand calc", value=not qc.empty, disabled=qc.empty)

    view = upgrades[upgrades["upgrade_category"].isin(chosen)]

    if view.empty:
        st.warning("No scenarios match the filters.")
    else:
        # One table for the chart: simulation rows + (optionally) hand-calc rows
        chart_df = view[["scenario_id", "upgrade_category", "upgrade_description", "tool",
                         "percent_savings_vs_baseline"]].copy()
        if show_calc and not qc.empty:
            calc_rows = qc.dropna(subset=["percent_savings"]).merge(
                view[["scenario_id", "upgrade_category", "upgrade_description"]],
                on="scenario_id").rename(columns={"percent_savings": "percent_savings_vs_baseline"})
            calc_rows["tool"] = "Quick calc"
            chart_df = pd.concat([chart_df, calc_rows[chart_df.columns]], ignore_index=True)
        order = view.sort_values("percent_savings_vs_baseline", ascending=False)["scenario_id"].tolist()

        left, right = st.columns([2, 1], gap="large")
        with left:
            st.subheader("Savings by scenario")
            fig = px.bar(chart_df, x="scenario_id", y="percent_savings_vs_baseline", color="tool",
                         barmode="group",  # side by side: DesignBuilder | Quick calc
                         category_orders={"scenario_id": order, "tool": ["DesignBuilder", "Quick calc"]},
                         color_discrete_map=TOOL_COLORS,
                         hover_data={"upgrade_description": True, "upgrade_category": True},
                         labels={"scenario_id": "Scenario", "tool": "", "upgrade_description": "Upgrade",
                                 "percent_savings_vs_baseline": "Site energy savings vs. baseline (%)",
                                 "upgrade_category": "Category"})
            fig.update_traces(marker_line_width=1, marker_line_color="white")
            fig.update_layout(legend=dict(orientation="h", y=1.1, x=0), margin=dict(t=40), height=460)
            st.plotly_chart(fig, width="stretch")
        with right:
            st.subheader("The model behind these results")
            model_panel(inputs, categories=["Model", "Geometry", "Envelope", "Internal loads", "HVAC"])

        if not qc.empty:
            st.subheader("DesignBuilder vs. quick hand calculation")
            st.write("Hand calculations use steady-state physics (degree-days, watts x hours). Big gaps usually "
                     "mean interactions the hand calc ignores, such as cooling savings, internal gains, or schedules.")
            table = (view.set_index("scenario_id")[["percent_savings_vs_baseline"]]
                     .rename(columns={"percent_savings_vs_baseline": "DesignBuilder (%)"})
                     .join(qc.set_index("scenario_id")[["percent_savings", "elec_kwh_saved", "gas_therms_saved"]],
                           how="left")
                     .rename(columns={"percent_savings": "Quick calc (%)", "elec_kwh_saved": "Calc kWh saved",
                                      "gas_therms_saved": "Calc therms saved"}))
            st.dataframe(table.reindex([s for s in order if s in table.index]), width="stretch")
            with st.expander("How each hand calculation was done"):
                for _, r in qc[qc["scenario_id"].isin(order)].iterrows():
                    st.markdown(f"**{r['scenario_id']}**: {r['method']}")

        with st.expander("All simulation results (table)"):
            st.dataframe(view.drop(columns=["is_baseline", "tool"]).sort_values("percent_savings_vs_baseline",
                         ascending=False), hide_index=True, width="stretch")

# ===========================================================================
# Tab 2 - one upgrade compared with the baseline
# ===========================================================================
with tab_one:
    runs = sims.set_index("scenario_id")
    upgrade_ids = sims.loc[~sims["is_baseline"], "scenario_id"].tolist()
    base_id = sims.loc[sims["is_baseline"], "scenario_id"]
    if not upgrade_ids or base_id.empty:
        st.info("simulation_results.csv needs a baseline row and at least one upgrade row.")
    else:
        base_id = base_id.iloc[0]
        scenario = st.selectbox("Upgrade", upgrade_ids,
                                format_func=lambda s: f"{s}: {runs.loc[s, 'upgrade_description']}")
        r, b = runs.loc[scenario], runs.loc[base_id]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Site EUI (kBtu/sf/yr)", f"{r['site_EUI']:.1f}", delta=f"{r['site_EUI'] - b['site_EUI']:+.1f}",
                  delta_color="inverse", border=True)
        m2.metric("Electricity (kWh)", f"{r['electricity_kWh']:,.0f}",
                  delta=f"{r['electricity_kWh'] - b['electricity_kWh']:+,.0f}", delta_color="inverse", border=True)
        m3.metric("Natural gas (therms)", f"{r['gas_therms']:,.0f}",
                  delta=f"{r['gas_therms'] - b['gas_therms']:+,.0f}", delta_color="inverse", border=True)
        m4.metric("Savings vs. baseline", f"{r['percent_savings_vs_baseline']:.1f}%", border=True)
        st.caption("Changes are compared with the baseline model. Green = less energy.")

        if not end_uses.empty:
            eu = end_uses[end_uses["scenario_id"].isin([base_id, scenario])].copy()
            if not eu.empty:
                st.subheader("Where the energy goes (end uses)")
                gfa = inputs.loc[inputs["key"] == "gross_floor_area", config.PRIMARY_SIM_TOOL] if not inputs.empty else []
                gfa = float(gfa.iloc[0]) if len(gfa) else None
                eu["value"] = eu["energy_kbtu"] / gfa if gfa else eu["energy_kbtu"]
                unit = "kBtu/sf/yr" if gfa else "kBtu/yr"
                eu["label"] = eu["end_use"] + " (" + eu["fuel"].str.replace("Natural gas", "gas").str.lower() + ")"
                eu["run"] = eu["scenario_id"].map({base_id: "Baseline", scenario: "After upgrade"})
                fig = px.bar(eu, y="label", x="value", color="run", barmode="group", orientation="h",
                             category_orders={"run": ["Baseline", "After upgrade"]},
                             color_discrete_map={"Baseline": COLOR_REF, "After upgrade": TOOL_COLORS["DesignBuilder"]},
                             labels={"value": f"Energy ({unit})", "label": "", "run": ""})
                fig.update_traces(marker_line_width=1, marker_line_color="white",
                                  hovertemplate="%{y}: %{x:.2f} " + unit + "<extra></extra>")
                fig.update_layout(legend=dict(orientation="h", y=1.08, x=0), height=380, margin=dict(t=30),
                                  yaxis=dict(categoryorder="total ascending"))
                st.plotly_chart(fig, width="stretch")

        if not qc.empty and scenario in set(qc["scenario_id"]):
            c = qc.set_index("scenario_id").loc[scenario]
            if pd.notna(c["percent_savings"]):
                gap = r["percent_savings_vs_baseline"] - c["percent_savings"]
                st.markdown(f"**Hand-calc cross-check:** {c['percent_savings']:.1f}% "
                            f"(DesignBuilder {r['percent_savings_vs_baseline']:.1f}%, gap "
                            f"<span style='color:{CORAL}'>{gap:+.1f} pts</span>). {c['method']}",
                            unsafe_allow_html=True)

# ===========================================================================
# Tab 3 - full model inputs
# ===========================================================================
with tab_inputs:
    model_panel(inputs)
