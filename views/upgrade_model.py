"""
Upgrade the model - see the simulation model in 3D, pick upgrades, and watch the
building and its numbers change.

  Left:  upgrade choices, grouped by building part (walls, roof, windows, heating...)
  Right: the 3D model. Upgraded parts turn blue; "heat-loss view" works like a thermal camera.
  Below: before/after results as simple charts (gauge, step-by-step waterfall, energy flow,
         energy by use, where heat escapes) and what it could mean for a real Boston office.

Numbers come from your DesignBuilder runs (data/simulation_results.csv).
Several upgrades together are ESTIMATED by multiplying what each one leaves over
(see src/upgrades.py) - simulate the full package for an exact number.
"""
import plotly.graph_objects as go
import streamlit as st

import config
from src import analysis, building_model, upgrades
from src.data_loader import load_model_data
from src.theme import AQUA, BLUE, CATEGORICAL, CORAL, MUTED, NAVY, ORANGE, REF, hero, legend_chips, section, stat_cards
from src.ui import GRADE_COLORS, building_picker, load_data_or_stop, sample_data_note

berdo, report, cbecs, targets, sims = load_data_or_stop()
inputs, end_uses, params = load_model_data()

BEFORE = REF        # gray = today
AFTER = BLUE        # deep blue = after upgrades

hero("Upgrade the building and watch it change",
     "This is the office building from the energy simulation, in 3D. Pick upgrades on the left: the "
     "parts you change turn <b>blue</b>, and the energy, money and CO₂ numbers update below.",
     kicker="Your simulation model in 3D", art=None)

# --- Results come from the DesignBuilder model ---------------------------------------
tool = config.PRIMARY_SIM_TOOL
menu = upgrades.menu(sims, params, tool)
model_gfa = building_model._safe(inputs, "gross_floor_area", 100_000, tool)
descriptions = dict(zip(sims["scenario_id"], sims["upgrade_description"]))
savings = sims[sims["tool"] == tool].set_index("scenario_id")["percent_savings_vs_baseline"].to_dict()


def short(sid):
    text = descriptions.get(sid, sid).split("(")[0].strip()
    return f"{text} (−{savings.get(sid, 0):.0f}%)"


def key_for(component):
    return f"um_{tool}_{component}"


# Quick-pick buttons fill in the choices (callbacks run before the widgets are drawn)
def pick_best():
    for g in menu:
        ids = [o[0] for o in g["options"]]
        st.session_state[key_for(g["component"])] = (max(ids, key=lambda s: savings.get(s, 0))
                                                     if g["exclusive"] else ids)


def pick_low_cost():
    clear()
    for g in menu:
        if g["component"] in ("Lighting", "Controls"):
            st.session_state[key_for(g["component"])] = [o[0] for o in g["options"]]


def clear():
    for g in menu:
        st.session_state[key_for(g["component"])] = None if g["exclusive"] else []


controls, picture = st.columns([1, 1.9], gap="large")

with controls:
    st.markdown("#### Choose upgrades")
    with st.container(horizontal=True, gap="small"):  # wraps onto two lines on narrow screens
        st.button("⭐ Best of all", on_click=pick_best, help="The strongest option for every part")
        st.button("💸 Low-cost", on_click=pick_low_cost, help="Lighting and controls only")
        st.button("↺ Clear", on_click=clear)
    selected = []
    for g in menu:
        icon = upgrades.COMPONENT_ICONS.get(g["component"], "")
        hint = "pick one" if g["exclusive"] else "pick any"
        choice = st.pills(f"{icon} {g['component']} · {hint}", [o[0] for o in g["options"]], format_func=short,
                          selection_mode="single" if g["exclusive"] else "multi", key=key_for(g["component"]))
        if choice:
            selected += [choice] if isinstance(choice, str) else list(choice)

states = upgrades.component_states(selected, params)
result = upgrades.combine(selected, sims, model_gfa, tool)

