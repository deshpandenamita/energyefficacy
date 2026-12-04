"""
make_sample_data.py - creates FAKE sample data so the dashboard runs before
you add your real files.

Run from the project folder:   python scripts/make_sample_data.py

WARNING: this overwrites the template/sample CSV files in /data (CBECS, targets,
simulation results, model inputs, end uses, upgrade parameters). Do not run it
after you have entered your real numbers (or back your files up first).

The real BERDO file (data/berdo.csv) comes from scripts/fetch_berdo.py and is
NOT touched, unless you run:   python scripts/make_sample_data.py --include-berdo
(which writes a fictional sample BERDO file - "Sample Office 001", etc.).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
rng = np.random.default_rng(42)  # fixed seed -> same sample data every run


# ---------------------------------------------------------------------------
# 1. berdo.csv - deliberately uses messy, real-looking BERDO column names
#    and includes bad rows (missing, zero, huge EUI) so the cleaner has work to do.
# ---------------------------------------------------------------------------
def make_berdo(n=320):
    types = rng.choice(
        ["Office", "Multifamily Housing", "Medical Office", "K-12 School", "Retail Store"],
        size=n,
        p=[0.55, 0.2, 0.08, 0.09, 0.08],
    )
    year_built = rng.integers(1880, 2021, size=n)
    gfa = np.round(np.exp(rng.normal(np.log(110_000), 0.8, size=n)), -2).clip(20_000, 1_500_000)

    # Offices: older buildings use a bit more energy; lognormal spread around ~75 kBtu/sf
    age_effect = (2020 - year_built) * 0.12
    eui = np.exp(rng.normal(np.log(68), 0.32, size=n)) + age_effect
    eui[types == "Medical Office"] *= 1.6
    eui[types == "Multifamily Housing"] *= 0.9
    eui = eui.round(1)

    df = pd.DataFrame(
        {
            "BERDO ID": [f"B{i:04d}" for i in range(1, n + 1)],
            "Property Name": [f"Sample {t.split()[0]} {i:03d}" for i, t in enumerate(types, 1)],
            "Building Address": [f"{rng.integers(1, 999)} Sample St, Boston, MA" for _ in range(n)],
            "Largest Property Type": types,
            "Year Built": year_built,
            "Reported Gross Floor Area (Sq Ft)": gfa,
            "Site EUI (Energy Use Intensity kBtu/ft2)": eui,
        }
    )
    df["Total Site Energy Usage (kBtu)"] = (df["Site EUI (Energy Use Intensity kBtu/ft2)"]
                                            * df["Reported Gross Floor Area (Sq Ft)"]).round(0)
    # Rough emissions factor: ~0.055 kg CO2e per kBtu -> metric tons
    df["Total GHG Emissions (Metric Tons CO2e)"] = (df["Total Site Energy Usage (kBtu)"] * 0.000055).round(1)

    # Inject problems that real data has
    bad = rng.choice(n, size=24, replace=False)
    df.loc[bad[:8], "Site EUI (Energy Use Intensity kBtu/ft2)"] = np.nan    # missing
    df.loc[bad[8:13], "Site EUI (Energy Use Intensity kBtu/ft2)"] = 0       # zero
    df.loc[bad[13:17], "Site EUI (Energy Use Intensity kBtu/ft2)"] = 2400   # absurdly high
    df.loc[bad[17:20], "Reported Gross Floor Area (Sq Ft)"] = np.nan        # missing area
    df.loc[bad[20:], "Year Built"] = np.nan                                 # missing year (kept)
    # Real BERDO exports often store numbers as text with commas
    df["Reported Gross Floor Area (Sq Ft)"] = df["Reported Gross Floor Area (Sq Ft)"].map(
        lambda v: "Not Available" if pd.isna(v) else f"{v:,.0f}"
    )
    df.to_csv(DATA_DIR / "berdo.csv", index=False)
    print(f"berdo.csv: {len(df)} rows")


# ---------------------------------------------------------------------------
# 2. cbecs_benchmarks.csv - TEMPLATE with PLACEHOLDER values.
#    Blank min/max = "any". The app uses the most specific matching row.
# ---------------------------------------------------------------------------
def make_cbecs():
    rows = [
        # label, year_min, year_max, size_label, sqft_min, sqft_max, eui
        ("All offices", "", "", "All sizes", "", "", 80.0),
        ("Before 1960", "", 1959, "All sizes", "", "", 85.0),
        ("1960-1979", 1960, 1979, "All sizes", "", "", 88.0),
        ("1980-1999", 1980, 1999, "All sizes", "", "", 82.0),
        ("2000 or later", 2000, "", "All sizes", "", "", 72.0),
        ("All ages", "", "", "Under 50,000 sf", "", 49_999, 70.0),
        ("All ages", "", "", "50,000-200,000 sf", 50_000, 199_999, 80.0),
        ("All ages", "", "", "200,000-500,000 sf", 200_000, 499_999, 88.0),
        ("All ages", "", "", "Over 500,000 sf", 500_000, "", 95.0),
    ]
    df = pd.DataFrame(rows, columns=["age_range", "year_built_min", "year_built_max",
                                     "size_range", "sqft_min", "sqft_max", "median_site_eui"])
    df["source"] = "PLACEHOLDER - replace with EIA CBECS 2018 office value"
    df.to_csv(DATA_DIR / "cbecs_benchmarks.csv", index=False)
    print(f"cbecs_benchmarks.csv: {len(df)} rows (placeholders)")


# ---------------------------------------------------------------------------
# 3. targets.csv - TEMPLATE with PLACEHOLDER values from ENERGY STAR Target Finder.
# ---------------------------------------------------------------------------
def make_targets():
    df = pd.DataFrame(
        [
            ("median", "National median (score 50)", 50, 75.0),
            ("score_75", "ENERGY STAR score 75 target", 75, 55.0),
        ],
        columns=["target_id", "label", "energy_star_score", "site_eui"],
    )
    df["source"] = "PLACEHOLDER - replace with ENERGY STAR Target Finder result"
    df.to_csv(DATA_DIR / "targets.csv", index=False)
    print(f"targets.csv: {len(df)} rows (placeholders)")


# ---------------------------------------------------------------------------
# 4. simulation_results.csv - SAMPLE parametric results for one representative
#    100,000 sf office. Numbers are realistic in size but invented.
# ---------------------------------------------------------------------------
def make_simulations():
    gfa = 100_000
    # (scenario_id, category, description, electricity change %, gas change %)
    # negative = savings, positive = increase
    scenarios = [
        ("BASE", "baseline", "Baseline: 1980s office, code-minimum systems", 0, 0),
        ("ENV-1", "envelope", "Add R-20 continuous wall insulation", -1, -14),
        ("ENV-2", "envelope", "Upgrade roof insulation to R-40", -1, -6),
        ("WIN-1", "windows", "Triple-pane low-e windows (U-0.20)", -3, -16),
        ("WIN-2", "windows", "Double-pane low-e windows (U-0.30)", -2, -9),
        ("HVAC-1", "HVAC", "Replace boiler + chiller with air-source heat pumps", 14, -92),
        ("HVAC-2", "HVAC", "Condensing boiler (95% efficient)", 0, -14),
        ("LTG-1", "lighting", "LED retrofit to 0.6 W/sf", -18, 4),
        ("LTG-2", "lighting", "Daylight dimming in perimeter zones", -7, 1),
        ("VEN-1", "ventilation", "Energy recovery ventilator (70% effective)", 1, -20),
        ("VEN-2", "ventilation", "Demand-controlled ventilation (CO2 sensors)", -4, -12),
        ("CTL-1", "controls", "Night and weekend temperature setbacks", -5, -11),
        ("CTL-2", "controls", "Building automation optimization", -8, -6),
    ]
    baselines = {"DesignBuilder": (1_370_000, 38_250)}  # all runs are DesignBuilder

    rows = []
    for tool, (base_kwh, base_therms) in baselines.items():
        base_kbtu = base_kwh * 3.412 + base_therms * 100
        for sid, cat, desc, d_elec, d_gas in scenarios:
            kwh = base_kwh * (1 + d_elec / 100)
            therms = base_therms * (1 + d_gas / 100)
            kbtu = kwh * 3.412 + therms * 100
            rows.append({
                "scenario_id": sid,
                "upgrade_category": cat,
                "upgrade_description": desc,
                "tool": tool,
                "site_EUI": round(kbtu / gfa, 1),
                "electricity_kWh": round(kwh, -2),
                "gas_therms": round(therms, -1),
                "percent_savings_vs_baseline": round((1 - kbtu / base_kbtu) * 100, 1),
            })
    df = pd.DataFrame(rows)
    df.to_csv(DATA_DIR / "simulation_results.csv", index=False)
    print(f"simulation_results.csv: {len(df)} rows (sample)")
    return df


# ---------------------------------------------------------------------------
# 5. model_inputs.csv - the inputs of the DesignBuilder building model.
#    `key` is the name the quick hand calculations look up (don't rename keys).
# ---------------------------------------------------------------------------
def make_model_inputs():
    rows = [
        # key, category, parameter, unit, DesignBuilder value, (unused old value)
        ("engine", "Model", "Simulation engine", "", "EnergyPlus (DesignBuilder)", ""),
        ("weather", "Site", "Weather file", "", "Boston Logan TMY3", "Boston Logan TMY3"),
        ("hdd65", "Site", "Heating degree days (base 65 F)", "F-day", 5600, 5600),
        ("gross_floor_area", "Geometry", "Gross floor area", "sf", 100000, 100000),
        ("floors", "Geometry", "Number of floors", "", 5, 5),
        ("floor_to_floor_ft", "Geometry", "Floor-to-floor height", "ft", 13, 13),
        ("aspect_ratio", "Geometry", "Footprint aspect ratio (length / width)", "", 1.5, 1.5),
        ("perimeter_zone_fraction", "Geometry", "Floor area in perimeter zones", "%", 40, 40),
        ("wwr", "Envelope", "Window-to-wall ratio", "%", 40, 40),
        ("wall_r", "Envelope", "Wall assembly R-value", "h-ft2-F/Btu", 11, 11),
        ("roof_r", "Envelope", "Roof R-value", "h-ft2-F/Btu", 15, 15),
        ("window_u", "Envelope", "Window U-factor", "Btu/h-ft2-F", 0.55, 0.55),
        ("window_shgc", "Envelope", "Window SHGC", "", 0.40, 0.40),
        ("infiltration_ach", "Envelope", "Infiltration", "ACH", 0.4, 0.4),
        ("lpd", "Internal loads", "Lighting power density", "W/sf", 1.0, 1.0),
        ("epd", "Internal loads", "Plug load density", "W/sf", 0.75, 0.75),
        ("sf_per_person", "Internal loads", "Occupant density", "sf/person", 200, 200),
        ("hvac_system", "HVAC", "System type", "", "VAV with hot-water reheat", "PVAVS with HW reheat"),
        ("boiler_eff", "HVAC", "Boiler efficiency", "%", 80, 80),
        ("chiller_cop", "HVAC", "Chiller COP", "", 5.0, 5.0),
        ("oa_cfm_per_sf", "HVAC", "Outdoor air rate", "cfm/sf", 0.15, 0.15),
        ("heating_setpoint_f", "HVAC", "Heating setpoint (occupied)", "F", 70, 70),
        ("cooling_setpoint_f", "HVAC", "Cooling setpoint (occupied)", "F", 75, 75),
        ("occupied_hours_week", "Schedules", "Occupied hours per week", "h", 60, 60),
        ("lighting_hours_year", "Schedules", "Full-load lighting hours per year", "h", 3120, 3120),
        ("heating_gas_fraction", "Calc assumption", "Share of gas used for space heating", "%", 90, 90),
    ]
    # rows keep a second value from an older two-tool version; only the DesignBuilder value is saved
    df = pd.DataFrame(rows, columns=["key", "category", "parameter", "unit", "DesignBuilder", "_old"]).drop(columns="_old")
    df["notes"] = "SAMPLE - replace with your model's inputs"
    df.to_csv(DATA_DIR / "model_inputs.csv", index=False)
    print(f"model_inputs.csv: {len(df)} rows (sample)")


# ---------------------------------------------------------------------------
# 6. upgrade_parameters.csv - what each upgrade changes, for the quick hand calcs.
#    calc_type options: wall_r, roof_r, window_u, lpd, daylight, heat_pump,
#    boiler_eff, erv, dcv, setback, none
# ---------------------------------------------------------------------------
def make_upgrade_params():
    rows = [
        ("ENV-1", "wall_r", 31, "h-ft2-F/Btu", "Existing R-11 + R-20 continuous insulation"),
        ("ENV-2", "roof_r", 40, "h-ft2-F/Btu", "New roof R-value"),
        ("WIN-1", "window_u", 0.20, "Btu/h-ft2-F", "New window U-factor"),
        ("WIN-2", "window_u", 0.30, "Btu/h-ft2-F", "New window U-factor"),
        ("HVAC-1", "heat_pump", 2.5, "seasonal COP", "Heat pump seasonal heating COP"),
        ("HVAC-2", "boiler_eff", 95, "%", "New boiler efficiency"),
        ("LTG-1", "lpd", 0.6, "W/sf", "New lighting power density"),
        ("LTG-2", "daylight", 30, "% of perimeter lighting", "Lighting energy saved in perimeter zones"),
        ("VEN-1", "erv", 70, "% effectiveness", "Heat recovery effectiveness"),
        ("VEN-2", "dcv", 30, "% OA reduction", "Average outdoor-air reduction from CO2 control"),
        ("CTL-1", "setback", 10, "F", "Heating setback during unoccupied hours"),
        ("CTL-2", "none", "", "", "No simple hand calculation - controls tuning depends on the building"),
    ]
    df = pd.DataFrame(rows, columns=["scenario_id", "calc_type", "new_value", "unit", "notes"])
    df.to_csv(DATA_DIR / "upgrade_parameters.csv", index=False)
    print(f"upgrade_parameters.csv: {len(df)} rows (sample)")


# ---------------------------------------------------------------------------
# 7. simulation_end_uses.csv - end-use breakdown for every run.
#    Built from a baseline split; each scenario's change is assigned to the
#    end use it mainly affects, so the totals match simulation_results.csv.
# ---------------------------------------------------------------------------
def make_end_uses(sims):
    elec_split = {
        "DesignBuilder": {"Lighting": 0.25, "Equipment": 0.30, "Cooling": 0.18, "Fans": 0.20, "Pumps": 0.07},
    }
    gas_split = {"Heating": 0.90, "Hot water": 0.10}
    # end use that absorbs each category's electricity change
    elec_target = {"lighting": "Lighting", "HVAC": "Heating", "ventilation": "Fans",
                   "controls": "Fans", "envelope": "Cooling", "windows": "Cooling"}
    rows = []
    for tool, group in sims.groupby("tool"):
        base = group[group["upgrade_category"] == "baseline"].iloc[0]
        for _, run in group.iterrows():
            elec = {k: v * base["electricity_kWh"] * 3.412 for k, v in elec_split[tool].items()}
            elec["Heating"] = 0.0
            d_elec = (run["electricity_kWh"] - base["electricity_kWh"]) * 3.412
            target = elec_target.get(run["upgrade_category"], "Cooling")
            if target == "Heating" and d_elec < 0:
                target = "Cooling"
            elec[target] = max(elec[target] + d_elec, 0)
            gas = {k: v * base["gas_therms"] * 100 for k, v in gas_split.items()}
            gas["Heating"] = max(gas["Heating"] + (run["gas_therms"] - base["gas_therms"]) * 100, 0)
            for end_use, kbtu in elec.items():
                if kbtu > 0:
                    rows.append((run["scenario_id"], tool, end_use, "Electricity", round(kbtu)))
            for end_use, kbtu in gas.items():
                rows.append((run["scenario_id"], tool, end_use, "Natural gas", round(kbtu)))
    df = pd.DataFrame(rows, columns=["scenario_id", "tool", "end_use", "fuel", "energy_kbtu"])
    df.to_csv(DATA_DIR / "simulation_end_uses.csv", index=False)
    print(f"simulation_end_uses.csv: {len(df)} rows (sample)")


if __name__ == "__main__":
    if "--include-berdo" in sys.argv:
        make_berdo()
    make_cbecs()
    make_targets()
    sim_df = make_simulations()
    make_model_inputs()
    make_upgrade_params()
    make_end_uses(sim_df)
