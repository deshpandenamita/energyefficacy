"""
ui.py - small pieces of interface shared by several pages.
"""
import streamlit as st

from src.theme import BLUE, BLUE_LIGHT, BLUE_PALE, CORAL, CORAL_DARK, CORAL_LIGHT, MUTED, NAVY, REF, SURFACE, TEXT, WARM_GRAY

# Colors used across all charts (the four site colors, set in src/theme.py)
COLOR_PRIMARY = BLUE            # deep blue: Boston buildings / DesignBuilder / electricity
COLOR_SECONDARY = CORAL         # coral: the selected building / gas
COLOR_TERTIARY = BLUE_LIGHT     # light blue: quick hand calculation / "other" fuels
COLOR_REF = REF                 # gray: reference lines (benchmarks, targets)
TOOL_COLORS = {"DesignBuilder": COLOR_PRIMARY, "Quick calc": COLOR_TERTIARY}
FUEL_COLORS = {"Electricity": COLOR_PRIMARY, "Natural gas": COLOR_SECONDARY, "Other (district/oil)": COLOR_TERTIARY}


def model_panel(inputs, categories=None):
    """
    Show the DesignBuilder model's inputs as a compact two-column table.
    """
    if inputs.empty:
        st.info("Add data/model_inputs.csv to show the model inputs here.")
        return
    df = inputs if categories is None else inputs[inputs["category"].isin(categories)]
    value_col = "DesignBuilder" if "DesignBuilder" in df.columns else None
    if value_col is None:
        st.info("model_inputs.csv needs a 'DesignBuilder' column with the model's values.")
        return
    table = df[["parameter", "unit", value_col]].copy()
    table["parameter"] = table["parameter"] + table["unit"].fillna("").map(lambda u: f" ({u})" if u else "")
    table = table.drop(columns="unit").rename(columns={value_col: "DesignBuilder model"})
    st.dataframe(table, hide_index=True, width="stretch",
                 height=min(38 + 35 * len(table), 560))


def load_data_or_stop():
    """
    Load all datasets. If something is wrong (missing file, unrecognized
    columns), show the error on the page and stop instead of crashing.
    """
    from src.data_loader import load_all
    try:
        return load_all()
    except FileNotFoundError as err:
        st.error(f"Data file not found: {err.filename}. See the README section 'Adding your real data'.")
    except (ValueError, KeyError) as err:
        st.error(f"Problem reading the data: {err}")
    st.stop()


def add_reference_lines(fig, lines, orientation="v", fmt=".0f"):
    """
    Draw dashed gray reference lines (benchmarks, targets) on a Plotly chart.
    lines: list of (label, value). orientation "v" = vertical, "h" = horizontal.
    fmt: number format of the value in the label (e.g. ".1f" for 2.4).
    """
    dashes = ["dash", "dot", "dashdot"]
    lines = [(label, value) for label, value in lines if value is not None]
    for i, (label, value) in enumerate(lines):
        style = dict(line_dash=dashes[i % 3], line_color=COLOR_REF, line_width=1.5)
        text = f"{label}: {value:{fmt}}"
        if orientation == "v":
            fig.add_vline(x=value, **style)
            # label ABOVE the plot area, stacked so labels never cover bars or each other
            fig.add_annotation(x=value, y=1.02 + i * 0.07, xref="x", yref="paper", text=text,
                               showarrow=False, xanchor="left", yanchor="bottom",
                               font=dict(size=11, color=COLOR_REF))
        else:
            fig.add_hline(y=value, **style)
            # label just past the right edge of the plot
            fig.add_annotation(x=1.01, y=value, xref="paper", yref="y", text=text,
                               showarrow=False, xanchor="left", font=dict(size=11, color=COLOR_REF))
    if orientation == "v":
        fig.update_layout(margin=dict(t=40 + 22 * len(lines)))
    else:
        fig.update_layout(margin=dict(r=150))
    return fig


