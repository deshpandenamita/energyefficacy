"""
data_loader.py - reads the four CSV files and cleans them.

The hard part is BERDO: column names change between years
(e.g. "Site EUI (kBtu/sf)" vs "Site EUI (Energy Use Intensity kBtu/ft2)").
Instead of hard-coding one spelling, we look at each column name and match it
against keyword rules to find the column we need.

Main functions (used by the pages):
    load_berdo()        -> (clean office DataFrame, cleaning report dict)
    load_cbecs()        -> CBECS benchmark DataFrame
    load_targets()      -> ENERGY STAR target DataFrame
    load_simulations()  -> simulation results DataFrame
"""
import re

import pandas as pd
import streamlit as st

import config

# ---------------------------------------------------------------------------
# Column-matching rules for BERDO
# ---------------------------------------------------------------------------
# For each standard name: a list of rules. A rule is a list of words that must
# ALL appear in the (lower-cased) column name. Rules are tried in order, so put
# the most specific first. "exclude" words rule a column out (e.g. we don't want
# "Weather Normalized Site EUI" when looking for plain site EUI).
COLUMN_RULES = {
    "building_id": {"rules": [["berdo", "id"], ["building", "id"], ["property", "id"], ["id"]],
                    "exclude": ["tax", "parcel", "portfolio manager", "espm"]},
    "building_name": {"rules": [["property", "name"], ["building", "name"], ["name"]],
                      "exclude": ["owner", "contact"]},
    "address": {"rules": [["building", "address"], ["address"], ["street"]],
                "exclude": ["email", "owner", "city", "zip", "parcel"]},
    "parcel_address": {"rules": [["parcel", "address"]],
                       "exclude": ["city", "zip"]},
    "property_type": {"rules": [["largest", "property", "type"], ["primary", "property", "type"],
                                ["property", "type"], ["property", "use"], ["building", "type"]],
                      "exclude": ["second", "third", "gfa", "area"]},
    "year_built": {"rules": [["year", "built"], ["year", "construct"]],
                   "exclude": []},
    "gross_floor_area": {"rules": [["gross", "floor", "area"], ["gross", "area"], ["floor", "area"], ["gfa"]],
                         "exclude": ["parking", "largest", "second", "third"]},
    "site_eui": {"rules": [["site", "eui"], ["site", "energy", "use", "intensity"]],
                 "exclude": ["weather", "normalized", "source", "%", "percent", "change"]},
    "total_energy_kbtu": {"rules": [["total", "site", "energy"], ["site", "energy", "use"],
                                    ["total", "energy"]],
                          "exclude": ["intensity", "eui", "weather", "normalized", "source"]},
    "ghg_emissions": {"rules": [["total", "ghg"], ["ghg", "emissions"], ["ghg"], ["co2"]],
                      "exclude": ["intensity", "per", "/"]},
    "energy_star_score": {"rules": [["energy", "star", "score"]], "exclude": []},
    "electricity_kwh": {"rules": [["electricity", "usage"], ["electricity", "kwh"]],
                        "exclude": ["renewable", "emissions"]},
    "gas_kbtu": {"rules": [["natural", "gas", "usage"]], "exclude": ["emissions"]},
    "year_built_source": {"rules": [["year", "built", "source"]], "exclude": []},
    "zip_code": {"rules": [["building", "zip"], ["zip"]], "exclude": ["parcel"]},
}

# Columns the dashboard cannot work without. (Site EUI can be calculated from
# total energy / floor area if the file has no EUI column.)
REQUIRED = ["building_id", "property_type", "gross_floor_area"]
NUMERIC = ["year_built", "gross_floor_area", "site_eui", "total_energy_kbtu", "ghg_emissions",
           "energy_star_score", "electricity_kwh", "gas_kbtu"]
# If the reported EUI differs from total energy / floor area by more than this
# fraction, the reported value is treated as an error and replaced.
EUI_MISMATCH_TOLERANCE = 0.10


def _normalize(name):
    """Lower-case a column name and turn underscores/dots into spaces."""
    return re.sub(r"[_.\s]+", " ", str(name).lower()).strip()


def map_columns(columns):
    """
    Decide which original column becomes each standard column.

    Returns a dict like {"site_eui": "Site EUI (kBtu/sf)", ...}.
    Standard names with no matching column are simply left out.
    """
    mapping = {}
    used = set()
    for std_name, spec in COLUMN_RULES.items():
        # 1. A manual override in config.py always wins
        if std_name in config.COLUMN_OVERRIDES:
            mapping[std_name] = config.COLUMN_OVERRIDES[std_name]
            used.add(config.COLUMN_OVERRIDES[std_name])
            continue
        # "year built source" must not be grabbed by the "year built" rule
        if std_name == "year_built":
            columns_here = [c for c in columns if "source" not in _normalize(c)]
        else:
            columns_here = columns
        # 2. Otherwise try each keyword rule in order
        for rule in spec["rules"]:
            match = next(
                (col for col in columns_here
                 if col not in used
                 and all(word in _normalize(col) for word in rule)
                 and not any(bad in _normalize(col) for bad in spec["exclude"])),
                None,
            )
            if match:
                mapping[std_name] = match
                used.add(match)
                break
    return mapping


