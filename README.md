# Anthronomics simulator source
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
