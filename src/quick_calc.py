"""
quick_calc.py - simple hand calculations to sanity-check the simulation results.

A detailed simulation (DesignBuilder / EnergyPlus) models hour-by-hour physics.
These are the back-of-the-envelope versions an engineer would do on paper:
steady-state heat loss with degree-days, lighting watts x hours, and so on.
If a hand calc and a simulation disagree a lot, it is worth finding out why
(interactions, cooling effects, schedules, solar gains...). They are NOT
expected to match exactly.

Inputs come from:
  data/model_inputs.csv        - the building (geometry, R-values, boiler efficiency...)
  data/upgrade_parameters.csv  - what each upgrade changes (new R-value, new LPD...)
  the baseline row of the simulation results (baseline gas and electricity use)

Units: Btu, kBtu (1,000 Btu), therm (100,000 Btu), kWh (3,412 Btu).
"""
import math

import pandas as pd

import config

BTU_PER_THERM = 100_000
KBTU_PER_KWH = 3.412


def model_value(inputs, key, tool=None):
    """Look up one model input (e.g. 'wall_r') for a tool. Percent values stay as entered."""
    tool = tool or config.PRIMARY_SIM_TOOL
    row = inputs[inputs["key"] == key]
    if row.empty or tool not in row.columns:
        raise KeyError(f"model_inputs.csv has no value for '{key}' ({tool})")
    value = row.iloc[0][tool]
    try:
        return float(value)
    except (TypeError, ValueError):
        return value


def geometry(inputs, tool=None):
    """Derive areas from floor area, floors, height, aspect ratio and window-to-wall ratio."""
    v = lambda k: model_value(inputs, k, tool)  # noqa: E731 - short helper
    footprint = v("gross_floor_area") / v("floors")
    width = math.sqrt(footprint / v("aspect_ratio"))
    length = width * v("aspect_ratio")
    perimeter = 2 * (length + width)
    wall_gross = perimeter * v("floors") * v("floor_to_floor_ft")
    window = wall_gross * v("wwr") / 100
    return {"footprint_sf": footprint, "roof_sf": footprint, "perimeter_ft": perimeter,
            "wall_gross_sf": wall_gross, "window_sf": window, "opaque_wall_sf": wall_gross - window}