def _to_number(series):
    """Convert text like '12,345' or 'Not Available' to numbers (or NaN)."""
    cleaned = series.astype(str).str.replace(",", "", regex=False).str.strip()
    return pd.to_numeric(cleaned, errors="coerce")


@st.cache_data  # Streamlit remembers the result so the CSV isn't re-read on every click
def load_berdo(path=config.BERDO_FILE):
    """
    Load BERDO, map columns, keep offices, remove bad rows.

    Returns:
        df     - cleaned office buildings with standard column names
        report - dict describing what happened (shown on the Home page)
    """
    raw = pd.read_csv(path, low_memory=False)
    mapping = map_columns(list(raw.columns))

    missing = [c for c in REQUIRED if c not in mapping]
    if missing:
        raise ValueError(
            f"Could not find these required columns in {path.name}: {missing}. "
            f"Columns in the file: {list(raw.columns)}. "
            "Add them to COLUMN_OVERRIDES in config.py."
        )

    # Keep only the mapped columns and rename them to standard names
    df = raw[list(mapping.values())].rename(columns={v: k for k, v in mapping.items()})
    for col in NUMERIC:
        if col in df.columns:
            df[col] = _to_number(df[col])
    df["building_id"] = df["building_id"].astype(str).str.replace(r"\.0$", "", regex=True)
    if "zip_code" in df.columns:
        # Zip codes lose their leading zero when read as numbers (02108 -> 2108): put it back
        df["zip_code"] = (df["zip_code"].astype(str).str.replace(r"\.0$", "", regex=True)
                          .str.extract(r"(\d{3,5})")[0].str.zfill(5))

    # Address: use the building address, or the parcel address when it is blank
    if "address" not in df.columns:
        df["address"] = df.get("parcel_address")
    elif "parcel_address" in df.columns:
        df["address"] = df["address"].fillna(df["parcel_address"])
    if "address" in df.columns:
        df["address"] = df["address"].astype("string").str.replace(r"\s+", " ", regex=True).str.strip()

    # Name: BERDO publishes no building names, so use the address (or the ID)
    if "building_name" not in df.columns:
        df["building_name"] = df["address"].fillna(df["building_id"]) if "address" in df.columns else df["building_id"]

    # Units: newer BERDO files report emissions in kg CO2e. Convert to metric tons.
    notes = []
    ghg_col = mapping.get("ghg_emissions", "")
    if "kg" in ghg_col.lower() and "ghg_emissions" in df.columns:
        df["ghg_emissions"] = df["ghg_emissions"] / 1000
        notes.append(f"GHG emissions converted from kg CO2e to metric tons (column '{ghg_col}').")

    # Site EUI check: recalculate it as total site energy / floor area. If the
    # published value is missing or disagrees by more than 10%, use the calculated one.
    # (The 2026 BERDO disclosure's "Site EUI" column contains GHG intensity values,
    # so without this check almost every building would be wrong.)
    eui_replaced = 0
    if "total_energy_kbtu" in df.columns:
        calc = df["total_energy_kbtu"] / df["gross_floor_area"]
        if "site_eui" not in df.columns:
            df["site_eui"] = calc
            eui_replaced = int(calc.notna().sum())
        else:
            both = calc.notna() & df["site_eui"].notna()
            mismatch = both & ((df["site_eui"] - calc).abs() > EUI_MISMATCH_TOLERANCE * calc)
            mismatch_rate = mismatch.sum() / max(both.sum(), 1)
            if mismatch_rate > 0.5:
                # Most published values are wrong -> the whole column can't be trusted.
                # Use ONLY calculated values (rows without total energy become missing).
                notes.append(f"The published Site EUI column disagrees with total energy / floor area for "
                             f"{mismatch_rate:.0%} of buildings, so it was ignored entirely.")
                eui_replaced = int(calc.notna().sum())
                df["site_eui"] = calc
            else:
                bad = calc.notna() & (df["site_eui"].isna() | mismatch)
                eui_replaced = int(bad.sum())
                df.loc[bad, "site_eui"] = calc[bad]
        df["site_eui"] = df["site_eui"].round(1)
        if eui_replaced and not any("ignored entirely" in n for n in notes):
            notes.append(f"Site EUI recalculated as total site energy / floor area for {eui_replaced:,} rows "
                         f"where the published value was missing or differed by more than "
                         f"{EUI_MISMATCH_TOLERANCE:.0%}.")
    elif "site_eui" not in df.columns:
        raise ValueError("The file has neither a site EUI column nor total energy to calculate it from.")

    # --- Step-by-step cleaning. Each step records how many rows it removed. ---
    steps = [("Rows in file", len(df), 0)]

    def apply(label, keep_mask):
        nonlocal df
        before = len(df)
        df = df[keep_mask]
        steps.append((label, len(df), before - len(df)))

    ptype = df["property_type"].astype(str).str.lower()
    is_office = ptype.str.contains(config.OFFICE_KEYWORD, na=False)
    if not config.INCLUDE_MEDICAL_OFFICE:
        is_office &= ~ptype.str.contains("medical", na=False)
    apply("Not an office (property type)", is_office)
    apply("Missing site EUI", df["site_eui"].notna())
    apply("Site EUI is 0 or negative", df["site_eui"] > 0)
    apply(f"Site EUI below {config.MIN_SITE_EUI} (implausibly low)", df["site_eui"] >= config.MIN_SITE_EUI)
    apply(f"Site EUI above {config.MAX_SITE_EUI} (implausibly high)", df["site_eui"] <= config.MAX_SITE_EUI)
    apply("Missing gross floor area", df["gross_floor_area"].notna())
    apply(f"Floor area below {config.MIN_GROSS_FLOOR_AREA:,} sf", df["gross_floor_area"] >= config.MIN_GROSS_FLOOR_AREA)
    # If the same building appears twice (e.g. a duplicated row), keep the first
    apply("Duplicate building ID", ~df["building_id"].duplicated())

    df = df.reset_index(drop=True)
    report = {
        "column_mapping": mapping,
        "unmapped_standard_columns": [c for c in COLUMN_RULES if c not in mapping],
        "steps": pd.DataFrame(steps, columns=["Step", "Rows remaining", "Rows removed"]),
        "rows_in_file": len(raw),
        "rows_kept": len(df),
        "rows_removed": len(raw) - len(df),
        "missing_year_built": int(df["year_built"].isna().sum()) if "year_built" in df else None,
        "notes": notes,
        "eui_recalculated_rows": eui_replaced,
    }
    return df, report


