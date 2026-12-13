# PitWall / Strategy Lab

**Pit now, or stay out?** An explainable Formula 1 strategy replay built by Rishi Raval using public historical data, Python, FastAPI and React.

Replay a completed lap, freeze the race clock, and compare an immediate stop against a stop after a chosen delay. Inspect the time path, observed evidence, assumptions and sensitivity. Separately evaluate short-horizon pace forecasts against a flat-pace baseline.

## Run the project

On this computer, dependencies, a built interface and the Bahrain 2024 snapshot are already present:

```powershell
cd C:\Users\Rishi\Desktop\DESKTOP\CM\PitWall
.\.venv\Scripts\python.exe -m pitwall.cli serve
```

Open **http://127.0.0.1:8765**. Interactive API documentation is at **http://127.0.0.1:8765/docs**. Stop the server with Ctrl+C. The default demo is Verstappen after lap 35, comparing a switch from hard to soft immediately against a three-lap delay over the next 12 laps.

For a fresh Windows checkout (Python 3.11+ and Node 20.19+/22.12+):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
npm ci --prefix web
npm run build --prefix web
.\.venv\Scripts\python.exe -m pitwall.cli download --year 2024 --event Bahrain
.\.venv\Scripts\python.exe -m pitwall.cli serve
```

On macOS/Linux use `.venv/bin/python` instead. No account or API key is needed for OpenF1 historical data. Internet access is needed to install dependencies and download a session. After downloading, the analysis and local app work offline; Google Fonts fall back to system fonts offline. Data fetching is a deliberate CLI action, never triggered by a browser request. `PITWALL_DATA_DIR` can select another snapshot directory before starting Python.

## What is implemented

- Historical OpenF1 ingestion: drivers, laps, tyre stints, race-control flags and pit records, with raw local caching and bounded retries.
- Normalized, validated race snapshots with SHA-256 fingerprints and source provenance.
- Quality filtering: first laps, pit entry/exit, interruptions, timing inconsistencies, deletion notices and robust prefix-only slow-lap filtering.
- **Completion-time cutoff across all drivers.** Another car's lap is not available simply because its lap number matches the selected driver's.
- Compound-specific observed pace-age effects from adjacent laps within stints, with a configurable fuel correction and regularized driver/compound offsets.
- Two equal-horizon, single-stop simulations, explicit fresh-tyre assumption and nine slope-sensitivity cases.
- Chronological pace evaluation on identical, nonduplicated future labels for model and baseline.
- React replay, evaluation and methodology screens; responsive charts, input validation, error recovery and JSON export.
- CLI, FastAPI/OpenAPI and automated strategy, ingestion, API and browser checks.

```mermaid
flowchart LR
    A[OpenF1 historical endpoints] --> B[Raw cache + normalization]
    B --> C[Validated race snapshot + hash]
    C --> D[Freeze at selected lap completion]
    D --> E[Clean observed prefix]
    E --> F[Pace model]
    F --> G[Two stop-timing scenarios]
    G --> H[FastAPI + React replay]
    E --> I[Chronological future-lap evaluation]
```

## Reproduce the first experiment

```powershell
.\.venv\Scripts\python.exe -m pitwall.cli simulate --session 2024-bahrain-9472 --driver VER --after-lap 35 --compound SOFT --wait-laps 3 --horizon 12 --output output/bahrain-ver-lap35.json
.\.venv\Scripts\python.exe -m pitwall.cli evaluate --session 2024-bahrain-9472 --output output/evaluation.json
```

The evaluation writes both the summary and `output/evaluation.predictions.csv`, containing every forecast, baseline forecast, target time and training cutoff. The local snapshot has **1,129 timed laps from 20 drivers**. Its source hash and raw-endpoint fingerprints live in `data/sessions/2024-bahrain-9472/metadata.json`.

Initial measured result, Bahrain 2024, default assumed fuel effect of -0.04 seconds/lap:

| Measure | Result |
|---|---:|
| Forecast horizon | Up to 3 subsequent laps within the same stint |
| Reference cutoff laps | 15, 20, 25, 30, 35, 40, 45 |
| Distinct scored future laps | 309 |
| Drivers represented | 20 |
| Pace model mean absolute error | **0.5190 s** |
| Matched flat-pace baseline MAE | **0.6388 s** |
| Relative reduction in this experiment | **18.76%** |

The baseline is the driver's median fuel-adjusted pace on that compound in the observed prefix, with the same assumed fuel effect added back at prediction time. The model estimates per-compound pace-age effects and driver/compound offsets from the prefix. Targets are actual later green-flag, same-stint laps; pit laps, stint changes and unsupported states are excluded. Models are scored on the same targets. There is no shuffled split, duplicate target or future-lap fitting. Tyre age for forecasts advances from the observed state rather than using future stint changes.

**These are same-session, conditional pace results from one race, not a held-out circuit/season benchmark or evidence that a simulated strategy would have won.** Parameters were chosen for this first implementation; no separate hyperparameter tuning split or broad generalization study has been performed. The full exclusions and protocol are included in the report. Preserve weaker results on additional races too.

## Model and decision semantics

For each compound, estimate the median fuel-adjusted change between consecutive clean laps within driver/stint groups. Bound the effect to [-0.15, 0.50] seconds per tyre-age lap and disclose clipping or negative effects. Then fit ridge-regularized driver and compound offsets after removing those effects:

```text
estimated pace = fitted intercept + driver offset + compound offset
                 + observed compound pace-age effect × tyre age
                 + assumed fuel pace effect × race lap
