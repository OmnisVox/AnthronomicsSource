# Anthronomics — open agent-based simulation of a dual-ledger economic floor

Anthronomics is an open agent-based economic simulation of a dual-ledger economic floor — essentials provided in kind through a community fund alongside a market — tested head to head against a well-funded cash safety net across 12 matched seeds, with corrected 12-seed results. A universal basic income alternative for a post-scarcity economy: community ownership, cooperative economics, and an economic floor designed for automation displacement, with seedable runs and reproducible configs. Main site: [anthronomics.site](https://anthronomics.site). Apache 2.0.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25308504.svg)](https://doi.org/10.5281/zenodo.25308504)

Code and fixtures for [anthronomics.garden](https://anthronomics.garden/). The main research site is [anthronomics.site](https://anthronomics.site/), with code in [OmnisVox/Anthronomics](https://github.com/OmnisVox/Anthronomics).

Start with [Reproduce it or prove it wrong](reproduce/README.md). Run the recorded UI with `python3 -m http.server 8000 --directory dist`. Running the Python engine and reviewer challenge requires Python 3.12, without additional Python packages:

```sh
python3 reproduce/reproduce.py . --out observed.csv
```

The original EconoSim V8.10 engine is under `engine/EconSimV8_10_Package/`. The v0.3.0 release candidate includes a local staging runner; it is not approved for production deployment. Recorded results use synthetic assumptions and do not validate a real economy.

## Bounded public preview

The garden homepage links to `/live.html`, where visitors can run a new V8.10 Python simulation without a staging credential. Recorded laboratories are unchanged. The authenticated `/api/v1` staging API remains separate; do not embed or send its credential to the visitor page.

The public preview permits 12 accepted runs per rolling 24 hours across the service, at most two pending public jobs, and 10–60 people and 1–365 days per public job. It shares the existing single engine worker and process resource limits. A random per-run key kept in the page's tab is required to read results. Public results stop being accessible after 48 hours and expire from storage at startup or on a subsequent submission. A global quota is a safety cap for a small preview, not a guarantee of capacity per visitor. Set `ANTH_PUBLIC_RUNS=false` to stop new public submissions without changing the private API or the archive. Keep a single Railway replica with its persistent volume.

The public form takes policy targets in percentages and, for a positive automation target, sends an explicit rollout from day zero to the midpoint of the selected period. The private staging route keeps its existing contract.

Local verification: `python tests/public_preview.py`; optional browser test: `python tests/public_preview_browser.py` with Playwright Chromium installed. The preview uses synthetic assumptions and is not policy-calibrated.

The garden homepage opens directly to the live form and its quick-run button. The About page at `/about.html` keeps the recorded experiments, methodology, and archive. The standalone `/live.html` remains compatible. After editing that form, run `python scripts/sync_live_embed.py` to refresh the homepage. The replay uses six position-and-state samples per model day with the current 24-tick engine. Motion between samples is drawn for readability. It is not a complete transaction log. The accompanying work, essential-order and shortfall totals come from the engine. Only newly completed public runs recorded after the replay release contain those samples.

The homepage Visual Economy dashboard uses the public run's recorded engine trace and daily results. Activity links count residents in a sampled state, not transactions. The original illustrative animation appears on the homepage at `#original-animation`, using the same `visual.html` source with Garden light styling. Before a run the canvas shows the independent illustrative demo. A completed research run switches it to engine playback, using sampled positions and recorded daily outcomes. Secondary pages do not link to the standalone URL.

## How to cite

Todd Jr., R. E. (2026). *Anthronomics: an open agent-based simulation of a dual-ledger economy through automation* (Version v0.3.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25308504

GitHub's "Cite this repository" button gives the same citation in other formats. Results are synthetic model outputs under stated assumptions, not forecasts about real economies.
