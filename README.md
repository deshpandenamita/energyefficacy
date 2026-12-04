# Boston Office Building Performance Dashboard

An interactive Streamlit dashboard for exploring the energy performance of Boston
office buildings. It combines:

1. **BERDO** building data from Boston (data.boston.gov)
2. **CBECS** national office benchmarks (EIA)
3. **ENERGY STAR Target Finder** targets
4. **My own energy simulations** (DesignBuilder / EnergyPlus)
5. An **AI assistant** (Perplexity API) that answers questions using only the data above

**Boston building data is real**: the BERDO 2026 disclosure (calendar-year 2025 energy
use, 377 offices after cleaning), with year built joined from the City of Boston
Property Assessment data. CBECS, Target Finder, and simulation files still contain
**sample/placeholder values** until you add your own numbers.

### Data notes for your report
- BERDO publishes no building names, so buildings are labelled by address.
- In the 2026 BERDO disclosure, the published "Site EUI" column contains GHG-intensity
  values (e.g. 3.4 for a building whose total energy / floor area is 64 kBtu/sf). The
  loader detects this automatically and recalculates EUI = total site energy / gross
  floor area. The Home page states how many rows were affected.
- BERDO has no "year built". `scripts/fetch_berdo.py` looks up each Tax Parcel ID in
  the Property Assessment dataset (`YR_BUILT`). It found a year for 96% of buildings.
  For multi-building parcels it uses the earliest year.
- GHG emissions are converted from kg CO2e (as published) to metric tons.

---

## 1. Install

You need Python 3.10 or newer. In a terminal, from this folder:

```bash
python -m venv .venv
```

```bash
.venv\Scripts\activate
```

(On Mac/Linux: `source .venv/bin/activate`)

```bash
pip install -r requirements.txt
```

## 2. Set the API key (for the AI Assistant only)

The key is read from the environment variable `PERPLEXITY_API_KEY`. It is never
written in the code.

Windows (PowerShell), current terminal only:

```bash
$env:PERPLEXITY_API_KEY = "pplx-your-key-here"
```

Windows, permanently (open a new terminal afterwards):

```bash
setx PERPLEXITY_API_KEY "pplx-your-key-here"
```

Mac/Linux: `export PERPLEXITY_API_KEY="pplx-your-key-here"`

To change the model, edit `PERPLEXITY_MODEL` in `config.py` (default `sonar`), or
set the environment variable `PERPLEXITY_MODEL`. All other pages work without a key.

## 3. Run

```bash
streamlit run app.py
```

Your browser opens at http://localhost:8501.

---

## 4. Adding your real data

Replace the files in `data/`. Keep the file names the same.

| File | What to put in it | Required columns |
|---|---|---|
| `data/berdo.csv` | The BERDO CSV downloaded from data.boston.gov, **unchanged** | Auto-detected (see below) |
| `data/cbecs_benchmarks.csv` | Office median site EUI values from CBECS | `age_range, year_built_min, year_built_max, size_range, sqft_min, sqft_max, median_site_eui, source` |
| `data/targets.csv` | Your ENERGY STAR Target Finder results | `target_id, label, energy_star_score, site_eui, source` |
| `data/simulation_results.csv` | Your DesignBuilder results | `scenario_id, upgrade_category, upgrade_description, site_EUI, electricity_kWh, gas_therms, percent_savings_vs_baseline` |

### berdo.csv (already real)
Created by `scripts/fetch_berdo.py`. To refresh it or use another year, change
`BERDO_URL` in `config.py`, delete the old file in `data/raw/`, and run:

```bash
.venv\Scripts\python scripts\fetch_berdo.py
```

You can also drop in any BERDO CSV by hand. The loader (`src/data_loader.py`) looks at
the column names and finds building ID, address, property type, year built, gross floor
area, site EUI, total energy, GHG emissions, ENERGY STAR score, electricity and gas by keywords. The **Home** page
shows which column it picked for each one. If it picks the wrong column, force the right
one in `config.py`:

```python
COLUMN_OVERRIDES = {"site_eui": "Site EUI (kBtu/ft2)"}
```

Cleaning rules (office filter, EUI limits 5-500, minimum floor area) are in `config.py`.
The Home page shows how many rows each rule removed.

