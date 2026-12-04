"""
analysis.py - the calculations the dashboard shows.

Kept separate from the pages so the same numbers are used everywhere:
the charts, the AI context, the test-mode answer key, and the report.
"""
import pandas as pd

import config


def percentile_rank(value, values):
    """
    Percent of buildings with a LOWER EUI than `value`.
    Lower EUI is better, so 20% means "only 20% of offices use less energy per sf".
    """
    values = pd.Series(values).dropna()
    if values.empty:
        return None
    return round(float((values < value).mean()) * 100, 1)


def ordinal(value):
    """42 -> '42nd', 11 -> '11th', None -> 'n/a'. Used for percentiles."""
    if value is None:
        return "n/a"
    n = int(round(value))
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def grade(percentile):
    """
    Turn a percentile into a simple letter grade, e.g. 35 -> ("B", "Good").
    Bands are set in config.GRADE_BANDS. Returns (None, "Unknown") if missing.
    """
    if percentile is None or pd.isna(percentile):
        return None, "Unknown"
    for upper, letter, label in config.GRADE_BANDS:
        if percentile <= upper:
            return letter, label
    return config.GRADE_BANDS[-1][1], config.GRADE_BANDS[-1][2]


def summary_stats(berdo):
    """Headline statistics for Boston offices."""
    eui = berdo["site_eui"]
    return {
        "office_count": int(len(berdo)),
        "median_site_eui": round(float(eui.median()), 1),
        "mean_site_eui": round(float(eui.mean()), 1),
        "p25_site_eui": round(float(eui.quantile(0.25)), 1),
        "p75_site_eui": round(float(eui.quantile(0.75)), 1),
        "min_site_eui": round(float(eui.min()), 1),
        "max_site_eui": round(float(eui.max()), 1),
        "median_floor_area_sf": round(float(berdo["gross_floor_area"].median())),
    }


def _in_range(value, low, high):
    """True if value is within [low, high]. NaN bounds mean 'no limit'."""
    if pd.isna(value):
        return pd.isna(low) and pd.isna(high)  # unknown value only matches "any"
    return (pd.isna(low) or value >= low) and (pd.isna(high) or value <= high)


def match_cbecs(cbecs, year_built, floor_area):
    """
    Find the CBECS benchmark row that best fits a building.

    A row matches if the building's year and size fall inside its ranges.
    If several rows match, the most specific one wins (the one that limits both
    age AND size beats one that limits only one, which beats "All offices").
    Returns the row as a dict, or None.
    """
    best, best_score = None, -1
    for _, row in cbecs.iterrows():
        if not (_in_range(year_built, row["year_built_min"], row["year_built_max"])
                and _in_range(floor_area, row["sqft_min"], row["sqft_max"])):
            continue
        age_specific = pd.notna(row["year_built_min"]) or pd.notna(row["year_built_max"])
        size_specific = pd.notna(row["sqft_min"]) or pd.notna(row["sqft_max"])
        score = int(age_specific) + int(size_specific)
        # Tie-break: if one age row and one size row both match, prefer age
        # (CBECS office EUI varies more by vintage in our template). Change if you like.
        score += 0.1 if age_specific else 0
        if score > best_score:
            best, best_score = row.to_dict(), score
    return best


def overall_cbecs(cbecs):
    """The 'All offices' row (no age or size limits), used as the reference line."""
    general = cbecs[cbecs[["year_built_min", "year_built_max", "sqft_min", "sqft_max"]].isna().all(axis=1)]
    return general.iloc[0].to_dict() if not general.empty else None


def get_target(targets, target_id):
    """Look up a Target Finder value (e.g. 'median' or 'score_75')."""
    row = targets[targets["target_id"] == target_id]
    return row.iloc[0].to_dict() if not row.empty else None


def building_comparison(building, berdo, cbecs, targets):
    """
    Everything we know about one building vs. its comparison points.
    `building` is one row of the cleaned BERDO table (a pandas Series).
    """
    eui = building["site_eui"]
    gfa = building["gross_floor_area"]
    size_peers = berdo[(berdo["gross_floor_area"] >= gfa * config.SIZE_PEER_LOW)
                       & (berdo["gross_floor_area"] <= gfa * config.SIZE_PEER_HIGH)]
    bench = match_cbecs(cbecs, building.get("year_built"), gfa)
    median_t = get_target(targets, "median")
    t75 = get_target(targets, "score_75")

    def gap(ref):  # percent above (+) or below (-) a reference value
        return None if ref is None or pd.isna(ref) else round((eui / ref - 1) * 100, 1)

    return {
        "building_id": building["building_id"],
        "building_name": building["building_name"],
        "address": building.get("address"),
        "year_built": None if pd.isna(building.get("year_built")) else int(building["year_built"]),
        "gross_floor_area_sf": round(float(gfa)),
        "site_eui": round(float(eui), 1),
        "total_energy_kbtu": None if pd.isna(building.get("total_energy_kbtu")) else round(float(building["total_energy_kbtu"])),
        "ghg_emissions_mtco2e": None if pd.isna(building.get("ghg_emissions")) else round(float(building["ghg_emissions"]), 1),
        "percentile_all_offices": percentile_rank(eui, berdo["site_eui"]),
        "boston_median_eui": round(float(berdo["site_eui"].median()), 1),
        "size_peer_count": int(len(size_peers)),
        "percentile_size_peers": percentile_rank(eui, size_peers["site_eui"]),
        "size_peer_median_eui": round(float(size_peers["site_eui"].median()), 1) if len(size_peers) else None,
        "cbecs_benchmark_eui": None if bench is None else bench["median_site_eui"],
        "cbecs_benchmark_group": None if bench is None else f"{bench['age_range']}, {bench['size_range']}",
        "pct_vs_cbecs": gap(None if bench is None else bench["median_site_eui"]),
        "target_median_eui": None if median_t is None else median_t["site_eui"],
        "target_75_eui": None if t75 is None else t75["site_eui"],
        "pct_vs_target_75": gap(None if t75 is None else t75["site_eui"]),
    }