def building_label(row):
    return f"{row['building_name']}  ·  BERDO {row['building_id']}"


def building_picker(berdo, key, label="Choose a building (type an address to search)"):
    """
    One dropdown to pick a building. You can type in it to search by address.

    The choice is saved in st.session_state["selected_building_id"], so the
    same building stays selected when you switch pages.
    Returns the selected row (a pandas Series).
    """
    df = berdo.sort_values("building_name")
    ids = df["building_id"].tolist()
    labels = {r["building_id"]: building_label(r) for _, r in df.iterrows()}
    current = st.session_state.get("selected_building_id")
    index = ids.index(current) if current in ids else 0

    chosen = st.selectbox(label, ids, index=index, format_func=labels.get, key=f"{key}_select")
    st.session_state["selected_building_id"] = chosen
    return berdo[berdo["building_id"] == chosen].iloc[0]


# ---------------------------------------------------------------------------
# Plain-language helpers (for visitors without an energy background)
# ---------------------------------------------------------------------------
# Status colors are only used for grades, always together with a letter + word,
# never as the only signal.
# Grades run from deep blue (A, best) through warm gray (C) to coral (E, worst)
GRADE_COLORS = {"A": BLUE, "B": BLUE_LIGHT, "C": WARM_GRAY, "D": CORAL_LIGHT, "E": CORAL, None: REF}

GLOSSARY = {
    "Energy use per square foot (EUI)":
        "How much energy a building uses in a year, divided by its floor area. "
        "Measured in kBtu per square foot. **Lower is better.** It lets you compare "
        "big and small buildings fairly.",
    "kBtu": "A unit of energy (1,000 British thermal units). 1 kWh of electricity = 3.4 kBtu.",
    "Percentile": "\"Better than 70% of offices\" means 70% of Boston offices use MORE energy per square foot.",
    "BERDO": "Boston's law that makes large buildings report their energy use every year. "
             "The building data here comes from it.",
    "CBECS": "A national survey of US commercial buildings by the Energy Information "
             "Administration. Used here as the 'typical US office' benchmark.",
    "ENERGY STAR target": "Energy use that would earn a building a top ENERGY STAR score (75 out of 100).",
    "Energy simulation": "A detailed computer model of a building (made in DesignBuilder) "
                         "that predicts how much energy an upgrade would save before anyone builds it.",
    "Greenhouse gas (GHG)": "Climate-warming emissions from burning fuel and using electricity, "
                            "in metric tons of CO2-equivalent.",
}

# Plain explanation for each upgrade category
CATEGORY_EXPLAINED = {
    "envelope": ("🧱", "Insulation", "Better insulation in walls and roof keeps heat inside in winter."),
    "windows": ("🪟", "Windows", "Better windows lose less heat and let in less unwanted summer sun."),
    "HVAC": ("🔥", "Heating & cooling", "More efficient equipment makes the same comfort with less energy."),
    "lighting": ("💡", "Lighting", "LED lights and daylight sensors use far less electricity."),
    "ventilation": ("🌬️", "Fresh air", "Smarter ventilation brings in fresh air without wasting heat."),
    "controls": ("🎛️", "Smart controls", "Turning systems down when nobody is there."),
}


def glossary_sidebar():
    """'What do these words mean?' box in the sidebar, on every page."""
    with st.sidebar:
        st.markdown("#### 📖 What do these words mean?")
        for term, meaning in GLOSSARY.items():
            with st.expander(term):
                st.markdown(meaning)


