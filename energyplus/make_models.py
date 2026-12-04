"""
make_models.py - step 2: write one EnergyPlus model for every office type and upgrade.

Start: the DOE reference office (small / medium / large) for its size.
Then, from vintages.csv, swap in what an office of that age is made of:
  wall insulation, roof insulation, windows, air leakage, lighting power, heating efficiency.
Then, from upgrades.csv, apply each retrofit on top.
Every model also gets Boston weather/design days and the hourly outputs we need.

Output: energyplus/models/<size>_<vintage>_<scenario>.epJSON
Run   : .venv\\Scripts\\python energyplus\\make_models.py
"""
import copy
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from energyplus import settings as S  # noqa: E402

R_IP_TO_SI = 0.17611     # (h ft2 F / Btu) -> (m2 K / W)
U_IP_TO_SI = 5.678       # Btu/(h ft2 F) -> W/(m2 K)
# Resistance of the layers we keep around the insulation, incl. air films (IP units)
WALL_OTHER_R_IP = 0.85 + 0.64 + 0.45   # air films + 4" brick + 1/2" gypsum
ROOF_OTHER_R_IP = 0.78                 # air films (metal deck adds almost nothing)

HOURLY_METERS = [
    "Electricity:Facility", "NaturalGas:Facility",
    "HeatingCoils:EnergyTransfer",               # heat delivered by every heating coil
    "Heating:Electricity", "Heating:NaturalGas",
    "WaterSystems:NaturalGas", "WaterSystems:Electricity",
    "InteriorLights:Electricity", "ExteriorLights:Electricity", "InteriorEquipment:Electricity",
    "Fans:Electricity", "Cooling:Electricity", "Pumps:Electricity", "HeatRejection:Electricity",
]


def safe(text):
    return str(text).replace("+", "plus").replace(" ", "")


def case_name(size, vintage, scenario):
    return f"{size}_{safe(vintage)}_{scenario}"


def _set_boston(m):
    """Boston location and design days instead of the prototype's Chicago ones."""
    dd = json.load(open(S.DESIGN_DAYS_FILE))
    m["Site:Location"] = {S.SITE_LOCATION: dd["Site:Location"][S.SITE_LOCATION]}
    m["SizingPeriod:DesignDay"] = {name: dd["SizingPeriod:DesignDay"][name]
                                   for name in (S.HEATING_DESIGN_DAY, S.COOLING_DESIGN_DAY)}
    for obj in m.get("Site:WaterMainsTemperature", {}).values():
        obj.clear()
        obj["calculation_method"] = "CorrelationFromWeatherFile"


def _set_run_and_outputs(m):
    sc = next(iter(m["SimulationControl"].values()))
    sc["run_simulation_for_sizing_periods"] = "No"
    sc["run_simulation_for_weather_file_run_periods"] = "Yes"
    for key in [k for k in m if k.startswith(("Output:Variable", "Output:Meter", "Output:Table:TimeBins",
                                              "Output:EnergyManagementSystem", "Output:Surfaces"))]:
        del m[key]
    m["Output:SQLite"] = {"Output:SQLite 1": {"option_type": "SimpleAndTabular"}}
    m["Output:Meter"] = {f"Meter {i}": {"key_name": name, "reporting_frequency": "Hourly"}
                         for i, name in enumerate(HOURLY_METERS, 1)}
    m["Output:Variable"] = {"Outdoor temperature": {
        "key_value": "Environment", "variable_name": "Site Outdoor Air Drybulb Temperature",
        "reporting_frequency": "Hourly"}}


def _materials(m, wall_R, roof_R):
    mat = m.setdefault("Material", {})
    nomass = m.setdefault("Material:NoMass", {})
    con = m.setdefault("Construction", {})
    mat["BOS Brick 4in"] = {"roughness": "MediumRough", "thickness": 0.1016, "conductivity": 0.89,
                            "density": 1920, "specific_heat": 790, "thermal_absorptance": 0.9,
                            "solar_absorptance": 0.7, "visible_absorptance": 0.7}
    mat["BOS Gypsum"] = {"roughness": "Smooth", "thickness": 0.0127, "conductivity": 0.16,
                         "density": 800, "specific_heat": 1090, "thermal_absorptance": 0.9,
                         "solar_absorptance": 0.4, "visible_absorptance": 0.4}
    mat["BOS Metal Deck"] = {"roughness": "MediumSmooth", "thickness": 0.0015, "conductivity": 45.0,
                             "density": 7680, "specific_heat": 418, "thermal_absorptance": 0.9,
                             "solar_absorptance": 0.7, "visible_absorptance": 0.7}
    wall_ins = max(0.5, wall_R - WALL_OTHER_R_IP) * R_IP_TO_SI
    roof_ins = max(0.5, roof_R - ROOF_OTHER_R_IP) * R_IP_TO_SI
    nomass["BOS Wall Insulation"] = {"roughness": "MediumRough", "thermal_resistance": wall_ins,
                                     "thermal_absorptance": 0.9, "solar_absorptance": 0.7,
                                     "visible_absorptance": 0.7}
    nomass["BOS Roof Insulation"] = {"roughness": "MediumRough", "thermal_resistance": roof_ins,
                                     "thermal_absorptance": 0.9, "solar_absorptance": 0.7,
                                     "visible_absorptance": 0.7}
    con["BOS Ext Wall"] = {"outside_layer": "BOS Brick 4in", "layer_2": "BOS Wall Insulation",
                           "layer_3": "BOS Gypsum"}
    con["BOS Roof"] = {"outside_layer": "BOS Roof Insulation", "layer_2": "BOS Metal Deck"}
    # Small office: the insulation sits on the attic floor. One symmetric layer, so the
    # same construction works from both sides of the attic floor.
    con["BOS Attic Floor"] = {"outside_layer": "BOS Roof Insulation"}


