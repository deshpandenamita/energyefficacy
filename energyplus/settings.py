"""
settings.py - every setting of the citywide EnergyPlus tool lives here.

The tool works in four steps (run them all with:  python energyplus/pipeline.py):
  1. archetypes.py         sort every Boston office into a "typical office type"
  2. make_models.py        write one EnergyPlus model per type and per upgrade
  3. run_models.py         run all models in EnergyPlus and collect the results
  4. apply_to_buildings.py fit the results to every real office (BERDO data)

The assumptions that matter most are in two small tables you can edit:
  vintages.csv  - what an office of each age is made of (insulation, windows, lights...)
  upgrades.csv  - what each retrofit changes
"""
from pathlib import Path

HERE = Path(__file__).parent
PROJECT_DIR = HERE.parent
DATA_DIR = PROJECT_DIR / "data"

# ---------------------------------------------------------------------------
# EnergyPlus
# ---------------------------------------------------------------------------
ENERGYPLUS_DIR = Path(r"C:\EnergyPlus\EnergyPlus-26.2.0-4bd7a1f26f-Windows-x86_64")
ENERGYPLUS_EXE = ENERGYPLUS_DIR / "energyplus.exe"
# Boston Logan Airport typical-year (TMY3) weather, from climate.onebuilding.org
WEATHER_FILE = HERE / "weather" / "USA_MA_Boston-Logan.Intl.AP.725090_TMY3.epw"
DESIGN_DAYS_FILE = HERE / "weather" / "boston_design_days.epJSON"
HEATING_DESIGN_DAY = "Boston-Logan Intl AP Ann Htg 99.6% Condns DB"
COOLING_DESIGN_DAY = "Boston-Logan Intl AP Ann Clg .4% Condns DB=>MWB"
SITE_LOCATION = "Boston-Logan Intl AP_MA_USA Design_Conditions"

# Starting models: the U.S. Department of Energy commercial reference buildings
# (small, medium and large office, "New 2004" versions shipped with EnergyPlus).
# make_models.py swaps in the envelope, lighting and heating efficiency of each age group.
PROTOTYPES = {
    "small": HERE / "prototypes" / "office_small.epJSON",    # 1 storey, 5,500 sf, rooftop units + gas furnace
    "medium": HERE / "prototypes" / "office_medium.epJSON",  # 3 storeys, 53,600 sf, packaged VAV + gas furnace
    "large": HERE / "prototypes" / "office_large.epJSON",    # 12 storeys + basement, 498,600 sf, chillers + gas boiler
}
# Plug loads (computers, kitchens...) in W per sq ft, for every type. The DOE models use
# about 1.0, which made the simulated electricity of most Boston offices too high (median
# BERDO/model electricity ratio 0.67). 0.6 brings the median building close to 1.
# This is a "whole-stock" calibration: one number for all offices, not tuned per building.
PLUG_LOAD_W_PER_SF = 0.6
VINTAGES_FILE = HERE / "vintages.csv"
UPGRADES_FILE = HERE / "upgrades.csv"

MODELS_DIR = HERE / "models"   # generated EnergyPlus input files (can be deleted, re-created by make_models.py)
RUNS_DIR = HERE / "runs"       # EnergyPlus output folders (large; not saved to git)
PARALLEL_RUNS = 12             # how many simulations run at the same time

# ---------------------------------------------------------------------------
# Sorting offices into types (archetypes.py)
# ---------------------------------------------------------------------------
# Size: floor area in sq ft. (BERDO only covers buildings of 20,000 sf and more.)
SIZE_CLASSES = [
    ("small", 0, 30_000),
    ("medium", 30_000, 200_000),
    ("large", 200_000, float("inf")),
]
# Age group used when BERDO / the assessor data has no year built
DEFAULT_VINTAGE = "1980-2003"
# A building counts as all-electric if fuels other than electricity are below this
# share of its energy (small amounts are usually a kitchen or a backup generator)
ELECTRIC_ONLY_MAX_FUEL_SHARE = 0.05

# ---------------------------------------------------------------------------
# Turning simulated heat into fuel (apply_to_buildings.py)
# ---------------------------------------------------------------------------
# EnergyPlus gives the heat each building type needs. How much fuel that takes depends
# on the heating system, which BERDO does not report, so it is assumed from the main fuel:
DISTRICT_STEAM_EFFICIENCY = 0.85   # steam kBtu bought -> useful heat (heat exchanger + piping losses)
OIL_BOILER_EFFICIENCY = 0.78
ELECTRIC_RESISTANCE_EFFICIENCY = 1.0
WATER_HEATER_EFFICIENCY = 0.80     # gas / oil / steam hot-water heaters

# Air-source heat pump (cold-climate type). Efficiency (COP) falls as it gets colder outside.
# COP = HP_COP_AT_0C + HP_COP_SLOPE * outdoor temperature (deg C), limited to [HP_COP_MIN, HP_COP_MAX].
# Below HP_CUTOFF_C the heat pump stops and electric resistance backup (COP 1) takes over.
# These numbers are typical of cold-climate heat pumps (e.g. NEEP cold-climate ASHP listings).
HP_COP_AT_0C = 2.8
HP_COP_SLOPE = 0.07
HP_COP_MIN = 1.6
HP_COP_MAX = 4.0
HP_CUTOFF_C = -20.0
HEAT_PUMP_WATER_HEATER_COP = 3.0

# Calibration: each office's simulated electricity and fuel are scaled to match what it
# reported to BERDO. A scale far from 1 means the typical type fits that building poorly.
CALIBRATION_GOOD_RANGE = (0.5, 2.0)    # within a factor of two = "good fit" for a screening tool
CALIBRATION_CLIP = (0.25, 4.0)         # scales outside this are capped

# BERDO emissions limits for offices (kg CO2e per sq ft per year), City of Boston
# emissions-standards chart. Key = first year of each 5-year period.
BERDO_OFFICE_LIMITS = {2025: 5.3, 2030: 3.2, 2035: 2.4, 2040: 1.6, 2045: 0.8, 2050: 0.0}

# ---------------------------------------------------------------------------
# Output files (read by the dashboard)
# ---------------------------------------------------------------------------
BUILDING_TYPES_FILE = DATA_DIR / "building_archetypes.csv"
ARCHETYPE_RESULTS_FILE = DATA_DIR / "archetype_results.csv"
CITYWIDE_RESULTS_FILE = DATA_DIR / "citywide_results.csv"
CITYWIDE_SUMMARY_FILE = DATA_DIR / "citywide_summary.csv"
EMISSION_FACTORS_FILE = DATA_DIR / "emission_factors.csv"

J_PER_KWH = 3.6e6
J_PER_KBTU = 1.055056e6
KBTU_PER_KWH = 3.412
SQFT_PER_M2 = 10.7639
