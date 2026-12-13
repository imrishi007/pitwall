# PitWall

**Pit now, or stay out?** An explainable Formula 1 pit-strategy replay engine built with Python, FastAPI and React.

Freeze any lap of a completed race, compare two stop timings side by side, and inspect the evidence — pace model, tyre-age effects, sensitivity cases — that drives each recommendation.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.128+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.7+-F7931E?logo=scikit-learn&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

---

## Highlights

- **Timestamp-bounded data prep** — only laps completed before the freeze point enter fitting; no future leakage.
- **Explainable pace model** — ridge-regularised driver + compound offsets with observed tyre-age effects and configurable fuel correction.
- **Side-by-side strategy comparison** — immediate stop vs. delayed stop over a shared horizon, with nine slope-sensitivity cases.
- **Chronological evaluation** — forecasts scored against 309 held-out future laps (Bahrain 2024); no shuffled split or duplicate targets.
- **Full-stack local app** — React replay UI with charts, methodology screen and JSON export; FastAPI backend with OpenAPI docs.

## Results (Bahrain 2024)

| Metric | Value |
|---|---:|
| Scored future laps | 309 (held out, time-ordered) |
| Pace-model MAE | **0.519 s** |
| Flat-pace baseline MAE | **0.639 s** |
| Relative improvement | **18.8 %** |

> Single-session conditional results, not a cross-circuit benchmark. Full protocol and limitations documented in-app.

## Architecture

```
OpenF1 API ──► Raw cache + normalization
                    │
                    ▼
           Validated snapshot (SHA-256)
                    │
            ┌───────┴───────┐
            ▼               ▼
     Freeze at lap    Chronological
     completion       evaluation
            │               │
            ▼               ▼
      Pace model       Future-lap
      + scenarios      scoring
            │
            ▼
    FastAPI + React
       replay UI
```

## Project Structure

```
pitwall/
├── src/pitwall/
│   ├── openf1.py      # OpenF1 ingestion, caching, retries
│   ├── data.py         # Snapshot building, validation, hashing
│   ├── model.py        # Ridge pace model, tyre-age effects
│   ├── strategy.py     # Two-scenario simulation engine
│   ├── evaluate.py     # Chronological forecast evaluation
│   ├── api.py          # FastAPI routes
│   └── cli.py          # CLI: download, simulate, evaluate, serve
├── web/src/
│   ├── main.jsx        # React app — replay, evaluation, methodology
│   └── style.css       # Responsive UI styles
├── tests/              # Strategy, API and ingestion tests
├── pyproject.toml
└── Start-PitWall.ps1
```

## Quick Start

**Requirements:** Python 3.11+ · Node 20.19+ (for frontend build)

```bash
# Clone and set up
git clone https://github.com/imrishi007/pitwall.git
cd pitwall

# Backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Frontend
npm ci --prefix web
npm run build --prefix web

# Download a race and launch
python -m pitwall.cli download --year 2024 --event Bahrain
python -m pitwall.cli serve
```

Open **http://127.0.0.1:8765** · API docs at **/docs**

No API key needed — OpenF1 provides free historical data. After download, the app works fully offline.

## Usage

### CLI

```bash
# Run a strategy simulation
python -m pitwall.cli simulate \
  --session 2024-bahrain-9472 --driver VER \
  --after-lap 35 --compound SOFT \
  --wait-laps 3 --horizon 12 \
  --output output/bahrain-ver-lap35.json

# Evaluate pace forecasts
python -m pitwall.cli evaluate \
  --session 2024-bahrain-9472 \
  --output output/evaluation.json
```

### API

| Method | Route | Description |
|--------|-------|-------------|
| `GET`  | `/health` | Version and session count |
| `GET`  | `/api/sessions` | List cached races |
| `GET`  | `/api/sessions/{key}` | Provenance, drivers, lap counts |
| `POST` | `/api/simulate` | Run strategy comparison |
| `GET`  | `/api/evaluate/{key}` | Chronological pace evaluation |

## How It Works

1. **Ingest** — fetch laps, stints, pit stops and race-control flags from OpenF1; cache locally with bounded retries.
2. **Validate** — build a normalised race snapshot with SHA-256 fingerprint and source provenance; filter pit laps, interruptions and timing inconsistencies.
3. **Model** — estimate compound-specific pace-age effects from adjacent clean laps; fit ridge-regularised driver and compound offsets after removing tyre-age and fuel effects.
4. **Simulate** — project two equal-horizon stop timings (pit now vs. wait N laps), each paying one pit loss and tyre warm-up penalty; run nine sensitivity cases on pace-age slopes.
5. **Evaluate** — score forecasts chronologically on future laps not seen during fitting; compare against a matched flat-pace baseline on identical targets.

## Tests

```bash
# Backend
pytest -q

# Frontend (Edge on Windows / Chromium elsewhere)
npm run build --prefix web
npm run test:e2e --prefix web
```

## Known Boundaries

- Models dry compounds only; rejects unsupported compounds rather than inventing pace.
- No traffic interaction, weather, safety-car prediction, tyre inventory or full-race optimisation (yet).
- Alternative pit outcomes are unobserved — comparisons are model experiments, not ground truth.
- Not a live system; works with historical data for research and learning.

## Roadmap

- [ ] Ingest more dry races; report per-race performance with the same protocol
- [ ] Bootstrap / rolling residual analysis with interval coverage
- [ ] Traffic modelling, tyre inventory and race-wide constraints
- [ ] Rule-based and DP strategy baselines before attempting RL

## Data Sources

- [OpenF1](https://openf1.org/) — historical race data (free, personal/educational use)

Race data is fetched from source, not bundled. No team marks, broadcast assets or driver images are included. PitWall is independent and not affiliated with Formula 1, FIA or any team.

## Author

**Rishi Raval**
- GitHub: [@imrishi007](https://github.com/imrishi007)
- LinkedIn: [rishipraval07](https://linkedin.com/in/rishipraval07)
- Portfolio: [rishipraval.vercel.app](https://rishipraval.vercel.app)

---

Built because strategy calls are the most interesting decisions in motorsport, and I wanted to understand them with data.