def apply_parameters(m, size, p):
    """Apply one set of building parameters (a vintage, possibly with upgrades) to a model."""
    _materials(m, p["wall_R_ip"], p["roof_R_ip"])
    for s in m["BuildingSurface:Detailed"].values():
        outdoors = s["outside_boundary_condition"] == "Outdoors"
        if s["surface_type"] == "Wall" and outdoors:
            s["construction_name"] = "BOS Ext Wall"
        elif size == "small" and s["construction_name"] == "Attic Non-res Floor":
            s["construction_name"] = "BOS Attic Floor"
        elif size != "small" and s["surface_type"] == "Roof" and outdoors:
            s["construction_name"] = "BOS Roof"
    for g in m["WindowMaterial:SimpleGlazingSystem"].values():
        g["u_factor"] = p["window_U_ip"] * U_IP_TO_SI
        g["solar_heat_gain_coefficient"] = p["window_SHGC"]
    for inf in m["ZoneInfiltration:DesignFlowRate"].values():
        if "attic" in inf["zone_or_zonelist_or_space_or_spacelist_name"].lower():
            continue  # unheated attic: leave as is
        for field in ("flow_rate_per_exterior_surface_area", "air_changes_per_hour",
                      "flow_rate_per_floor_area", "design_flow_rate"):
            if isinstance(inf.get(field), (int, float)):
                inf[field] *= p["infiltration_multiplier"]
    for light in m["Lights"].values():
        if light.get("design_level_calculation_method") == "Watts/Area":
            light["watts_per_floor_area"] = p["lighting_W_per_sf"] * S.SQFT_PER_M2
    if S.PLUG_LOAD_W_PER_SF:
        for eq in m["ElectricEquipment"].values():
            if eq.get("design_level_calculation_method") == "Watts/Area":
                eq["watts_per_floor_area"] = S.PLUG_LOAD_W_PER_SF * S.SQFT_PER_M2
    for coil in m.get("Coil:Heating:Fuel", {}).values():
        coil["burner_efficiency"] = p["heating_efficiency"]
    for boiler in m.get("Boiler:HotWater", {}).values():
        boiler["nominal_thermal_efficiency"] = p["heating_efficiency"]


def scenario_parameters(vintage_row, upgrade_row):
    """Vintage values, replaced by any value the upgrade sets (only if it is an improvement)."""
    p = {k: float(vintage_row[k]) for k in ("wall_R_ip", "roof_R_ip", "window_U_ip", "window_SHGC",
                                             "infiltration_multiplier", "lighting_W_per_sf",
                                             "heating_efficiency")}
    u = upgrade_row
    if pd.notna(u["wall_R_ip"]):
        p["wall_R_ip"] = max(p["wall_R_ip"], u["wall_R_ip"])
    if pd.notna(u["roof_R_ip"]):
        p["roof_R_ip"] = max(p["roof_R_ip"], u["roof_R_ip"])
    if pd.notna(u["window_U_ip"]) and u["window_U_ip"] < p["window_U_ip"]:
        p["window_U_ip"], p["window_SHGC"] = u["window_U_ip"], u["window_SHGC"]
    if pd.notna(u["infiltration_factor"]):
        p["infiltration_multiplier"] *= u["infiltration_factor"]
    if pd.notna(u["lighting_W_per_sf"]):
        p["lighting_W_per_sf"] = min(p["lighting_W_per_sf"], u["lighting_W_per_sf"])
    return p


def make_all():
    vintages = pd.read_csv(S.VINTAGES_FILE)
    upgrades = pd.read_csv(S.UPGRADES_FILE)
    simulated = upgrades[upgrades["simulated"].str.lower() == "yes"]
    S.MODELS_DIR.mkdir(exist_ok=True)
    cases = []
    for size, proto_path in S.PROTOTYPES.items():
        proto = json.load(open(proto_path))
        _set_boston(proto)
        _set_run_and_outputs(proto)
        for v in vintages.itertuples(index=False):
            vrow = v._asdict()
            for u in simulated.to_dict("records"):
                p = scenario_parameters(vrow, u)
                m = copy.deepcopy(proto)
                apply_parameters(m, size, p)
                name = case_name(size, v.vintage, u["scenario"])
                path = S.MODELS_DIR / f"{name}.epJSON"
                json.dump(m, open(path, "w"), indent=1)
                cases.append({"case": name, "size_class": size, "vintage": v.vintage,
                              "scenario": u["scenario"], **p})
    table = pd.DataFrame(cases)
    table.to_csv(S.MODELS_DIR / "cases.csv", index=False)
    return table


if __name__ == "__main__":
    t = make_all()
    print(f"{len(t)} models written to {S.MODELS_DIR}")
