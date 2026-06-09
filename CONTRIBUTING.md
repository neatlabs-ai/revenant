# Contributing to REVENANT

Thanks for helping. The most valuable contributions are: new detectors, real-world
**false-positive / false-negative reports**, and capture-layer fixes for engines
or sites that misbehave.

## Setup

```bash
git clone https://github.com/<you>/revenant
cd revenant
pip install -e ".[dev]"
playwright install chromium      # only needed for live capture
```

## Running the tests

```bash
python tests/test_detectors.py   # plain runner, no deps
pytest -q                        # or pytest
```

The detection engine is tested entirely against **synthetic traces** in
`tests/fixtures.py` — no network or browser required. Live-capture smoke tests
are gated behind `REVENANT_LIVE_TESTS=1`.

## Writing a new detector

Detectors are small and self-contained. The pattern:

1. Subclass `Detector` in `revenant/detectors/your_vector.py`:

   ```python
   from .base import Detector
   from ..models import AuditInput, Finding
   from .. import admiralty

   class MyVectorDetector(Detector):
       vector = "my-vector"           # short machine code
       name = "Human readable name"
       severity_cap = "high"          # the most this vector can ever justify

       def run(self, audit: AuditInput) -> list[Finding]:
           # audit.fresh and audit.revisit are NetworkTraces.
           # Gate hard, then accumulate corroborating signals.
           ...
           return [Finding(...)]      # or [] when clean
   ```

2. Score honestly. Map detection-method strength to **reliability** (A–F) via
   `admiralty.reliability_for_method(...)` and corroboration count to
   **credibility** (1–6) via `admiralty.credibility_for_corroboration(...)`.
   Use `admiralty.confidence_to_severity(score, self.severity_cap)`.

3. Register it in `revenant/detectors/__init__.py` (`ALL_DETECTORS`).

4. Add **both** a positive and a negative fixture to `tests/fixtures.py` and a
   test asserting your detector fires on the first and stays silent on the
   second. A detector without a negative test will be rejected — false positives
   are the main failure mode for a privacy auditor.

## Principles

- **No overclaiming.** A heuristic is a `D`/`E` reliability, not an `A`. If you
  can't observe the full mechanical signature, say so in the rating.
- **Behaviour, not intent.** Detectors describe what was observed; they don't
  assert motive.
- **Cite the technique.** New vectors should link to the research/PoC they detect.

## Pull requests

Keep PRs focused. Run the test suite, describe what you changed, and note any
new thresholds and how you calibrated them.