with picture:
    v1, v2 = st.columns([2, 1])
    view = v1.segmented_control("View", ["🏢 Normal", "🌡️ Heat-loss view"], default="🏢 Normal", key="um_view",
                                label_visibility="collapsed")
    labels_on = v2.toggle("Labels", value=True, key="um_labels")
    heat = view == "🌡️ Heat-loss view"
    fig, source = building_model.build_figure(inputs, states, "heat" if heat else "normal", labels_on, height=540,
                                              tool=tool)
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False, "modeBarButtonsToRemove": ["toImage"]})
    if heat:
        st.caption("🌡️ Like a thermal camera in winter: **dark coral** surfaces let a lot of heat escape, "
                   "**pale** ones keep it in. Windows are usually the weak spot.")
    else:
        legend_chips([(building_model.WALL, "Walls today"), (building_model.UP_WALL, "Upgraded walls"),
                      (building_model.GLASS, "Windows today"), (building_model.UP_GLASS, "Upgraded windows"),
                      (building_model.UP_EQUIP, "New equipment"), (building_model.SLAB_LED, "LED-lit floors")])
    st.caption(f"Drag to rotate · scroll or pinch to zoom · {source}")

if result is None:
    st.warning("No baseline row found for this tool in simulation_results.csv.")
    st.stop()

before, after = result["before"], result["after"]

# --- Headline numbers ------------------------------------------------------------------
edges = upgrades.eui_grade_thresholds(berdo)
g_before = analysis.grade(analysis.percentile_rank(before["eui"], berdo["site_eui"]))
g_after = analysis.grade(analysis.percentile_rank(after["eui"], berdo["site_eui"]))
section("What changes", "Yearly numbers for the model building, today vs. with your upgrades." if selected
        else "Pick at least one upgrade above to see the difference.", kicker="Results", color=AQUA)
cars = (before["co2_t"] - after["co2_t"]) / config.TONS_CO2_PER_CAR_YEAR
stat_cards([
    {"icon": "⚡", "label": "Energy use per sq ft", "value": f"{before['eui']:.0f} → {after['eui']:.0f}",
     "sub": f"{result['percent_saved']:.0f}% less energy" if selected else "kBtu per sq ft per year",
     "tone": "good" if result["percent_saved"] > 0 else "", "color": BLUE},
    {"icon": "💵", "label": "Energy bill per year", "value": f"${after['cost'] / 1000:,.0f}k",
     "sub": (f"saves ${(before['cost'] - after['cost']) / 1000:,.0f}k a year" if before["cost"] > after["cost"]
             else f"costs ${(after['cost'] - before['cost']) / 1000:,.0f}k more a year" if selected else
             f"today: ${before['cost'] / 1000:,.0f}k"),
     "tone": "good" if before["cost"] > after["cost"] else ("bad" if selected else ""), "color": AQUA},
    {"icon": "🌍", "label": "CO₂ per year", "value": f"{after['co2_t']:,.0f} t",
     "sub": f"≈ {cars:,.0f} cars off the road" if cars > 0.5 else f"today: {before['co2_t']:,.0f} t",
     "tone": "good" if cars > 0.5 else "", "color": ORANGE},
    {"icon": "🏅", "label": "Grade among Boston offices", "value": f"{g_before[0]} → {g_after[0]}",
     "sub": f"{g_before[1]} → {g_after[1]}", "tone": "good" if g_after[0] < g_before[0] else "", "color": NAVY},
])
if selected and before["cost"] < after["cost"]:
    st.caption("💡 Heat pumps swap cheap gas for pricier electricity: energy and CO₂ drop, but the bill can rise. "
               "Prices are set in config.py.")

