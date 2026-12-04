"""
run_models.py - step 3: run every model in EnergyPlus and collect the results.

For each model it reads EnergyPlus's results database (eplusout.sql) and records,
per square foot of floor area:
  - electricity by end use (lights, plug loads, fans, cooling, ...)
  - gas used for heating and for hot water
  - heat actually delivered to the rooms (needed to swap in other heating systems later)
  - how much electricity an air-source heat pump would need for that heat, hour by hour,
    using the hourly outdoor temperature (heat pumps work less well when it is cold)

Output: data/archetype_results.csv
Run   : .venv\\Scripts\\python energyplus\\run_models.py   (add --force to re-run everything)
"""
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from energyplus import settings as S  # noqa: E402

END_USE_METERS = {
    "lights_kwh": "InteriorLights:Electricity",
    "exterior_lights_kwh": "ExteriorLights:Electricity",
    "plug_loads_kwh": "InteriorEquipment:Electricity",
    "fans_kwh": "Fans:Electricity",
    "cooling_kwh": "Cooling:Electricity",
    "pumps_kwh": "Pumps:Electricity",
    "heat_rejection_kwh": "HeatRejection:Electricity",
}


def heat_pump_cop(temp_c):
    """Seasonal behaviour of a cold-climate air-source heat pump (see settings.py)."""
    cop = np.clip(S.HP_COP_AT_0C + S.HP_COP_SLOPE * temp_c, S.HP_COP_MIN, S.HP_COP_MAX)
    return np.where(temp_c < S.HP_CUTOFF_C, 1.0, cop)


def run_one(case, force=False):
    model = S.MODELS_DIR / f"{case}.epJSON"
    out = S.RUNS_DIR / case
    sql = out / "eplusout.sql"
    if not force and sql.exists() and sql.stat().st_mtime > model.stat().st_mtime:
        return case, "cached"
    out.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([str(S.ENERGYPLUS_EXE), "-d", str(out), "-w", str(S.WEATHER_FILE), str(model)],
                          capture_output=True, text=True)
    ok = proc.returncode == 0 and sql.exists()
    return case, "ok" if ok else f"FAILED (see {out / 'eplusout.err'})"


def read_results(case):
    con = sqlite3.connect(S.RUNS_DIR / case / "eplusout.sql")
    area_m2 = float(con.execute(
        "SELECT Value FROM TabularDataWithStrings WHERE ReportName='AnnualBuildingUtilityPerformanceSummary' "
        "AND TableName='Building Area' AND RowName='Total Building Area' AND ColumnName='Area'").fetchone()[0])
    # hourly values of the weather-file run period only
    q = """SELECT d.Name, r.TimeIndex, r.Value FROM ReportData r
           JOIN ReportDataDictionary d ON r.ReportDataDictionaryIndex = d.ReportDataDictionaryIndex
           JOIN Time t ON r.TimeIndex = t.TimeIndex
           JOIN EnvironmentPeriods e ON t.EnvironmentPeriodIndex = e.EnvironmentPeriodIndex
           WHERE e.EnvironmentType = 3 AND d.ReportingFrequency = 'Hourly'"""
    data = pd.read_sql_query(q, con).pivot_table(index="TimeIndex", columns="Name", values="Value", aggfunc="sum")
    con.close()

    def total(meter):  # J for meters; missing meter = 0
        return float(data[meter].sum()) if meter in data else 0.0

    sqft = area_m2 * S.SQFT_PER_M2
    kwh = lambda j: j / S.J_PER_KWH / sqft      # noqa: E731  J -> kWh per sq ft
    kbtu = lambda j: j / S.J_PER_KBTU / sqft    # noqa: E731  J -> kBtu per sq ft

    heat_j = data.get("HeatingCoils:EnergyTransfer", pd.Series(0.0, index=data.index))
    temp = data["Site Outdoor Air Drybulb Temperature"]
    hp_elec_j = float((heat_j / heat_pump_cop(temp.values)).sum())

    res = {"case": case, "floor_area_sf_model": round(sqft),
           "elec_kwh_sf": kwh(total("Electricity:Facility")),
           "gas_kbtu_sf": kbtu(total("NaturalGas:Facility")),
           "heat_delivered_kwh_sf": kwh(heat_j.sum()),
           "heat_elec_kwh_sf": kwh(total("Heating:Electricity")),
           "heat_gas_kbtu_sf": kbtu(total("Heating:NaturalGas")),
           "swh_gas_kbtu_sf": kbtu(total("WaterSystems:NaturalGas")),
           "swh_elec_kwh_sf": kwh(total("WaterSystems:Electricity")),
           "hp_elec_kwh_sf": kwh(hp_elec_j)}
    for col, meter in END_USE_METERS.items():
        res[col.replace("_kwh", "_kwh_sf")] = kwh(total(meter))
    # heat delivered by the electric reheat coils vs by the gas furnace/boiler
    res["heat_from_elec_kwh_sf"] = min(res["heat_elec_kwh_sf"], res["heat_delivered_kwh_sf"])
    res["heat_from_fuel_kwh_sf"] = res["heat_delivered_kwh_sf"] - res["heat_from_elec_kwh_sf"]
    res["elec_nonheat_kwh_sf"] = res["elec_kwh_sf"] - res["heat_elec_kwh_sf"] - res["swh_elec_kwh_sf"]
    res["swh_delivered_kwh_sf"] = (res["swh_gas_kbtu_sf"] / S.KBTU_PER_KWH * S.WATER_HEATER_EFFICIENCY
                                   + res["swh_elec_kwh_sf"])
    res["heat_pump_seasonal_cop"] = (res["heat_delivered_kwh_sf"] / res["hp_elec_kwh_sf"]
                                     if res["hp_elec_kwh_sf"] else np.nan)
    res["site_eui_model"] = res["elec_kwh_sf"] * S.KBTU_PER_KWH + res["gas_kbtu_sf"]
    return res


def run_all(force=False):
    cases = pd.read_csv(S.MODELS_DIR / "cases.csv")
    S.RUNS_DIR.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=S.PARALLEL_RUNS) as pool:
        status = dict(pool.map(lambda c: run_one(c, force), cases["case"]))
    failed = {c: s for c, s in status.items() if s.startswith("FAILED")}
    for c, s in failed.items():
        print(c, s)
    done = cases[~cases["case"].isin(failed)]
    results = pd.DataFrame([read_results(c) for c in done["case"]])
    table = done.merge(results, on="case")
    table.to_csv(S.ARCHETYPE_RESULTS_FILE, index=False)
    print(f"{len(table)} of {len(cases)} runs OK -> {S.ARCHETYPE_RESULTS_FILE.name}")
    return table


if __name__ == "__main__":
    t = run_all(force="--force" in sys.argv)
    cols = ["case", "site_eui_model", "elec_kwh_sf", "gas_kbtu_sf", "heat_delivered_kwh_sf", "heat_pump_seasonal_cop"]
    print(t[cols].round(2).to_string(index=False))