### cbecs_benchmarks.csv
Each row is one benchmark. **Leave a min/max cell blank to mean "no limit".**
- Keep one row with all four limits blank: the "All offices" benchmark used for the
  reference lines.
- Rows can be by age only, by size only, or by both.
- For each building, the app uses the **most specific** row that matches its year
  built and floor area (age + size beats age only, which beats "All offices").
- Replace the word `PLACEHOLDER` in the `source` column with your citation (e.g.
  "CBECS 2018 Table C..."). The app warns you while any source says PLACEHOLDER.

### targets.csv
Keep the `target_id` values `median` and `score_75`. The app looks them up by those
names. Replace `site_eui` with your Target Finder results and update `source`.

### simulation_results.csv
- One row per DesignBuilder run. Include one `baseline` row (`upgrade_category = baseline`).
- The `tool` column is optional. If you keep it, write `DesignBuilder`; other rows are ignored.
- `upgrade_category` options: envelope, windows, HVAC, lighting, ventilation, controls.
- You can leave `percent_savings_vs_baseline` blank. It is then calculated from
  `site_EUI` against the baseline.

### model_inputs.csv: your model, shown next to the results
One row per model input, with the model's value in the `DesignBuilder` column. Keep the
`key` column as it is, because the hand calculations look values up by key (e.g. `wall_r`,
`lpd`, `boiler_eff`, `hdd65`). Change the `notes` column from "SAMPLE" when done.

### simulation_end_uses.csv: end-use breakdown (Simulation details and 3D pages)
Columns `scenario_id, end_use, fuel, energy_kbtu` (`tool` optional), taken from the
DesignBuilder end-use results of each run (Results → Summary → End Uses). At least
the `BASE` rows are useful.

### upgrade_parameters.csv: inputs for the quick hand calculations
For each scenario: `calc_type` and `new_value`. Types: `wall_r`, `roof_r`, `window_u`
(new R or U), `lpd` (new W/sf), `daylight` (% perimeter lighting saved), `heat_pump`
(seasonal COP), `boiler_eff` (%), `erv` (% effectiveness), `dcv` (% outdoor-air
reduction), `setback` (F), `none`. The formulas are in `src/quick_calc.py`.

After replacing files, restart the app or press **C** then **Clear cache** in the
app menu (Streamlit caches loaded data).

> **Don't run** `scripts/make_sample_data.py` after entering your own numbers. It overwrites the
> CBECS, targets, simulation, model-input, end-use and upgrade-parameter files. It leaves
> `berdo.csv` alone unless you add `--include-berdo`.

---

### Showing your real DesignBuilder model (optional)
DesignBuilder is a desktop program with no web API, so it can't be "plugged in" live.
Export files instead:

| What | How | Where to save it |
|---|---|---|
| 3D geometry | *File → Export → gbXML* | `data/building_model.xml` |
| Pictures / renders | *Visualise* tab → save PNG/JPG | `data/model_images/` |
| Results | as above | `simulation_results.csv`, `simulation_end_uses.csv` |

Without a gbXML file, the 3D view builds a box-shaped office from the geometry rows of
`model_inputs.csv` (floor area, floors, floor height, aspect ratio, window-to-wall ratio).
The gbXML reader handles feet or meters and L-shaped plans.

---

## 5. Designed for non-experts

- **Website look** on desktop and phone (warm ivory background, deep editorial blue = buildings / data / upgraded, coral orange = the selected building / today / warnings; change them at the top of `src/theme.py`): hero banners, colorful cards, a top menu
  (on a phone the menu sits behind the ☰ button). Styles are in `src/theme.py`.
- **Upgrade the model (3D)**: the simulation model as a 3D building you can rotate. Pick
  upgrades, and the changed parts turn deep blue: walls and roof, tinted windows, heat pumps
  replacing the boiler chimney, LED-lit floors, a heat-recovery unit. A **heat-loss view**
  colors surfaces like a thermal camera. Below it: before/after cards (energy, $ bill, CO2,
  grade), a gauge, a step-by-step waterfall, an energy-flow (Sankey) chart, donuts by end
  use, "where heat escapes" bars, and the same % saving applied to any real Boston office.
  Several upgrades are combined by multiplying what each one leaves over (`src/upgrades.py`).
  Energy prices and emission factors are assumptions in `config.py`.