def grade_card(letter, label, headline, detail=""):
    """A big, friendly result card: colored letter grade + one-sentence explanation."""
    color = GRADE_COLORS.get(letter, GRADE_COLORS[None])
    text_color = NAVY if letter in ("B", "C", "D") else "#ffffff"  # best contrast on each grade color
    st.markdown(
        f"""
        <div style="display:flex;gap:20px;align-items:center;padding:20px 24px;border-radius:16px;
                    border:1px solid rgba(31,58,104,0.12);background:{SURFACE};margin:8px 0 16px 0;">
          <div style="min-width:84px;height:84px;border-radius:14px;background:{color};color:{text_color};
                      
                      display:flex;flex-direction:column;align-items:center;justify-content:center;">
            <div style="font-size:40px;font-weight:700;line-height:1;">{letter or '?'}</div>
            <div style="font-size:12px;font-weight:600;margin-top:4px;">{label}</div>
          </div>
          <div>
            <div style="font-size:22px;font-weight:600;color:{TEXT};line-height:1.3;">{headline}</div>
            <div style="font-size:15px;color:{MUTED};margin-top:6px;">{detail}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def rank_strip(berdo, value, label="This building", extra_markers=None):
    """
    One horizontal strip with every Boston office as a small gray dot, and the
    chosen building as a big orange dot. Shows at a glance where it stands.
    extra_markers: optional list of (label, value) shown as gray tick lines.
    """
    import numpy as np
    import plotly.graph_objects as go

    rng = np.random.default_rng(0)  # small vertical jitter so dots don't sit on top of each other
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=berdo["site_eui"], y=rng.uniform(-0.3, 0.3, len(berdo)), mode="markers",
        marker=dict(size=7, color="#d3cbbd", opacity=0.9), name="Other Boston offices",
        text=berdo["building_name"], hovertemplate="%{text}<br>%{x:.0f} kBtu/sf<extra></extra>"))
    for name, v in (extra_markers or []):
        if v is None:
            continue
        fig.add_vline(x=v, line_dash="dot", line_color=COLOR_REF, line_width=1.5)
        fig.add_annotation(x=v, y=0.52, text=name, showarrow=False, yanchor="bottom",
                           font=dict(size=11, color=MUTED))
    fig.add_trace(go.Scatter(
        x=[value], y=[0], mode="markers", name=label,
        marker=dict(size=22, color=COLOR_SECONDARY, line=dict(width=3, color="white")),
        hovertemplate=f"{label}<br>%{{x:.0f}} kBtu/sf<extra></extra>"))
    top = float(berdo["site_eui"].quantile(0.99)) * 1.05
    fig.update_layout(
        height=190, margin=dict(l=10, r=10, t=30, b=40), showlegend=False,
        xaxis=dict(title="Energy use per square foot (kBtu/sf per year)", range=[0, max(top, value * 1.1)],
                   gridcolor="#ece5d8"),
        yaxis=dict(visible=False, range=[-0.6, 0.8]),
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.add_annotation(x=0, y=-0.55, xref="x", text="◀ uses less energy (better)", showarrow=False,
                       xanchor="left", font=dict(size=12, color=BLUE))
    fig.add_annotation(x=1, y=-0.55, xref="paper", text="uses more energy (worse) ▶", showarrow=False,
                       xanchor="right", font=dict(size=12, color=CORAL_DARK))
    return fig


def has_sample_values():
    """True while CBECS/targets are placeholders or the model inputs are marked SAMPLE."""
    from src.data_loader import load_cbecs, load_model_inputs, load_targets
    sources = list(load_cbecs().get("source", [])) + list(load_targets().get("source", []))
    inputs = load_model_inputs()
    model_sample = not inputs.empty and inputs["notes"].astype(str).str.contains("SAMPLE").any()
    return model_sample or any("PLACEHOLDER" in str(s).upper() for s in sources)


def sample_data_note():
    """A small, calm note that some numbers are placeholders (not a scary warning)."""
    if has_sample_values():
        st.caption("ℹ️ Building data is real (Boston BERDO). Upgrade savings and national benchmarks "
                   "are still sample values while this student project is in progress.")


def fmt(value, suffix="", digits=1):
    """Format a number for display; shows 'n/a' for missing values."""
    if value is None:
        return "n/a"
    return f"{value:,.{digits}f}{suffix}"