# --- Gauge + waterfall --------------------------------------------------------------------
left, right = st.columns(2, gap="large")
with left:
    st.markdown("##### Where it would rank in Boston")
    top = max(edges[-2] * 1.35, before["eui"] * 1.1)
    letters = [b[1] for b in config.GRADE_BANDS]
    tints = {"A": "#c9d5ea", "B": "#e1e8f3", "C": "#efe9de", "D": "#fbe1d8", "E": "#f8c9bc"}
    steps = [dict(range=[edges[n], min(edges[n + 1], top)], color=tints.get(letters[n], "#eee"))
             for n in range(len(letters)) if edges[n] < top]
    gauge = go.Figure(go.Indicator(
        mode="gauge+number+delta", value=after["eui"], number=dict(suffix=" kBtu/sf", font=dict(size=34)),
        delta=dict(reference=before["eui"], decreasing=dict(color=BLUE), increasing=dict(color=CORAL),
                   valueformat=".0f"),
        gauge=dict(axis=dict(range=[0, top], tickwidth=1), bar=dict(color=BLUE, thickness=0.28), steps=steps,
                   threshold=dict(line=dict(color=CORAL, width=4), thickness=0.9, value=before["eui"]),
                   bgcolor="rgba(0,0,0,0)", borderwidth=0)))
    for n in range(len(letters)):  # grade letters in the colored bands
        if edges[n] < top:
            mid = (edges[n] + min(edges[n + 1], top)) / 2
            import math
            ang = math.pi * (1 - mid / top)
            gauge.add_annotation(x=0.5 + 0.47 * math.cos(ang) * 0.92, y=0.08 + 0.85 * math.sin(ang) * 0.92,
                                 xref="paper", yref="paper", text=f"<b>{letters[n]}</b>", showarrow=False,
                                 font=dict(size=14, color=NAVY))
    gauge.update_layout(height=300, margin=dict(l=30, r=30, t=20, b=10), paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(gauge, width="stretch")
    st.caption("Needle = with upgrades · coral line = today · bands = Boston grades A (best) to E.")

with right:
    st.markdown("##### Step by step")
    if result["steps"]:
        labels, deltas, prev = ["Today"], [before["eui"]], before["eui"]
        for desc, eui in result["steps"]:
            text = desc.split("(")[0].strip()
            labels.append(text if len(text) <= 24 else text[:23] + "…")
            deltas.append(eui - prev)
            prev = eui
        labels.append("With upgrades")
        deltas.append(after["eui"])
        # Horizontal, so the upgrade names stay readable on a phone
        wf = go.Figure(go.Waterfall(
            orientation="h", y=labels, x=deltas,
            measure=["absolute"] + ["relative"] * (len(labels) - 2) + ["total"],
            text=[(f"{d:+.1f}" if abs(d) < 1 else f"{d:+.0f}") if 0 < i < len(labels) - 1 else f"{d:.0f}"
                  for i, d in enumerate(deltas)],
            textposition="outside", connector=dict(line=dict(color=MUTED, width=1)),
            decreasing=dict(marker=dict(color=AQUA)), increasing=dict(marker=dict(color=ORANGE)),
            totals=dict(marker=dict(color=BLUE)),
            hovertemplate="%{y}: %{x:.1f} kBtu/sf<extra></extra>"))
        wf.update_layout(height=max(300, 70 + 30 * len(labels)), margin=dict(l=10, r=10, t=10, b=10),
                         xaxis=dict(title="kBtu per sq ft", gridcolor="#e8ebf0", range=[0, before["eui"] * 1.15]),
                         yaxis=dict(autorange="reversed"), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(wf, width="stretch")
        st.caption("Each light-blue bar is how much one upgrade lowers energy use, on top of the ones before it.")
    else:
        st.info("Pick upgrades on the left to see how each one brings energy use down.")

# --- Detail charts ---------------------------------------------------------------------------
section("Look closer", "Four simple ways to see the same change.", kicker="Charts", color=BLUE)
eu = upgrades.combine_end_uses(selected, end_uses, sims, tool)
heat_rows = building_model.heat_loss_breakdown(inputs, states, tool)
tab_flow, tab_use, tab_heat, tab_fuel = st.tabs(["🔀 Where the energy goes", "🍩 Energy by use",
                                                 "🌡️ Where heat escapes", "⚡ Electricity vs. gas"])
FUEL_COLORS = {"Electricity": BLUE, "Natural gas": CORAL}

with tab_flow:
    if eu.empty:
        st.info("Add data/simulation_end_uses.csv to see this chart.")
    else:
        which = st.segmented_control("Show", ["Today", "With upgrades"], default="With upgrades", key="um_flow")
        col = "before_kbtu" if which == "Today" else "after_kbtu"
        flows = eu[eu[col] > 0].copy()
        flows["v"] = flows[col] / model_gfa
        fuels = list(dict.fromkeys(flows["fuel"]))
        uses = list(dict.fromkeys(eu.groupby("end_use")["before_kbtu"].sum().sort_values(ascending=False).index))
        nodes = fuels + uses
        fuel_alpha = {"Electricity": "rgba(31,58,104,0.30)", "Natural gas": "rgba(242,105,75,0.35)"}
        sank = go.Figure(go.Sankey(
            arrangement="snap", valueformat=".1f", valuesuffix=" kBtu/sf",
            node=dict(label=nodes, pad=18, thickness=16, line=dict(width=0),
                      color=[FUEL_COLORS.get(n, "#4d6b8a") for n in fuels] + [NAVY] * len(uses)),
            link=dict(source=[nodes.index(f) for f in flows["fuel"]], target=[nodes.index(u) for u in flows["end_use"]],
                      value=flows["v"], color=[fuel_alpha.get(f, "rgba(120,120,120,.3)") for f in flows["fuel"]])))
        sank.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10), font=dict(size=13),
                           paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(sank, width="stretch")
        st.caption("Left: the energy the building buys. Right: what it is used for. Thicker = more energy. "
                   "Switch between today and with upgrades to see the flows shrink or move.")

with tab_use:
    if eu.empty:
        st.info("Add data/simulation_end_uses.csv to see this chart.")
    else:
        by_use = eu.groupby("end_use")[["before_kbtu", "after_kbtu"]].sum() / model_gfa
        by_use = by_use.sort_values("before_kbtu", ascending=False)
        colors = CATEGORICAL
        c1, c2 = st.columns(2)
        for column, (label, field) in zip((c1, c2), (("Today", "before_kbtu"), ("With upgrades", "after_kbtu"))):
            total = by_use[field].sum()
            donut = go.Figure(go.Pie(labels=by_use.index, values=by_use[field], hole=0.62, sort=False,
                                     marker=dict(colors=colors[:len(by_use)], line=dict(color="white", width=2)),
                                     textinfo="percent", hovertemplate="%{label}: %{value:.1f} kBtu/sf<extra></extra>"))
            donut.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10), showlegend=(field == "after_kbtu"),
                                legend=dict(orientation="h", y=-0.1), paper_bgcolor="rgba(0,0,0,0)",
                                title=dict(text=label, x=0.5, font=dict(size=15)),
                                annotations=[dict(text=f"<b>{total:.0f}</b><br>kBtu/sf", showarrow=False,
                                                  font=dict(size=16))])
            column.plotly_chart(donut, width="stretch")
        st.caption("The whole ring is the building's yearly energy; the number in the middle shrinks with upgrades.")