- **Boston at a glance** adds a neighborhood treemap (box size = floor space, color = energy use).
- **Plain-language menu**: Home → Check a building → Upgrade the model (3D) → Boston at a glance →
  Ways to save energy → Ask a question → Get a report. Technical pages sit under **For experts**.
- **A–E grade** for every building, based on its percentile among Boston offices
  (bands in `config.GRADE_BANDS`), always shown as letter + word, never color alone.
- **Everyday comparisons**: "uses less energy than 62% of Boston offices", emissions as
  "≈ N cars driven for a year" (EPA: 4.6 t CO2 per car), floor area in football fields.
- **One takeaway sentence** under each chart, calculated from the data.
- **Glossary** ("What do these words mean?") in the sidebar on every page.
- **Power BI / Excel**: Data & methods → "Download all tables" gives clean CSVs.

## 6. Folder structure

```
building-dashboard/
├── app.py                   Starting point: page menu + theme (each page is in views/)
├── config.py                ALL settings (paths, model name, cleaning limits)
├── requirements.txt         Python packages
├── data/                    The CSV files (data/raw/ holds the original downloads)
├── .streamlit/config.toml   Colors and font of the whole app
├── views/                   One file per page. The menu (names, icons, order) is defined in app.py
│   ├── home.py              Start page: what this is, 3 headline numbers, 3 big buttons
│   ├── check_building.py    A-E grade, "where it stands" strip, plain comparisons, upgrade effects
│   ├── upgrade_model.py     3D model + upgrade picker + before/after charts
│   ├── boston_overview.py   Boston at a glance: 3 charts, each with a one-sentence takeaway
│   ├── save_energy.py       Ways to save energy: one ranked chart + what each upgrade means
│   ├── ask_ai.py            Chat with suggested questions + reliability test (experts tab)
│   ├── report.py            One-page report, PDF/Markdown download
│   ├── simulation_details.py (experts) DesignBuilder vs. hand calc, one upgrade vs. baseline, model inputs
│   └── data_methods.py      (experts) sources, cleaning steps, grade bands, Power BI/Excel export
├── src/                     The logic (no layout code)
│   ├── data_loader.py       Reads + cleans CSVs, auto-maps BERDO columns, fixes EUI/units
│   ├── analysis.py          Percentiles, benchmark matching, top upgrades, building vs model
│   ├── quick_calc.py        Hand calculations (degree-days, W x hours) to check the simulations
│   ├── export.py            Tidy CSV tables (zip) for Power BI / Excel
│   ├── building_model.py    3D building (box from model inputs, or your gbXML), heat-loss view
│   ├── upgrades.py          Combines selected upgrades: energy, $ and CO2 before/after
│   ├── theme.py             Website look: fonts, hero banners, cards, phone layout
│   ├── ai_assistant.py      Builds the data context, system prompt, API call
│   ├── test_mode.py         Test questions, answer key, automatic grading
│   ├── report.py            Report content, Markdown and PDF output
│   └── ui.py                Shared building picker, grade card, rank strip, glossary, colors
└── scripts/
    ├── fetch_berdo.py       Downloads real BERDO data + year built from data.boston.gov
    └── make_sample_data.py  Regenerates the sample/template files
```

## 7. How the AI assistant stays grounded

1. **Context injection:** before each question, `build_context()` in `src/ai_assistant.py`
   builds a text block: BERDO summary statistics, the selected building's computed
   comparison, the full CBECS and Target Finder tables, and the full simulation table.
2. **System prompt:** tells the model to use only that block, tag every number with its
   source (`[BERDO]`, `[CBECS]`, `[TARGET FINDER]`, `[SIMULATION]`, `[SELECTED BUILDING]`),
   say when the data cannot answer, never invent values, and point out that simulation
   results come from one representative model.
3. **Web search off:** Perplexity models search the web by default. The app sends
   `disable_search: true` (`DISABLE_WEB_SEARCH` in `config.py`).
4. **Transparency:** every answer has an expander showing exactly what data was sent.
5. **Reliability test:** the "Reliability test" tab asks 10 questions whose answers are
   computed with pandas (`src/test_mode.py`), including one question the data cannot
   answer (to test refusal), and grades the replies. Results can be downloaded as CSV.

Limitations to mention in a report: the automatic grader reads only the
`FINAL ANSWER:` line, so check the full replies; scores can vary between runs and
models; simulation savings are scaled to a real building only as a rough indication.