@st.cache_data
def load_cbecs(path=config.CBECS_FILE):
    """CBECS benchmarks. Blank min/max values mean 'no limit'."""
    df = pd.read_csv(path)
    for col in ["year_built_min", "year_built_max", "sqft_min", "sqft_max", "median_site_eui"]:
        df[col] = _to_number(df[col])
    return df


@st.cache_data
def load_targets(path=config.TARGETS_FILE):
    """ENERGY STAR Target Finder results."""
    df = pd.read_csv(path)
    df["site_eui"] = _to_number(df["site_eui"])
    return df


@st.cache_data
def load_simulations(path=config.SIMULATION_FILE):
    """
    Simulation results (DesignBuilder). If percent_savings_vs_baseline is blank,
    it is calculated from site_EUI and the baseline row.
    The `tool` column is optional; if present, only DesignBuilder rows are kept.
    """
    df = pd.read_csv(path)
    if "tool" in df.columns:
        df = df[df["tool"].astype(str).str.strip() == config.PRIMARY_SIM_TOOL].reset_index(drop=True)
    df["tool"] = config.PRIMARY_SIM_TOOL  # the rest of the code filters on this column
    for col in ["site_EUI", "electricity_kWh", "gas_therms", "percent_savings_vs_baseline"]:
        df[col] = _to_number(df[col])
    df["is_baseline"] = df["upgrade_category"].str.lower().eq("baseline")

    for tool, group in df.groupby("tool"):
        base = group.loc[group["is_baseline"], "site_EUI"]
        if base.empty:
            continue
        base_eui = base.iloc[0]
        needs_calc = (df["tool"] == tool) & df["percent_savings_vs_baseline"].isna()
        df.loc[needs_calc, "percent_savings_vs_baseline"] = (
            (1 - df.loc[needs_calc, "site_EUI"] / base_eui) * 100
        ).round(1)
    return df


def _optional_csv(path):
    """Read a CSV if it exists, otherwise return an empty table (these files are optional)."""
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


@st.cache_data
def load_model_inputs(path=config.MODEL_INPUTS_FILE):
    """Inputs of the DesignBuilder model (one row per parameter, values in the DesignBuilder column)."""
    df = _optional_csv(path)
    if not df.empty and config.PRIMARY_SIM_TOOL not in df.columns and "value" in df.columns:
        df = df.rename(columns={"value": config.PRIMARY_SIM_TOOL})  # a plain "value" column also works
    return df


@st.cache_data
def load_end_uses(path=config.END_USES_FILE):
    """End-use breakdown (heating, cooling, lighting, ...) for each DesignBuilder run."""
    df = _optional_csv(path)
    if not df.empty:
        if "tool" in df.columns:
            df = df[df["tool"].astype(str).str.strip() == config.PRIMARY_SIM_TOOL].reset_index(drop=True)
        df["tool"] = config.PRIMARY_SIM_TOOL
        df["energy_kbtu"] = _to_number(df["energy_kbtu"])
    return df


@st.cache_data
def load_upgrade_params(path=config.UPGRADE_PARAMS_FILE):
    """What each upgrade changes (new R-value, new LPD, ...) - used by the quick hand calcs."""
    return _optional_csv(path)


def load_model_data():
    """Convenience: model inputs, end uses, and upgrade parameters."""
    return load_model_inputs(), load_end_uses(), load_upgrade_params()


def load_all():
    """Convenience: load everything at once (used by most pages)."""
    berdo, report = load_berdo()
    return berdo, report, load_cbecs(), load_targets(), load_simulations()