with tab_heat:
    parts = [r[0] for r in heat_rows]
    total0 = sum(r[1] for r in heat_rows)
    hb = go.Figure()
    hb.add_bar(y=parts, x=[r[1] / total0 * 100 for r in heat_rows], name="Today", orientation="h",
               marker=dict(color=BEFORE, cornerradius=4), hovertemplate="%{y}: %{x:.0f}<extra>Today</extra>")
    hb.add_bar(y=parts, x=[r[2] / total0 * 100 for r in heat_rows], name="With upgrades", orientation="h",
               marker=dict(color=AFTER, cornerradius=4), hovertemplate="%{y}: %{x:.0f}<extra>With upgrades</extra>")
    hb.update_layout(barmode="group", height=330, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                     xaxis=dict(title="Share of today's winter heat loss (today's total = 100)", gridcolor="#e8ebf0"),
                     yaxis=dict(autorange="reversed"), legend=dict(orientation="h", y=1.1),
                     paper_bgcolor="rgba(0,0,0,0)", bargap=0.25)
    st.plotly_chart(hb, width="stretch")
    after_total = sum(r[2] for r in heat_rows) / total0 * 100
    st.caption(f"Simple steady-state estimate from the model inputs (U × area, plus air). With these upgrades the "
               f"building loses about **{100 - after_total:.0f}% less heat** in winter.")

