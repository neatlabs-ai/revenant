"""
Live-capture smoke test.

Skipped unless REVENANT_LIVE_TESTS=1 and Playwright (plus a browser) is
installed. This is the only test that touches the network and a real browser;
everything else runs on synthetic traces.

    REVENANT_LIVE_TESTS=1 pytest tests/test_smoke_capture.py
"""

import os
import pytest

if os.environ.get("REVENANT_LIVE_TESTS") != "1":
    pytest.skip("live capture disabled (set REVENANT_LIVE_TESTS=1)",
                allow_module_level=True)

pytest.importorskip("playwright")

from revenant.capture import capture
from revenant.engine import run_audit


def test_capture_benign_site_is_clean():
    """A vanilla site should capture cleanly and produce no critical finding."""
    audit = capture("https://example.com", settle_ms=1500, headless=True)
    assert audit.fresh.records, "no requests captured on fresh load"
    assert audit.revisit.records, "no requests captured on revisit"
    report = run_audit(audit)
    assert report.worst_severity in ("clean", "informational", "low"), \
        f"example.com unexpectedly flagged {report.worst_severity}"


def test_capture_returns_two_traces():
    audit = capture("https://example.org", settle_ms=1200, headless=True)
    assert audit.fresh.label == "fresh"
    assert audit.revisit.label == "revisit"