def calculate(scenario_id, calc_type, new_value, inputs, baseline, tool=None):
    """
    Hand-calculate one upgrade.

    baseline: dict with the simulation baseline's electricity_kWh and gas_therms.
    Returns dict: elec_kwh_saved, gas_therms_saved, percent_savings, method (text with the numbers).
    """
    v = lambda k: model_value(inputs, k, tool)  # noqa: E731
    g = geometry(inputs, tool)
    hdd = v("hdd65")
    eta = v("boiler_eff") / 100
    base_kbtu = baseline["electricity_kWh"] * KBTU_PER_KWH + baseline["gas_therms"] * BTU_PER_THERM / 1000
    heating_therms = baseline["gas_therms"] * v("heating_gas_fraction") / 100
    occ_fraction = v("occupied_hours_week") / 168
    oa_cfm = v("oa_cfm_per_sf") * v("gross_floor_area")
    elec, gas = 0.0, 0.0  # savings (positive = saved)

    def conduction(u_old, u_new, area, label):
        # Q = dU x A x HDD x 24 h/day, divided by boiler efficiency to get fuel
        btu = (u_old - u_new) * area * hdd * 24 / eta
        text = (f"{label}: dU = {u_old:.3f} - {u_new:.3f} = {u_old - u_new:.3f} Btu/h-ft2-F; "
                f"area = {area:,.0f} ft2; fuel saved = dU x A x {hdd:,.0f} HDD x 24 / {eta:.2f} "
                f"= {btu / BTU_PER_THERM:,.0f} therms. Heating only (cooling effect ignored).")
        return btu / BTU_PER_THERM, text

    if calc_type == "wall_r":
        gas, text = conduction(1 / v("wall_r"), 1 / new_value, g["opaque_wall_sf"], "Opaque walls")
    elif calc_type == "roof_r":
        gas, text = conduction(1 / v("roof_r"), 1 / new_value, g["roof_sf"], "Roof")
    elif calc_type == "window_u":
        gas, text = conduction(v("window_u"), new_value, g["window_sf"], "Windows")
        text += " Solar gain change (SHGC) ignored."
    elif calc_type == "lpd":
        elec = (v("lpd") - new_value) * v("gross_floor_area") * v("lighting_hours_year") / 1000
        text = (f"Lighting: ({v('lpd')} - {new_value}) W/sf x {v('gross_floor_area'):,.0f} sf x "
                f"{v('lighting_hours_year'):,.0f} h / 1000 = {elec:,.0f} kWh. "
                "Cooling savings and heating penalty from less lighting heat are ignored.")
    elif calc_type == "daylight":
        frac = v("perimeter_zone_fraction") / 100
        elec = v("lpd") * v("gross_floor_area") * frac * new_value / 100 * v("lighting_hours_year") / 1000
        text = (f"Daylighting: {v('lpd')} W/sf x {v('gross_floor_area'):,.0f} sf x {frac:.0%} perimeter x "
                f"{new_value:.0f}% saved x {v('lighting_hours_year'):,.0f} h / 1000 = {elec:,.0f} kWh.")
    elif calc_type == "heat_pump":
        delivered_kbtu = heating_therms * eta * BTU_PER_THERM / 1000
        hp_kwh = delivered_kbtu / new_value / KBTU_PER_KWH
        gas, elec = heating_therms, -hp_kwh  # gas saved, electricity ADDED (negative saving)
        text = (f"Heat pump: space-heating gas = {heating_therms:,.0f} therms; heat delivered = x {eta:.2f} "
                f"= {delivered_kbtu:,.0f} kBtu; heat-pump electricity = / COP {new_value} = {hp_kwh:,.0f} kWh "
                "added. Net = gas saved minus electricity added (site energy).")
    elif calc_type == "boiler_eff":
        gas = heating_therms * (1 - eta / (new_value / 100))
        text = (f"Boiler: {heating_therms:,.0f} therms x (1 - {eta:.2f} / {new_value / 100:.2f}) "
                f"= {gas:,.0f} therms.")
    elif calc_type in ("erv", "dcv"):
        # Sensible heating load of outdoor air: 1.08 x cfm x HDD x 24 x occupied fraction
        oa_btu = 1.08 * oa_cfm * hdd * 24 * occ_fraction
        factor = new_value / 100
        gas = oa_btu * factor / eta / BTU_PER_THERM
        what = "heat recovery effectiveness" if calc_type == "erv" else "outdoor-air reduction"
        text = (f"Outdoor air heating load = 1.08 x {oa_cfm:,.0f} cfm x {hdd:,.0f} HDD x 24 x "
                f"{occ_fraction:.2f} occupied = {oa_btu / 1e6:,.0f} MBtu; x {factor:.0%} {what} / {eta:.2f} "
                f"= {gas:,.0f} therms. Fan energy and cooling ignored.")
    elif calc_type == "setback":
        unocc_hours_day = (168 - v("occupied_hours_week")) / 7
        fraction = new_value * 0.01 * unocc_hours_day / 8
        gas = heating_therms * fraction
        text = (f"Setback rule of thumb: ~1% heating saved per F of setback per 8 hours. "
                f"{new_value:.0f} F x 1% x {unocc_hours_day:.1f} unoccupied h/day / 8 = {fraction:.1%} of "
                f"{heating_therms:,.0f} heating therms = {gas:,.0f} therms.")
    else:
        return {"scenario_id": scenario_id, "elec_kwh_saved": None, "gas_therms_saved": None,
                "percent_savings": None, "method": "No simple hand calculation for this upgrade."}

    saved_kbtu = elec * KBTU_PER_KWH + gas * BTU_PER_THERM / 1000
    return {"scenario_id": scenario_id, "elec_kwh_saved": round(elec), "gas_therms_saved": round(gas),
            "percent_savings": round(saved_kbtu / base_kbtu * 100, 1), "method": text}


def calculate_all(params, inputs, baseline, tool=None):
    """Run the hand calc for every row of upgrade_parameters.csv. Returns a DataFrame."""
    if params.empty or inputs.empty or baseline is None:
        return pd.DataFrame()
    rows = []
    for _, p in params.iterrows():
        try:
            value = float(p["new_value"]) if pd.notna(p["new_value"]) and p["new_value"] != "" else None
            rows.append(calculate(p["scenario_id"], p["calc_type"], value, inputs, baseline, tool))
        except (KeyError, ValueError, ZeroDivisionError) as err:
            rows.append({"scenario_id": p["scenario_id"], "elec_kwh_saved": None, "gas_therms_saved": None,
                         "percent_savings": None, "method": f"Could not calculate: {err}"})
    return pd.DataFrame(rows)