with tab_fuel:
    fb = go.Figure()
    for fuel, field, mult in (("Electricity", "electricity_kWh", upgrades.KBTU_PER_KWH),
                              ("Natural gas", "gas_therms", upgrades.KBTU_PER_THERM)):
        vals = [before[field] * mult / model_gfa, after[field] * mult / model_gfa]
        fb.add_bar(x=["Today", "With upgrades"], y=vals, name=fuel, marker=dict(color=FUEL_COLORS[fuel]),
                   text=[f"{v:.0f}" for v in vals], textposition="inside",
                   hovertemplate=f"{fuel}: %{{y:.1f}} kBtu/sf<extra></extra>")
    fb.update_layout(barmode="stack", height=340, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="rgba(0,0,0,0)",
                     yaxis=dict(title="kBtu per sq ft per year", gridcolor="#e8ebf0"),
                     legend=dict(orientation="h", y=1.1), paper_bgcolor="rgba(0,0,0,0)", bargap=0.45)
    fb.update_traces(marker_line_color="white", marker_line_width=2)
    st.plotly_chart(fb, width="stretch")
    st.caption("Heat pumps move heating from gas (coral) to electricity (blue), and use much less energy overall.")

# --- Real building ------------------------------------------------------------------------------
section("What could it mean for a real Boston office?",
        "A rough idea only: the same percentage saving applied to a real building's reported energy use.",
        kicker="Real buildings", color=ORANGE)
b = building_picker(berdo, key="um")
new_eui = b["site_eui"] * (1 - result["percent_saved"] / 100)
gr0 = analysis.grade(analysis.percentile_rank(b["site_eui"], berdo["site_eui"]))
gr1 = analysis.grade(analysis.percentile_rank(new_eui, berdo["site_eui"]))
stat_cards([
    {"icon": "🏢", "label": b["building_name"], "value": f"{b['site_eui']:.0f} → {new_eui:.0f} kBtu/sf",
     "sub": f"{result['percent_saved']:.0f}% less energy (estimate)", "tone": "good" if selected else "", "color": BLUE},
    {"icon": "🏅", "label": "Its grade", "value": f"{gr0[0]} → {gr1[0]}", "sub": f"{gr0[1]} → {gr1[1]}",
     "tone": "good" if gr1[0] < gr0[0] else "", "color": GRADE_COLORS.get(gr1[0], AQUA)},
])

# --- Pictures from the real model & how to connect your software -------------------------------------
images = sorted([p for p in config.MODEL_IMAGES_DIR.glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg")]) \
    if config.MODEL_IMAGES_DIR.exists() else []
if images:
    section("Pictures from the simulation software", kicker="Model renders", color=NAVY)
    cols = st.columns(min(3, len(images)))
    for n, img in enumerate(images):
        cols[n % len(cols)].image(str(img), caption=img.stem.replace("_", " "), width="stretch")

with st.expander("🛠️ How to show YOUR DesignBuilder model here"):
    st.markdown(f"""
DesignBuilder is a desktop program with no web connection, so the dashboard reads files you export:

1. **3D shape:** *File → Export → gbXML*, save it as `data/{config.GBXML_FILE.name}`. The 3D view then
   draws your real walls, roof and windows instead of the simple box (which is sized from `model_inputs.csv`).
2. **Pictures:** save screenshots or renders (DesignBuilder *Visualise* tab) as PNG/JPG in
   `data/{config.MODEL_IMAGES_DIR.name}/`. They appear in a gallery on this page.
3. **Results:** one row per run in `simulation_results.csv` and the end-use report in `simulation_end_uses.csv`.
4. **Combined package (recommended):** simulate all chosen upgrades together and add it as its own row
   (e.g. `PKG-1`), so the report can quote a simulated number instead of this page's estimate.
""")
st.caption("Several upgrades together are estimated by multiplying what each one leaves over (they don't simply add up). "
           "Money and CO₂ use the prices and emission factors in config.py.")
sample_data_note()