```

This separates fixed offsets from within-stint changes, but **does not isolate physical tyre wear**: warming, traffic and track evolution remain confounders. Fuel mass, tyre temperatures, car setup and private team telemetry are not observed.

The decision is after a **completed** driver lap. For the immediate option, a stop is charged before the next projected lap. For the delayed option, the driver stays on the current tyres for `wait_laps`, then stops. Each option pays one assumed pit loss exactly once. First and second new-tyre laps receive warm-up penalties of `warmup_s` and half that value.

Both options run the same number of future laps, and both stops must occur at least three laps before the horizon ends. A positive `delta_s = delayed total − immediate total` favours pitting now. **Equal shared pit-loss and warm-up costs cancel from the final gap**, while changing intermediate paths. The pit-loss input is not a pit-window optimiser. Nine sensitivity cases independently scale the two compounds' pace-age effects by 0.5, 1.0 and 1.5. Their min/max is a scenario range, not a calibrated confidence interval.

## Boundaries worth discussing in an interview

- The first version models dry compounds and green running. It rejects unsupported compounds rather than inventing their pace.
- There is no traffic/overtaking interaction, weather forecast, future safety-car prediction, tyre-set inventory, race-wide compound legality check, retirement prediction or whole-race optimisation.
- The historical race length bounds the replay. It is not a forecast of when a red-flagged or shortened race would finish.
- Only laps with completion times no later than the cutoff enter fitting. However, finalized provider quality and deletion fields can contain retrospective corrections; this is **not** an as-received live-feed reconstruction.
- OpenF1 sector flags are mapped conservatively: any sector yellow overlaps exclude the whole lap for all cars. Safety-car ending messages add a conservative 180-second exclusion, not a reconstructed exact restart.
- Sector times must sum to lap time within 0.15 seconds. This is a timing-consistency check, not FastF1's `IsAccurate` field.
- Alternative pit outcomes are unobserved. Comparing them is a model experiment; it cannot establish what would actually have happened.
- Model fit MAE in the API/JSON export is labelled in-sample. The Evaluation screen reports later-lap error.

## API

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Version and local session count |
| GET | `/api/sessions` | Valid cached races |
| GET | `/api/sessions/{key}` | Source provenance, drivers and recorded laps |
| POST | `/api/simulate` | Validated strategy request and evidence |
| GET | `/api/evaluate/{key}?fuel_effect=-0.04` | Matched chronological evaluation |

Example body for `/api/simulate`:

```json
{"session":"2024-bahrain-9472","driver":"VER","after_lap":35,"target_compound":"SOFT","wait_laps":3,"horizon":12,"pit_loss_s":22,"warmup_s":0.8,"fuel_effect":-0.04}
```

## Validation and development

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
.\.venv\Scripts\python.exe -m pytest -q
npm run build --prefix web
npm run test:e2e --prefix web
```

Browser tests use installed Microsoft Edge on Windows, or Playwright Chromium elsewhere (`npx playwright install chromium` in `web/` when needed). They use the locally downloaded Bahrain demo. Start the built server first, or let the browser-test configuration start it. The `PYTEST_DISABLE_PLUGIN_AUTOLOAD` setting keeps unrelated globally installed plugins out of this project's tests; a fresh isolated environment does not require it.

For frontend development run the Python server and `npm run dev --prefix web`; Vite proxies `/api` to port 8765. Rebuild and restart the Python server after changing the production interface or backend.

## Next experiments

1. Lock this baseline, ingest more dry races, and report per-race performance with the same protocol.
2. Add bootstrap/rolling residual analysis and evaluate interval coverage on separate races.
3. Model traffic, tyre inventory and race-wide constraints before attempting full-race decisions.
4. Compare rule-based or dynamic-programming strategies in a documented simulator. Add RL only after that simulator and its baseline comparisons are credible.

## Honest project description for a CV

> Built PitWall, a Python/FastAPI and React laboratory for historical F1 pit-strategy replay, with timestamp-bounded data preparation, explainable pace modelling and sensitivity analysis. Evaluated three-lap same-stint pace forecasts on 309 future laps from Bahrain 2024, obtaining 0.519 s MAE versus a 0.639 s matched baseline; documented simulation assumptions and data limitations.

This describes the implemented first version. It does not claim live deployment, team employment, production use, validated strategy gains, reinforcement learning or private telemetry access. Existing application resumes have not been edited automatically.

## Data sources and attribution

- [OpenF1 documentation](https://openf1.org/docs/): historical endpoints and field definitions.
- [OpenF1 access and usage](https://openf1.org/): historical personal/educational access and usage terms.

Race data and raw caches are excluded from version control. Fetch from the source for personal research; software dependencies' licences do not confer rights to redistribute underlying F1 data or broadcast assets. No team marks, race video or driver headshots are included. The illustrative track motif is original and is not a circuit map. PitWall is independent and is not affiliated with Formula 1, FIA or any team.
