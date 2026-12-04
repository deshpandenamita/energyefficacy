"""
Citywide retrofit tool - what every Boston office needs to meet the BERDO limits.

The numbers come from the EnergyPlus pipeline in /energyplus (run: python energyplus/pipeline.py):
typical office types (size x age) are simulated with each upgrade, then fitted to every real
office's BERDO electricity and fuel use.

  1. The city: how many offices meet the 2030 / 2035 / 2040 limits with each upgrade
  2. One building: its emissions with each upgrade and the simplest upgrade that meets each limit
  3. How it works: method, assumptions and how well the models fit
"""
import pandas as pd
import plotly.express as px
import streamlit as st

from energyplus import settings as S
from src.theme import BLUE, BLUE_LIGHT, CORAL, NAVY, hero, stat_cards
from src.ui import add_reference_lines

LIMIT_YEARS = [2030, 2035, 2040]
YEAR_COLORS = {"2030": BLUE_LIGHT, "2035": BLUE, "2040": "#0f2140"}  # light -> dark = later, stricter
FUEL_NAMES = {"gas": "Natural gas", "steam": "District steam", "oil": "Oil", "electric": "All-electric"}


@st.cache_data
def load_citywide():
    res = pd.read_csv(S.CITYWIDE_RESULTS_FILE, dtype={"building_id": str})
    summ = pd.read_csv(S.CITYWIDE_SUMMARY_FILE)
    return res, summ


@st.cache_data
def load_assumptions():
    return (pd.read_csv(S.VINTAGES_FILE), pd.read_csv(S.UPGRADES_FILE),
            pd.read_csv(S.EMISSION_FACTORS_FILE).dropna())


hero("Citywide retrofit tool",
     "What does each Boston office need to meet the city's emissions limits? "
     "<b>EnergyPlus</b> models of typical office types, fitted to every office's real energy use.",
     kicker="Every office, every upgrade")

if not S.CITYWIDE_RESULTS_FILE.exists():
    st.warning("No citywide results yet. Run the EnergyPlus pipeline first:  "
               "`.venv\\Scripts\\python energyplus\\pipeline.py`", title="Results missing")
    st.stop()

res, summ = load_citywide()
base = res[res["scenario"] == "BASE"]
n = base["building_id"].nunique()


def share(scenario, year):
    row = summ[(summ["scenario"] == scenario) & (summ["limit_year"] == year)]
    return float(row["share_meeting"].iloc[0]) * 100


stat_cards([
    {"icon": "🏢", "label": "Offices modelled", "value": f"{n}",
     "sub": f"{base['archetype'].nunique()} typical types simulated in EnergyPlus", "color": BLUE},
    {"icon": "📅", "label": "Meet the 2035 limit today", "value": f"{share('BASE', 2035):.0f}%",
     "sub": f"limit {S.BERDO_OFFICE_LIMITS[2035]} kg CO₂e/sf", "color": CORAL},
    {"icon": "🧱", "label": "…with efficiency upgrades", "value": f"{share('PKG_EFF', 2035):.0f}%",
     "sub": "insulation, windows, air sealing, LEDs", "color": BLUE_LIGHT},
    {"icon": "⚡", "label": "…with efficiency + heat pump", "value": f"{share('PKG_ELEC', 2035):.0f}%",
     "sub": "the electrified package", "color": NAVY},
])

# --- 1. The city -----------------------------------------------------------------------
st.subheader("How many offices meet each limit, with each upgrade?")
order = ["BASE", "LED", "AIR", "ROOF", "WALL", "WIN", "BEST_SINGLE", "HP", "PKG_EFF", "PKG_ELEC"]
city = summ[summ["limit_year"].isin(LIMIT_YEARS)].copy()
city["order"] = city["scenario"].map({s: i for i, s in enumerate(order)})
city = city.dropna(subset=["order"]).sort_values(["order", "limit_year"])
city["share_pct"] = city["share_meeting"] * 100
city["limit_year"] = city["limit_year"].astype(str)
fig = px.bar(city, x="label", y="share_pct", color="limit_year", barmode="group",
             color_discrete_map=YEAR_COLORS, custom_data=["offices_meeting", "offices", "limit"],
             labels={"label": "", "share_pct": "Offices meeting the limit (%)", "limit_year": "BERDO limit"})
fig.update_traces(marker_line_width=1, marker_line_color="white",
                  hovertemplate="%{x}<br>%{y:.0f}% of offices (%{customdata[0]} of %{customdata[1]})"
                                "<br>limit %{customdata[2]} kg CO₂e/sf<extra></extra>")
fig.update_layout(height=420, yaxis_range=[0, 100], legend_title_text="BERDO limit",
                  margin=dict(t=20, b=10), xaxis_tickangle=-30)
st.plotly_chart(fig, width="stretch",
                alt="Grouped bar chart: share of Boston offices meeting the 2030, 2035 and 2040 BERDO limits for each upgrade.")

best35, eff40, elec40 = share("BEST_SINGLE", 2035), share("PKG_EFF", 2040), share("PKG_ELEC", 2040)
st.info(f"Even the best single efficiency upgrade lets only **{best35:.0f}%** of offices meet the 2035 limit. "
        f"For 2040, the efficiency package gets **{eff40:.0f}%** there and adding a heat pump gets "
        f"**{elec40:.0f}%**: switching the heating fuel matters more as the limits tighten.",
        title="Takeaway")

