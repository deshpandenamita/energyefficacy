"""
archetypes.py - step 1: sort every Boston office into a typical office type.

A type = size (small / medium / large) x age group (pre-1980 / 1980-2003 / 2004+).
Each office also gets its main heating fuel (gas, district steam, oil, or all-electric),
which is handled later when simulated heat is turned into fuel.

Input : the cleaned BERDO offices (same cleaning as the dashboard) + raw fuel columns
Output: data/building_archetypes.csv, data/emission_factors.csv
Run   : .venv\\Scripts\\python energyplus\\archetypes.py
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # project folder, for config/src
import warnings
warnings.filterwarnings("ignore", message=".*No runtime found.*")  # streamlit cache outside the app

import config  # noqa: E402
from src.data_loader import load_berdo  # noqa: E402
from energyplus import settings as S  # noqa: E402

RAW_FUEL_COLUMNS = {
    "elec_kwh": ["Electricity Usage (kWh)"],
    "gas_kbtu": ["Natural Gas Usage (kBtu)"],
    "steam_kbtu": ["District Steam Usage (kBtu)", "District Hot Water Usage (kBtu)"],
    "chilled_kbtu": ["District Chilled Water Usage (kBtu)"],
    "oil_kbtu": ["Fuel Oil 1 Usage (kBtu)", "Fuel Oil 2 Usage (kBtu)", "Fuel Oil 4 Usage (kBtu)",
                 "Fuel Oil 5 and 6 Usage (kBtu)", "Propane Usage (kBtu)", "Diesel Usage (kBtu)",
                 "Kerosene Usage (kBtu)"],
}
RAW_EMISSION_COLUMNS = {
    "elec": ("Electricity Usage (kWh)", "Electricity Emissions (kgCO2e)"),
    "gas": ("Natural Gas Usage (kBtu)", "Natural Gas Emissions (kgCO2e)"),
    "steam": ("District Steam Usage (kBtu)", "District Steam Emissions (kgCO2e)"),
    "oil": ("Fuel Oil 2 Usage (kBtu)", "Fuel Oil 2 Emissions (kgCO2e)"),
    "chilled": ("District Chilled Water Usage (kBtu)", "District Chilled Water Emissions (kgCO2e)"),
}


def _num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "", regex=False), errors="coerce")


def read_raw():
    raw = pd.read_csv(config.BERDO_FILE, low_memory=False)
    raw["building_id"] = raw["BERDO ID"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    return raw


def emission_factors(raw):
    """kg CO2e per unit, implied by BERDO's own reported usage and emissions (all buildings)."""
    rows = []
    for fuel, (use_col, em_col) in RAW_EMISSION_COLUMNS.items():
        use, em = _num(raw[use_col]), _num(raw[em_col])
        ok = (use > 0) & (em > 0)
        unit = "kWh" if fuel == "elec" else "kBtu"
        rows.append({"fuel": fuel, "unit": unit, "kg_co2e_per_unit": em[ok].sum() / use[ok].sum(),
                     "buildings_used": int(ok.sum())})
    return pd.DataFrame(rows)


def size_class(gfa):
    for name, lo, hi in S.SIZE_CLASSES:
        if lo <= gfa < hi:
            return name
    return "large"


def vintage_of(year, vintages):
    if pd.isna(year):
        return S.DEFAULT_VINTAGE
    for v in vintages.itertuples():
        if v.year_min <= year <= v.year_max:
            return v.vintage
    return S.DEFAULT_VINTAGE


def heating_fuel(row):
    fuels = {"gas": row.gas_kbtu, "steam": row.steam_kbtu, "oil": row.oil_kbtu}
    fuel_total = sum(fuels.values())
    total = fuel_total + row.elec_kwh * S.KBTU_PER_KWH
    if total <= 0:
        return "unknown"
    if fuel_total / total < S.ELECTRIC_ONLY_MAX_FUEL_SHARE:
        return "electric"
    return max(fuels, key=fuels.get)


def build():
    offices, _ = load_berdo()
    raw = read_raw()
    fuel = raw[["building_id"]].copy()
    for name, cols in RAW_FUEL_COLUMNS.items():
        fuel[name] = sum(_num(raw[c]).fillna(0) for c in cols)
    fuel = fuel.drop_duplicates("building_id")

    # the loader already maps electricity/gas; take every fuel from the raw columns instead
    offices = offices.drop(columns=[c for c in RAW_FUEL_COLUMNS if c in offices.columns])
    df = offices.merge(fuel, on="building_id", how="left")
    for c in RAW_FUEL_COLUMNS:
        df[c] = df[c].fillna(0)
    vintages = pd.read_csv(S.VINTAGES_FILE)
    df["size_class"] = df["gross_floor_area"].apply(size_class)
    df["vintage"] = df["year_built"].apply(lambda y: vintage_of(y, vintages))
    df["vintage_assumed"] = df["year_built"].isna()
    df["heating_fuel"] = df.apply(heating_fuel, axis=1)
    df["archetype"] = df["size_class"] + "_" + df["vintage"]
    # District chilled water can't be represented by these models yet: flag those buildings
    df["has_district_cooling"] = df["chilled_kbtu"] > 0

    keep = ["building_id", "building_name", "address", "gross_floor_area", "year_built", "site_eui",
            "energy_star_score", "elec_kwh", "gas_kbtu", "steam_kbtu", "oil_kbtu", "chilled_kbtu",
            "size_class", "vintage", "vintage_assumed", "heating_fuel", "archetype", "has_district_cooling"]
    keep = [c for c in keep if c in df.columns]
    return df[keep], emission_factors(raw)


if __name__ == "__main__":
    types, factors = build()
    types.to_csv(S.BUILDING_TYPES_FILE, index=False)
    factors.to_csv(S.EMISSION_FACTORS_FILE, index=False)
    print(f"{len(types)} offices -> {S.BUILDING_TYPES_FILE.name}")
    print(types.groupby(["size_class", "vintage"]).size().unstack(fill_value=0))
    print(types["heating_fuel"].value_counts())
    print(f"District cooling: {int(types['has_district_cooling'].sum())}; age assumed: {int(types['vintage_assumed'].sum())}")
    print(factors.to_string(index=False))
