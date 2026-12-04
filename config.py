"""
config.py - every setting you might want to change lives here.

Change values in this file instead of hunting through the code.
"""
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# File locations
# ---------------------------------------------------------------------------
PROJECT_DIR = Path(__file__).parent
DATA_DIR = PROJECT_DIR / "data"

BERDO_FILE = DATA_DIR / "berdo.csv"
CBECS_FILE = DATA_DIR / "cbecs_benchmarks.csv"
TARGETS_FILE = DATA_DIR / "targets.csv"
SIMULATION_FILE = DATA_DIR / "simulation_results.csv"
MODEL_INPUTS_FILE = DATA_DIR / "model_inputs.csv"          # inputs of your DesignBuilder model
END_USES_FILE = DATA_DIR / "simulation_end_uses.csv"       # end-use breakdown per run (optional)
UPGRADE_PARAMS_FILE = DATA_DIR / "upgrade_parameters.csv"  # values the quick hand calculations use
# OPTIONAL: your model's real 3D geometry, exported from DesignBuilder as gbXML
# (File > Export > gbXML). If this file is missing, the 3D view builds a simple
# box-shaped building from the geometry rows of model_inputs.csv instead.
GBXML_FILE = DATA_DIR / "building_model.xml"
# OPTIONAL: pictures/renders exported from DesignBuilder (PNG or JPG).
# Every image in this folder is shown in a gallery on the "Upgrade the model" page.
MODEL_IMAGES_DIR = DATA_DIR / "model_images"

# ---------------------------------------------------------------------------
# Real data sources (used by scripts/fetch_berdo.py)
# ---------------------------------------------------------------------------
# BERDO disclosure workbook on data.boston.gov. "2026 disclosure" = calendar-year 2025 energy data.
# Other years are listed at https://data.boston.gov/dataset/building-emissions-reduction-and-disclosure-ordinance
BERDO_URL = ("https://data.boston.gov/dataset/b09a8b71-274b-4365-9ce6-49b8b44602ef/resource/"
             "c6edf41e-eb53-45a4-9c52-837b865bf19f/download/2026-berdo-data-disclosure-9.30.26.xlsx")
BERDO_DATA_YEAR = "2025 energy data (BERDO 2026 disclosure)"
# City of Boston Property Assessment dataset (has YR_BUILT for every parcel)
ASSESSMENT_RESOURCE_ID = "ee73430d-96c0-423e-ad21-c4cfb54c8961"

# ---------------------------------------------------------------------------
# AI assistant (Perplexity API, which uses the same format as the OpenAI API)
# ---------------------------------------------------------------------------
PERPLEXITY_BASE_URL = "https://api.perplexity.ai"
# The API key is NEVER written in code. It is read from this environment variable.
PERPLEXITY_API_KEY_ENV = "PERPLEXITY_API_KEY"
# Model name. Can also be overridden with the environment variable PERPLEXITY_MODEL.
# Common options: "sonar" (cheaper, faster) or "sonar-pro" (stronger).
PERPLEXITY_MODEL = os.environ.get("PERPLEXITY_MODEL", "sonar")
# Low temperature = more consistent, less "creative" answers. Good for factual Q&A.
AI_TEMPERATURE = 0.1
# Perplexity models search the web by default. We want answers from YOUR data only,
# so we ask the API to turn web search off. If the API ever rejects this option,
# set it to False (the system prompt still tells the model to use only your data).
DISABLE_WEB_SEARCH = True
# How many previous chat turns to send along with each new question.
CHAT_HISTORY_TURNS = 4

# ---------------------------------------------------------------------------
# BERDO cleaning rules
# ---------------------------------------------------------------------------
# A building counts as an "office" if its property type contains this word.
OFFICE_KEYWORD = "office"
# Medical offices use much more energy than regular offices. Exclude them by default.
INCLUDE_MEDICAL_OFFICE = False
# Outlier limits for site EUI (kBtu per square foot per year).
# Typical offices are roughly 40-200. Values outside these limits are treated
# as data-entry errors and removed. Change them if you have a reason to.
MIN_SITE_EUI = 5
MAX_SITE_EUI = 500
# Buildings smaller than this are removed (BERDO covers buildings >= 20,000 sf,
# so anything far below that is probably a typo).
MIN_GROSS_FLOOR_AREA = 1_000

# If the automatic column detection picks the wrong column, force it here.
# Example: COLUMN_OVERRIDES = {"site_eui": "Site EUI (kBtu/ft2) - Weather Normalized"}
# Standard names: building_id, building_name, address, property_type, year_built,
#                 gross_floor_area, site_eui, total_energy_kbtu, ghg_emissions
COLUMN_OVERRIDES = {}

# ---------------------------------------------------------------------------
# Simulation results
# ---------------------------------------------------------------------------
# All simulations are done in DesignBuilder (EnergyPlus). If simulation_results.csv
# has a `tool` column, only rows with this value are used.
PRIMARY_SIM_TOOL = "DesignBuilder"

# ---------------------------------------------------------------------------
# Plain-language grades (Check a building page)
# ---------------------------------------------------------------------------
# A building's grade comes from its percentile among Boston offices
# (the % of offices that use LESS energy per square foot than it does).
# Each entry: (highest percentile for this grade, letter, label)
GRADE_BANDS = [
    (20, "A", "Excellent"),
    (40, "B", "Good"),
    (60, "C", "Average"),
    (80, "D", "Below average"),
    (100, "E", "Poor"),
]
# Greenhouse gas comparison: a typical US passenger car emits about 4.6 metric tons
# of CO2 per year (US EPA, "Greenhouse Gas Emissions from a Typical Passenger Vehicle").
TONS_CO2_PER_CAR_YEAR = 4.6

# ---------------------------------------------------------------------------
# Money and emissions for the "Upgrade the model" page (ASSUMPTIONS - edit them)
# ---------------------------------------------------------------------------
# Rough Boston commercial prices. Replace with your utility's rates if you have them.
ELECTRICITY_PRICE_PER_KWH = 0.24   # $ per kWh
GAS_PRICE_PER_THERM = 1.60         # $ per therm
# Emission factors. Gas: US EPA, 5.3 kg CO2 per therm. Electricity: the factor implied by
# BERDO's own reported data (total electricity emissions / total kWh, 2026 disclosure),
# the same one the citywide EnergyPlus tool uses (data/emission_factors.csv).
ELEC_KG_CO2_PER_KWH = 0.176
GAS_KG_CO2_PER_THERM = 5.3

# ---------------------------------------------------------------------------
# Peer comparison
# ---------------------------------------------------------------------------
# "Similar size" peers = offices between SIZE_PEER_LOW x and SIZE_PEER_HIGH x the
# selected building's floor area.
SIZE_PEER_LOW = 0.5
SIZE_PEER_HIGH = 2.0
