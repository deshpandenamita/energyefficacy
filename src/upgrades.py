"""
upgrades.py - combine several upgrades into one estimate (for the "Upgrade the model" page).

Your simulations give the result of each upgrade ON ITS OWN. Savings from several
upgrades can't just be added together (insulate first, and the new boiler has less
heat to make, so it saves less). The usual quick estimate, used here, multiplies
what is LEFT over:

    new use = baseline use x (use after upgrade 1 / baseline) x (use after upgrade 2 / baseline) x ...

It is done separately for electricity and gas, because some upgrades (heat pumps)
move energy from gas to electricity. This is an estimate: the reliable way is to
simulate the combined package in DesignBuilder, and add it as its own row.
"""
import pandas as pd

import config
from src import analysis

KBTU_PER_KWH = 3.412
KBTU_PER_THERM = 100

# Which part of the building each kind of upgrade changes (used by the 3D model)
# and whether options of that kind replace each other (you can't have two boilers).
COMPONENTS = {
    "wall_r": ("Walls", False), "roof_r": ("Roof", False), "window_u": ("Windows", True),
    "heat_pump": ("Heating", True), "boiler_eff": ("Heating", True),
    "lpd": ("Lighting", False), "daylight": ("Lighting", False),
    "erv": ("Fresh air", False), "dcv": ("Fresh air", False),
    "setback": ("Controls", False), "none": ("Controls", False),
}
COMPONENT_ORDER = ["Walls", "Roof", "Windows", "Heating", "Lighting", "Fresh air", "Controls"]
COMPONENT_ICONS = {"Walls": "🧱", "Roof": "🏠", "Windows": "🪟", "Heating": "🔥",
                   "Lighting": "💡", "Fresh air": "🌬️", "Controls": "🎛️"}


def menu(sims, params, tool=None):
    """
    The upgrade choices, grouped by building part.
    Returns a list of dicts: component, exclusive, options [(scenario_id, description)].
    """
    tool = tool or config.PRIMARY_SIM_TOOL
    runs = sims[(sims["tool"] == tool) & ~sims["is_baseline"]]
    calc = dict(zip(params["scenario_id"], params["calc_type"])) if not params.empty else {}
    groups = {}
    for _, r in runs.iterrows():
        component, exclusive = COMPONENTS.get(calc.get(r["scenario_id"]), (None, False))
        if component is None:  # no parameter row: fall back to the category
            component = {"envelope": "Walls", "windows": "Windows", "HVAC": "Heating", "lighting": "Lighting",
                         "ventilation": "Fresh air", "controls": "Controls"}.get(r["upgrade_category"], "Controls")
            exclusive = component in ("Windows", "Heating")
        g = groups.setdefault(component, {"component": component, "exclusive": exclusive, "options": []})
        g["options"].append((r["scenario_id"], r["upgrade_description"]))
    return [groups[c] for c in COMPONENT_ORDER if c in groups]


def _totals(row):
    return {"electricity_kWh": float(row["electricity_kWh"]), "gas_therms": float(row["gas_therms"])}


def combine(selected, sims, model_floor_area, tool=None):
    """
    Estimate the building's energy use with all selected upgrades.

    Returns dict with:
      before / after: electricity_kWh, gas_therms, eui, cost, co2_t
      steps: list of (label, eui_after_this_step) in the order applied (for the waterfall chart)
      percent_saved
    """
    tool = tool or config.PRIMARY_SIM_TOOL
    runs = sims[sims["tool"] == tool].set_index("scenario_id")
    base = analysis.baseline_row(sims, tool)
    if base is None:
        return None
    before = _totals(base)
    elec, gas = before["electricity_kWh"], before["gas_therms"]
    steps = []
    for sid in selected:
        if sid not in runs.index:
            continue
        r = runs.loc[sid]
        elec *= float(r["electricity_kWh"]) / before["electricity_kWh"]
        gas *= float(r["gas_therms"]) / before["gas_therms"] if before["gas_therms"] else 1
        steps.append((r["upgrade_description"], describe(elec, gas, model_floor_area)["eui"]))
    out = {"before": describe(before["electricity_kWh"], before["gas_therms"], model_floor_area),
           "after": describe(elec, gas, model_floor_area), "steps": steps}
    out["percent_saved"] = (1 - out["after"]["eui"] / out["before"]["eui"]) * 100
    return out


