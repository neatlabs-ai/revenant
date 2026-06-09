"""REVENANT detector tests. Run with pytest, or directly: python tests/test_detectors.py"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from revenant.engine import run_audit, report_to_dict, audit_to_json, audit_from_json
import tests.fixtures as fx


def _vectors(report):
    return {f.vector: f for f in report.findings}


def test_favicon_supercookie_fires_critical():
    r = run_audit(fx.favicon_supercookie(bits=24))
    v = _vectors(r)
    assert "favicon-supercookie" in v, "favicon supercookie not detected"
    f = v["favicon-supercookie"]
    assert f.severity == "critical", f"expected critical, got {f.severity}"
    assert f.reliability == "A", f"expected reliability A, got {f.reliability}"
    assert f.credibility == 1, f"expected credibility 1, got {f.credibility}"
    assert f.confidence >= 85, f"confidence too low: {f.confidence}"
    assert r.worst_severity == "critical"


def test_favicon_low_bits_still_flags_but_softer():
    r = run_audit(fx.favicon_supercookie(bits=8))
    f = _vectors(r).get("favicon-supercookie")
    assert f is not None, "8-bit chain should still flag"
    assert f.confidence >= 45


def test_benign_is_clean():
    r = run_audit(fx.benign())
    assert r.findings == [], f"benign site produced findings: {_vectors(r)}"
    assert r.worst_severity == "clean"


def test_etag_tracking_confirmed():
    r = run_audit(fx.etag_tracking())
    f = _vectors(r).get("etag-supercookie")
    assert f is not None, "ETag tracking not detected"
    assert "echoed" in str(f.raw), "echo confirmation missing"
    assert f.reliability in ("A", "B")


def test_persistent_storage_and_sw():
    r = run_audit(fx.persistent_storage())
    f = _vectors(r).get("persistent-storage")
    assert f is not None, "persistent storage not detected"
    assert any("service worker" in e.lower() for e in f.evidence)
    assert f.severity in ("low", "medium")   # capped at medium


def test_bounce_tracking():
    r = run_audit(fx.bounce_tracking())
    f = _vectors(r).get("bounce-tracking")
    assert f is not None, "bounce tracking not detected"
    # favicon detector must NOT fire on a cross-site chain
    assert "favicon-supercookie" not in _vectors(r)


def test_roundtrip_serialization():
    audit = fx.favicon_supercookie(bits=20)
    restored = audit_from_json(audit_to_json(audit))
    a = run_audit(audit)
    b = run_audit(restored)
    assert report_to_dict(a)["findings"][0]["vector"] == \
           report_to_dict(b)["findings"][0]["vector"]


def _run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  FAIL  {t.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            print(f"  ERROR {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(tests)} passed")
    return passed == len(tests)


if __name__ == "__main__":
    print("REVENANT detector tests\n" + "-" * 30)
    sys.exit(0 if _run_all() else 1)