def fuel_breakdown_per_sf(building, sims, inputs):
    """
    Compare a REAL building with the simulation MODEL baseline(s), per square foot.

    Returns a list of dicts: {"source", "Electricity", "Natural gas", "Other (district/oil)", "total"}
    in kBtu/sf/yr. For the real building, "Other" = total energy - electricity - gas
    (district steam, chilled water, oil...). The model only has electricity and gas.
    """
    rows = []
    gfa = building["gross_floor_area"]
    total = building["site_eui"]
    elec = building.get("electricity_kwh")
    gas = building.get("gas_kbtu")
    elec_sf = 0.0 if pd.isna(elec) else elec * 3.412 / gfa
    gas_sf = 0.0 if pd.isna(gas) else gas / gfa
    rows.append({"source": "This building (BERDO)", "Electricity": round(elec_sf, 1),
                 "Natural gas": round(gas_sf, 1),
                 "Other (district/oil)": round(max(total - elec_sf - gas_sf, 0), 1), "total": total})

    model_gfa = None
    if not inputs.empty and "gross_floor_area" in set(inputs["key"]):
        model_gfa = inputs.loc[inputs["key"] == "gross_floor_area"]
    for _, base in sims[sims["is_baseline"]].iterrows():
        tool = base["tool"]
        area = float(model_gfa.iloc[0][tool]) if model_gfa is not None and tool in model_gfa.columns else None
        if not area:
            continue
        e = base["electricity_kWh"] * 3.412 / area
        g = base["gas_therms"] * 100 / area
        rows.append({"source": f"Model baseline ({tool})", "Electricity": round(e, 1),
                     "Natural gas": round(g, 1), "Other (district/oil)": 0.0, "total": base["site_EUI"]})
    return rows


def top_upgrades(sims, n=3, tool=None):
    """
    The n upgrades with the highest percent savings, from one simulation tool
    (defaults to config.PRIMARY_SIM_TOOL). Baseline row excluded.
    """
    tool = tool or config.PRIMARY_SIM_TOOL
    upgrades = sims[(sims["tool"] == tool) & ~sims["is_baseline"]]
    return upgrades.sort_values("percent_savings_vs_baseline", ascending=False).head(n)


# Boston zip codes grouped into neighborhoods (for the "by neighborhood" chart)
ZIP_NEIGHBORHOODS = {
    "02108": "Downtown", "02109": "Downtown", "02110": "Downtown", "02111": "Downtown",
    "02201": "Downtown", "02203": "Downtown", "02205": "Downtown",
    "02113": "North End", "02114": "West End & Beacon Hill", "02222": "West End & Beacon Hill",
    "02116": "Back Bay", "02199": "Back Bay", "02117": "Back Bay",
    "02115": "Fenway & Longwood", "02215": "Fenway & Longwood",
    "02118": "South End", "02119": "Roxbury", "02120": "Roxbury",
    "02121": "Dorchester", "02122": "Dorchester", "02124": "Dorchester", "02125": "Dorchester",
    "02127": "Seaport & South Boston", "02210": "Seaport & South Boston",
    "02128": "East Boston", "02129": "Charlestown", "02130": "Jamaica Plain",
    "02134": "Allston & Brighton", "02135": "Allston & Brighton", "02163": "Allston & Brighton",
    "02131": "Roslindale & West Roxbury", "02132": "Roslindale & West Roxbury",
    "02126": "Mattapan & Hyde Park", "02136": "Mattapan & Hyde Park",
}


def neighborhood(zip_code):
    return ZIP_NEIGHBORHOODS.get(str(zip_code), "Other")


def baseline_row(sims, tool=None):
    tool = tool or config.PRIMARY_SIM_TOOL
    base = sims[(sims["tool"] == tool) & sims["is_baseline"]]
    return base.iloc[0].to_dict() if not base.empty else None
