# Changelog

All notable changes to REVENANT are documented here. Format based on
[Keep a Changelog](https://keepachangelog.com/); this project aims to follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] — 2026-06-09

Initial public release.

### Added
- Two-pass capture (fresh profile + warm revisit) via Playwright, with CDP
  cache flags on Chromium and graceful fallback on Firefox/WebKit.
- Detection engine with five detectors:
  - `favicon-supercookie` — full mechanical signature (redirect chain + per-hop
    favicon probing + warm-revisit suppression confirmer).
  - `etag-supercookie` — high-entropy validator IDs echoed on revisit.
  - `bounce-tracking` — cross-site redirect hops.
  - `persistent-storage` — service workers / IndexedDB / localStorage IDs.
  - `hsts-supercookie` — HSTS pin fan-out heuristic.
- NATO Admiralty Code rating per finding (reliability A–F, credibility 1–6) plus
  a 0–100 composite confidence and severity banding.
- CLI: `audit` (live), `analyze` (saved trace, no browser), JSON/HTML output,
  CI-friendly exit codes.
- Web UI ("mission control"): live SSE capture progress, interactive findings,
  redirect-chain visualization with FRESH/REVISIT toggle, SQLite case history,
  one-click dossier/JSON export.
- Test suite over synthetic traces (no browser required) and a gated live-capture
  smoke test.

### Known limitations
- Detection thresholds are validated against synthetic traces; live calibration
  against real sites is in progress.
- The original favicon vector is largely mitigated by cache partitioning on
  current Chromium/Safari — standing value is the broader family and
  unpatched/webview targets.
