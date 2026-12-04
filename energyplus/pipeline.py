"""
pipeline.py - run the whole citywide EnergyPlus tool, start to finish (about 2-3 minutes).

    .venv\\Scripts\\python energyplus\\pipeline.py           # re-runs only models that changed
    .venv\\Scripts\\python energyplus\\pipeline.py --force   # re-runs every simulation

After changing vintages.csv, upgrades.csv or settings.py, run this again, then
refresh the dashboard (menu > Clear cache) to see the new results.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from energyplus import apply_to_buildings, archetypes, make_models, run_models  # noqa: E402
from energyplus import settings as S  # noqa: E402

if __name__ == "__main__":
    if not S.ENERGYPLUS_EXE.exists():
        sys.exit(f"EnergyPlus not found at {S.ENERGYPLUS_EXE}. Change ENERGYPLUS_DIR in energyplus/settings.py.")
    t0 = time.time()
    print("1/4 Sorting offices into types...")
    types, factors = archetypes.build()
    types.to_csv(S.BUILDING_TYPES_FILE, index=False)
    factors.dropna().to_csv(S.EMISSION_FACTORS_FILE, index=False)
    print(f"    {len(types)} offices, {types['archetype'].nunique()} types")
    print("2/4 Writing EnergyPlus models...")
    cases = make_models.make_all()
    print(f"    {len(cases)} models")
    print("3/4 Running EnergyPlus...")
    run_models.run_all(force="--force" in sys.argv)
    print("4/4 Fitting results to every office...")
    res = apply_to_buildings.apply_all()
    res.to_csv(S.CITYWIDE_RESULTS_FILE, index=False)
    apply_to_buildings.summarize(res).to_csv(S.CITYWIDE_SUMMARY_FILE, index=False)
    print(f"Done in {time.time() - t0:.0f} s. Results: {S.CITYWIDE_RESULTS_FILE}")