def describe(elec_kwh, gas_therms, floor_area):
    """Energy, money and CO2 for a given electricity and gas use."""
    kbtu = elec_kwh * KBTU_PER_KWH + gas_therms * KBTU_PER_THERM
    return {
        "electricity_kWh": elec_kwh, "gas_therms": gas_therms, "kbtu": kbtu,
        "eui": kbtu / floor_area,
        "cost": elec_kwh * config.ELECTRICITY_PRICE_PER_KWH + gas_therms * config.GAS_PRICE_PER_THERM,
        "co2_t": (elec_kwh * config.ELEC_KG_CO2_PER_KWH + gas_therms * config.GAS_KG_CO2_PER_THERM) / 1000,
    }


def combine_end_uses(selected, end_uses, sims, tool=None):
    """
    End-use breakdown (lighting, heating, ...) after the selected upgrades, same multiply-what's-left idea.
    Returns DataFrame: end_use, fuel, before_kbtu, after_kbtu. Empty if there is no end-use data.
    """
    tool = tool or config.PRIMARY_SIM_TOOL
    if end_uses.empty:
        return pd.DataFrame()
    eu = end_uses[end_uses["tool"] == tool]
    base = eu[eu["scenario_id"] == "BASE"]
    if base.empty:
        return pd.DataFrame()
    base_by_use = base.groupby("end_use")["energy_kbtu"].sum()
    # current state per end use: fuel shares (an upgrade like a heat pump changes the fuel)
    state = {use: base[base["end_use"] == use].groupby("fuel")["energy_kbtu"].sum() for use in base_by_use.index}
    runs = sims[sims["tool"] == tool].set_index("scenario_id")
    b = analysis.baseline_row(sims, tool)
    for sid in selected:
        scen = eu[eu["scenario_id"] == sid]
        if not scen.empty:
            for use in state:
                rows = scen[scen["end_use"] == use].groupby("fuel")["energy_kbtu"].sum()
                if rows.sum() == 0 and base_by_use[use] == 0:
                    continue
                ratio = rows.sum() / base_by_use[use] if base_by_use[use] else 1
                # Only an upgrade that SWITCHES fuel (e.g. heat pump: gas -> electricity) changes the fuel mix
                base_mix = base[base["end_use"] == use].groupby("fuel")["energy_kbtu"].sum()
                base_mix = base_mix / max(base_mix.sum(), 1)
                scen_mix = rows / rows.sum() if rows.sum() else base_mix
                switches = (scen_mix.reindex(base_mix.index.union(scen_mix.index), fill_value=0)
                            - base_mix.reindex(base_mix.index.union(scen_mix.index), fill_value=0)).abs().max() > 0.05
                current_mix = state[use] / state[use].sum() if state[use].sum() else base_mix
                state[use] = (scen_mix if switches else current_mix) * state[use].sum() * ratio
        elif sid in runs.index:  # no end-use rows: scale electric uses and gas uses by the totals
            r = runs.loc[sid]
            factor = {"Electricity": r["electricity_kWh"] / b["electricity_kWh"],
                      "Natural gas": r["gas_therms"] / b["gas_therms"] if b["gas_therms"] else 1}
            for use in state:
                state[use] = state[use] * state[use].index.map(lambda f: factor.get(f, 1)).values
    rows = []
    for use, by_fuel in state.items():
        for fuel, kbtu in by_fuel.items():
            before = base[(base["end_use"] == use) & (base["fuel"] == fuel)]["energy_kbtu"].sum()
            if before or kbtu:
                rows.append({"end_use": use, "fuel": fuel, "before_kbtu": before, "after_kbtu": kbtu})
    return pd.DataFrame(rows)


def eui_grade_thresholds(berdo):
    """EUI values where each A-E grade ends (from the Boston percentiles), for the gauge chart."""
    edges = [0.0]
    for upper, letter, label in config.GRADE_BANDS:
        edges.append(float(berdo["site_eui"].quantile(upper / 100)))
    return edges  # e.g. [0, 37, 48, 58, 71, 300]


def component_states(selected, params):
    """{component: {"scenario_ids": [...], "values": {calc_type: new_value}}} for the 3D model."""
    calc = params.set_index("scenario_id") if not params.empty else pd.DataFrame()
    states = {}
    for sid in selected:
        if sid not in calc.index:
            continue
        ct = calc.loc[sid, "calc_type"]
        component = COMPONENTS.get(ct, ("Controls", False))[0]
        s = states.setdefault(component, {"scenario_ids": [], "values": {}})
        s["scenario_ids"].append(sid)
        try:
            s["values"][ct] = float(calc.loc[sid, "new_value"])
        except (TypeError, ValueError):
            s["values"][ct] = None
    return states
