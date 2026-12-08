# Known limitations

- No calibrated conventional baseline or validated real-world performance claim.
- Static preview cannot execute arbitrary V8.10 configurations, pause/resume/single-step or persist visitor experiments.
- The separate historical visual tablet demo is a toy V8.5-inspired JS model, not the preserved Python engine.
- V8.10 short-run panel has 40 agents, 60 days and three seeds per cell; no full matched shock, recession, scarcity or transition panel.
- In the archived 70% and 100% automation V8.10 panel, `all_unmet_pc_day` and `all_wealth_gini_end` are absent/null; the interface displays unavailable rather than substituting zero. At 0%, investment-off has 1.1115 unmet hours/person/day even with approximately 99.6% aggregate essential fill.
- Several desired human outcomes, including individual deprivation duration, housing/food access, subgroup recovery and autonomy, lack a reliable displayed measure.
- Garden adapter is local-only, serial execution and data integrity tests are preliminary; public resource controls, admin login, backup, queue, cancellation and rate limits are not complete.
- Collaboration submission and custom-domain DNS are not configured. Private original archives remain outside the Site static root.
- Attached `Anthronomics_Publication_v0.2.zip.sha256` was unavailable as an attachment; the ZIP was independently retrieved and hashed. Re-upload the checksum file if comparison to the originally supplied digest is needed.

## v0.2.0 additions

- The live API works on localhost staging only. Cloud browser network isolation prevents direct QA of the combined staging page and local service.
- Site source includes a staging page, but the saved static Sites version cannot reach its loopback backend; the page must say unavailable there.
- The prototype's HTTP listener has unbounded request threads and in-memory per-IP rate history. It is not ready for Internet exposure.
- Only one experiment runs at a time; accepted jobs queue with eight waiting slots. Shutdown marks running jobs failed rather than resuming them.
- The optional shock/override controls cover a documented subset of engine parameters. Housing/food and individual autonomy measures remain absent. High-automation historic unmet/Gini fields can be null.
- The matched market and safety-net modes are illustrative, not empirically calibrated; two seeds do not support robust causal conclusions.

## ANTH-WORK-003A

- Railway staging account sign-in and provisioning were not completed; no hosted status, latency, resource usage, browser end-to-end execution or external recovery result can be claimed.
- Docker/Podman are unavailable in the execution environment; Dockerfile build and container isolation require verification on Railway or a Docker-capable runner.
- Sites is static; same-origin staging page works when hosted by the Python service, but saved Sites preview cannot directly execute remote jobs until an approved backend integration path exists.
- Shared staging bearer token, global quota and single SQLite volume are not public multi-user auth or distributed rate limiting. Python worker lacks a network namespace and read-only filesystem.
- The pure-market comparator is illustrative and not empirically calibrated; matched seeds and resources do not establish economic superiority.
