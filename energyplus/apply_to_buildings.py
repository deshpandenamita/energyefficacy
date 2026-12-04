"""
apply_to_buildings.py - step 4: fit the simulated office types to every real Boston office.

For each office:
 1. Take the simulated results of its type (size x age), per square foot, times its floor area.
 2. Turn the simulated heat into fuel using its main heating fuel from BERDO
    (gas boiler/furnace, district steam, oil boiler, or electric resistance).
 3. Calibrate: scale the simulated electricity and fuel so that "today" matches what the
    building really reported to BERDO. The same scales are then used for every upgrade,
    so each upgrade changes the building by the percentage the simulations show.
 4. For each upgrade: electricity, fuel, energy use per sq ft and emissions per sq ft,
    compared with the BERDO limits for offices (2030, 2035, 2040...).
Emission factors are the ones implied by BERDO's own reported data (emission_factors.csv).

Output: data/citywide_results.csv (one row per office per upgrade)
        data/citywide_summary.csv (share of offices meeting each limit, per upgrade)
Run   : .venv\\Scripts\\python energyplus\\apply_to_buildings.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from energyplus import settings as S  # noqa: E402

# Order used to say "the simplest upgrade that meets the limit" (single measures first)
UPGRADE_ORDER = ["BASE", "LED", "AIR", "ROOF", "WALL", "WIN", "HP", "PKG_EFF", "PKG_ELEC"]
SINGLE_EFFICIENCY = ["WALL", "ROOF", "WIN", "AIR", "LED"]


def heating_efficiency(fuel, vintage, vintages):
    if fuel == "gas":
        return float(vintages.loc[vintages["vintage"] == vintage, "heating_efficiency"].iloc[0])
    return {"steam": S.DISTRICT_STEAM_EFFICIENCY, "oil": S.OIL_BOILER_EFFICIENCY}.get(
        fuel, S.ELECTRIC_RESISTANCE_EFFICIENCY)


def energy_for(sim, area, fuel, eff, scales, heat_pump):
    """Electricity (kWh) and fuel (kBtu) of one building for one simulated scenario."""
    f_elec, f_heat = scales
    elec = f_elec * sim["elec_nonheat_kwh_sf"] * area
    heat = f_heat * sim["heat_delivered_kwh_sf"] * area     # useful space heat, kWh
    hot_water = f_heat * sim["swh_delivered_kwh_sf"] * area
    if heat_pump:
        inv_cop = sim["hp_elec_kwh_sf"] / sim["heat_delivered_kwh_sf"] if sim["heat_delivered_kwh_sf"] else 0
        return elec + heat * inv_cop + hot_water / S.HEAT_PUMP_WATER_HEATER_COP, 0.0
    if fuel == "electric":
        return elec + heat / S.ELECTRIC_RESISTANCE_EFFICIENCY + hot_water, 0.0
    fuel_kbtu = (heat / eff + hot_water / S.WATER_HEATER_EFFICIENCY) * S.KBTU_PER_KWH
    return elec, fuel_kbtu


def calibrate(base, b, eff):
    """Scales that make the simulated 'today' match BERDO electricity and fuel."""
    lo, hi = S.CALIBRATION_CLIP
    area = b.gross_floor_area
    if b.heating_fuel == "electric":
        e_model, _ = energy_for(base, area, "electric", eff, (1, 1), False)
        s = float(np.clip(b.elec_kwh / e_model, lo, hi)) if e_model else 1.0
        return s, s, b.elec_kwh / e_model if e_model else np.nan, np.nan
    e_model, f_model = energy_for(base, area, b.heating_fuel, eff, (1, 1), False)
    fuel_real = {"gas": b.gas_kbtu, "steam": b.steam_kbtu, "oil": b.oil_kbtu}[b.heating_fuel]
    # other fuels are small; count them with the main one so total energy still matches
    fuel_real = b.gas_kbtu + b.steam_kbtu + b.oil_kbtu if fuel_real > 0 else fuel_real
    raw_e, raw_f = b.elec_kwh / e_model, fuel_real / f_model
    return float(np.clip(raw_e, lo, hi)), float(np.clip(raw_f, lo, hi)), raw_e, raw_f


def apply_all():
    types = pd.read_csv(S.BUILDING_TYPES_FILE, dtype={"building_id": str})
    sims = pd.read_csv(S.ARCHETYPE_RESULTS_FILE)
    upgrades = pd.read_csv(S.UPGRADES_FILE)
    vintages = pd.read_csv(S.VINTAGES_FILE)
    ef = pd.read_csv(S.EMISSION_FACTORS_FILE).set_index("fuel")["kg_co2e_per_unit"]
    sim_lookup = {(r.size_class, r.vintage, r.scenario): r._asdict() for r in sims.itertuples(index=False)}
    limits = S.BERDO_OFFICE_LIMITS
    good_lo, good_hi = S.CALIBRATION_GOOD_RANGE

    rows = []
    for b in types.itertuples(index=False):
        if b.heating_fuel == "unknown" or b.elec_kwh <= 0:
            continue
        eff = heating_efficiency(b.heating_fuel, b.vintage, vintages)
        base = sim_lookup[(b.size_class, b.vintage, "BASE")]
        f_e, f_h, raw_e, raw_f = calibrate(base, b, eff)
        raws = [x for x in (raw_e, raw_f) if pd.notna(x)]
        fit = "good" if all(good_lo <= x <= good_hi for x in raws) else "poor"
        uncal_e, uncal_f = energy_for(base, b.gross_floor_area, b.heating_fuel, eff, (1, 1), False)
        uncal_eui = (uncal_e * S.KBTU_PER_KWH + uncal_f) / b.gross_floor_area
        for u in upgrades.itertuples(index=False):
            hp = str(u.heat_pump).lower() == "yes"
            sim_scen = u.scenario if str(u.simulated).lower() == "yes" else ("PKG_EFF" if u.scenario == "PKG_ELEC" else "BASE")
            sim = sim_lookup[(b.size_class, b.vintage, sim_scen)]
            elec, fuel = energy_for(sim, b.gross_floor_area, b.heating_fuel, eff, (f_e, f_h), hp)
            fuel_key = b.heating_fuel if b.heating_fuel in ("gas", "steam", "oil") else "gas"
            kg = elec * ef["elec"] + fuel * ef[fuel_key]
            rows.append({"building_id": b.building_id, "address": b.address, "archetype": b.archetype,
                         "size_class": b.size_class, "vintage": b.vintage, "heating_fuel": b.heating_fuel,
                         "gross_floor_area": b.gross_floor_area, "scenario": u.scenario, "label": u.label,
                         "elec_kwh": elec, "fuel_kbtu": fuel,
                         "site_eui": (elec * S.KBTU_PER_KWH + fuel) / b.gross_floor_area,
                         "ghg_kg_sf": kg / b.gross_floor_area,
                         "calib_elec_scale": raw_e, "calib_fuel_scale": raw_f, "calibration_fit": fit,
                         "uncalibrated_model_eui": uncal_eui, "actual_eui": b.site_eui})
    res = pd.DataFrame(rows)
    base_ghg = res[res["scenario"] == "BASE"].set_index("building_id")["ghg_kg_sf"]
    res["ghg_saving_pct"] = (1 - res["ghg_kg_sf"] / res["building_id"].map(base_ghg)) * 100
    for year, limit in limits.items():
        res[f"meets_{year}"] = res["ghg_kg_sf"] <= limit + 1e-9

    # Simplest upgrade (in UPGRADE_ORDER) that meets the 2035 and the 2040 limits
    order = {s: i for i, s in enumerate(UPGRADE_ORDER)}
    for year in (2030, 2035, 2040):
        ok = res[res[f"meets_{year}"]].assign(rank=lambda d: d["scenario"].map(order))
        first = ok.sort_values("rank").drop_duplicates("building_id").set_index("building_id")["label"]
        res[f"needs_for_{year}"] = res["building_id"].map(first).fillna("More than these upgrades")
    return res


def summarize(res):
    rows = []
    n = res["building_id"].nunique()
    for scen, g in res.groupby("scenario", sort=False):
        for year, limit in S.BERDO_OFFICE_LIMITS.items():
            rows.append({"scenario": scen, "label": g["label"].iloc[0], "limit_year": year, "limit": limit,
                         "offices_meeting": int(g[f"meets_{year}"].sum()), "offices": n,
                         "share_meeting": g[f"meets_{year}"].mean(),
                         "median_ghg_kg_sf": g["ghg_kg_sf"].median()})
    # "Best single efficiency upgrade" per building (for hypothesis H1)
    single = res[res["scenario"].isin(SINGLE_EFFICIENCY)].groupby("building_id")["ghg_kg_sf"].min()
    for year, limit in S.BERDO_OFFICE_LIMITS.items():
        rows.append({"scenario": "BEST_SINGLE", "label": "Best single efficiency upgrade", "limit_year": year,
                     "limit": limit, "offices_meeting": int((single <= limit).sum()), "offices": n,
                     "share_meeting": (single <= limit).mean(), "median_ghg_kg_sf": single.median()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    res = apply_all()
    res.to_csv(S.CITYWIDE_RESULTS_FILE, index=False)
    summ = summarize(res)
    summ.to_csv(S.CITYWIDE_SUMMARY_FILE, index=False)
    base = res[res["scenario"] == "BASE"]
    print(f"{base['building_id'].nunique()} offices -> {S.CITYWIDE_RESULTS_FILE.name}")
    print("calibration fit:", base["calibration_fit"].value_counts().to_dict())
    ratio = (base["uncalibrated_model_eui"] / base["actual_eui"])
    print(f"uncalibrated model EUI / actual EUI: median {ratio.median():.2f}, middle half {ratio.quantile(.25):.2f}-{ratio.quantile(.75):.2f}")
    pivot = summ.pivot_table(index="label", columns="limit_year", values="share_meeting", sort=False)
    print((pivot[[2030, 2035, 2040]] * 100).round(0).to_string())
