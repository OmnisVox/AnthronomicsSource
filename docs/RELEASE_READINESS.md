# v0.2.0 release-readiness verdict

**Staging candidate: technically functional for local evaluation. Production: not ready, deployment prohibited.**

The original V8.10 engine produces API results with documented parity across 18 archived seeded runs. The local API supports validated jobs, progress, cancellation, persistence, export and replay. The Sites source contains a staging interface, but the cloud preview cannot reach a localhost Python process. A hosted, isolated staging backend and actual browser end-to-end test are not complete. The conventional baseline is uncalibrated, and several desired human outcomes have no engine variable. Rate controls are local and in memory; server request threads are unbounded. Do not attach the proposed production domains or give public users execution access.

Gates before production: owner-approved public artifact set; hosted staging runner with isolation and role-separated auth; durable queue/rate limit/backup and recovery; end-to-end desktop/tablet/mobile and accessibility checks; numerical parity on hosted service; interpretation and data calibration review; final owner production approval. Rollback retains Sites version 3 and the original v0.1.0 ZIP digest.

## v0.3.0 RC verdict

Candidate source is locally testable and ready for isolated Railway staging evaluation, but **not ready for production release**. Account sign-in, container build, hosted parity/performance, browser device QA, strong worker/network isolation and public authentication remain gates. Keep both proposed production domains unchanged.

## Bounded public simulator preview (2026-12-11)

This narrowly scoped preview adds public single-run submission, progress, and filtered result export, following the owner's request to publish the simulator on the garden domain. It does not make the staging API public, change the research site's domain, or remove calibration limitations. Public admissions have a persistent shared quota, a bounded queue, hashed result keys, and a retention window. It is not a multi-tenant production job service or a scale claim.

The later visitor-facing update adds a plain-language outcome scorecard and a source-backed daily hours-worked chart. Public runs can cover a full simulated year. Positive external automation targets in the visitor form use an explicit midpoint rollout; otherwise the archived configuration starts at day 90 and would be invisible on short runs. This changes public form inputs, not the engine or the saved runs.