# --- 2. One building --------------------------------------------------------------------
st.subheader("What does one building need?")
labels = base.sort_values("address").set_index("building_id")["address"].fillna("").to_dict()
ids = list(labels)
current = st.session_state.get("selected_building_id")
default = current if current in labels else ("102498" if "102498" in labels else ids[0])
chosen = st.selectbox("Choose a building (type an address to search)", ids, index=ids.index(default),
                      format_func=lambda i: f"{labels[i]}  ·  BERDO {i}", key="citywide_building")
st.session_state["selected_building_id"] = chosen
b = res[res["building_id"] == chosen].copy()
b0 = b[b["scenario"] == "BASE"].iloc[0]

with st.container(horizontal=True):
    st.metric("Office type", f"{b0['size_class'].title()}, {b0['vintage']}", border=True)
    st.metric("Heating fuel", FUEL_NAMES.get(b0["heating_fuel"], b0["heating_fuel"]), border=True)
    st.metric("Emissions today", f"{b0['ghg_kg_sf']:.2f} kg CO₂e/sf", border=True)
    st.metric("Model fit", "Good" if b0["calibration_fit"] == "good" else "Rough", border=True,
              help="How close the typical type was to this building before calibration. "
                   "Good = simulated electricity and fuel within a factor of two of what it reported.")

needs = " · ".join(f"**{y}:** {b0[f'needs_for_{y}']}" for y in LIMIT_YEARS)
st.markdown(f"Simplest upgrade that meets each limit: {needs}")

b["is_today"] = b["scenario"] == "BASE"
fig2 = px.bar(b, x="label", y="ghg_kg_sf", color="is_today", text=b["ghg_kg_sf"].round(2),
              color_discrete_map={True: CORAL, False: BLUE},
              labels={"label": "", "ghg_kg_sf": "Emissions (kg CO₂e per sq ft per year)"})
fig2.update_traces(textposition="outside", marker_line_width=1, marker_line_color="white",
                   hovertemplate="%{x}: %{y:.2f} kg CO₂e/sf<extra></extra>")
fig2.update_layout(height=400, showlegend=False, xaxis_tickangle=-30, margin=dict(t=20, b=10),
                   yaxis_range=[0, max(b["ghg_kg_sf"].max(), S.BERDO_OFFICE_LIMITS[2030]) * 1.2])
add_reference_lines(fig2, [(f"{y} limit", S.BERDO_OFFICE_LIMITS[y]) for y in LIMIT_YEARS], "h", fmt=".1f")
st.plotly_chart(fig2, width="stretch",
                alt=f"Bar chart of emissions per square foot for {labels[chosen]} with each upgrade, "
                    "with the 2030, 2035 and 2040 BERDO limits as lines.")

table = b[["label", "site_eui", "ghg_kg_sf", "ghg_saving_pct"] + [f"meets_{y}" for y in LIMIT_YEARS]]
st.dataframe(table, hide_index=True, width="stretch", alt=f"Results table for {labels[chosen]}",
             column_config={
                 "label": "Upgrade",
                 "site_eui": st.column_config.NumberColumn("Energy use (kBtu/sf)", format="%.1f"),
                 "ghg_kg_sf": st.column_config.NumberColumn("Emissions (kg CO₂e/sf)", format="%.2f"),
                 "ghg_saving_pct": st.column_config.NumberColumn("Emissions cut", format="%.0f%%"),
                 **{f"meets_{y}": st.column_config.CheckboxColumn(f"Meets {y}") for y in LIMIT_YEARS}})
if b0["calibration_fit"] != "good":
    st.caption("This building's energy use is quite different from its typical type, so treat its "
               "upgrade results as a rough estimate.")

# --- 3. How it works ---------------------------------------------------------------------
st.subheader("How it works")
st.markdown(
    "1. **Sort** every office into a typical type by size (small / medium / large) and age "
    "(before 1980 / 1980–2003 / 2004 and later), and note its main heating fuel from BERDO.\n"
    "2. **Simulate** each type in **EnergyPlus** with Boston weather, starting from the U.S. DOE reference "
    "office models with the insulation, windows, air leakage, lighting and heating efficiency of its age.\n"
    "3. **Upgrade** each type: wall and roof insulation, windows, air sealing, LEDs and the efficiency package. "
    "Heat pumps are applied hour by hour, using how well a cold-climate heat pump works at each outdoor temperature.\n"
    "4. **Fit** each real office: scale its type's electricity and fuel to what it reported to BERDO, then apply "
    "each upgrade's simulated change. Emissions use BERDO's own emission factors.")
fit_share = (base["calibration_fit"] == "good").mean() * 100
ratio = (base["uncalibrated_model_eui"] / base["actual_eui"]).median()
st.caption(f"Before fitting, the typical types were within a factor of two of the real buildings' electricity and "
           f"fuel for {fit_share:.0f}% of offices (median simulated / real energy use: {ratio:.2f}). "
           "This is a screening tool, not an energy audit: BERDO does not report each building's walls, windows "
           "or HVAC system, so those come from its type.")

vint, upg, ef = load_assumptions()
with st.expander("Assumptions: what each age group is made of"):
    st.dataframe(vint, hide_index=True, width="stretch", alt="Building assumptions by age group")
with st.expander("Assumptions: what each upgrade changes"):
    st.dataframe(upg, hide_index=True, width="stretch", alt="Upgrade assumptions")
with st.expander("Emission factors (from BERDO's reported data)"):
    st.dataframe(ef, hide_index=True, width="stretch", alt="Emission factors by fuel")
