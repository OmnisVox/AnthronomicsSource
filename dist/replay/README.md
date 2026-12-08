# Anthronomics Starter Package

A standalone starter package containing the Anthronomics deterministic replay parser and web dashboard.

## Contents
- `index.html`, `styles.css`, `app.js`: Frontend dashboard for scrubbing simulation ticks, viewing agent telemetry, and plotting spatial coordinates.
- `scripts/parse_replay.py`: Python CSV-to-JSON parser implementing fail-closed validation (Ingestion Gate, Rejection Correlation, Acceptance Correlation, State Transition).
- `data/sample_replay.csv`: Sample simulation input data.
- `data/replay_data.json`: Pre-validated JSON output ready for the frontend.

## Quick Start
1. **Run the parser** (optional, JSON is pre-generated):
   ```bash
   python scripts/parse_replay.py data/sample_replay.csv data/replay_data.json
   ```
2. **View the dashboard**:
   - Open `index.html` directly in your browser (uses built-in fallback data), or
   - Serve locally so the browser can fetch `data/replay_data.json` dynamically:
     ```bash
     python -m http.server 8000
     ```
     Then visit `http://localhost:8000`.
