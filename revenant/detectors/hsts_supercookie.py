"""
REVENANT — HSTS supercookie detector (heuristic).

HSTS pins are per-host sticky state. A tracker can encode bits across a fan of
subdomains by pinning HSTS on some and not others, then reading which upgrade
to HTTPS on return. Fully confirming this needs control of the redirects, so
this detector is intentionally a soft (D-reliability) heuristic: it flags a
burst of distinct same-site subdomains being touched with HSTS headers /
http→https upgrades during initial load — the shape of an HSTS bit array.
"""

from __future__ import annotations

from .base import Detector
from ..models import AuditInput, Finding, _header
from .. import admiralty


class HSTSSupercookieDetector(Detector):
    vector = "hsts-supercookie"
    name = "HSTS pin supercookie (heuristic)"
    severity_cap = "medium"

    def run(self, audit: AuditInput) -> list[Finding]:
        site = audit.site
        subdomains = {}
        for r in audit.fresh.records:
            if r.site != site:
                continue
            sts = _header(r.response_headers, "strict-transport-security")
            upgraded = (r.scheme == "https" and r.redirected_from
                        and r.redirected_from.startswith("http://"))
            if sts or upgraded:
                subdomains.setdefault(r.host, {"sts": bool(sts), "upgrade": bool(upgraded)})

        n = len(subdomains)
        if n < 8:           # below ~8 bits this shape is unremarkable
            return []

        score = min(20 + n * 3, 70)   # capped — heuristic only
        corroboration = 1 + (1 if n >= 16 else 0)

        evidence = [f"{n} distinct same-site subdomains touched with HSTS / "
                    f"http→https upgrades during initial load — consistent with "
                    f"an HSTS bit array (~{n} bits)."]
        evidence += [f"  {h} (sts={d['sts']}, upgrade={d['upgrade']})"
                     for h, d in list(subdomains.items())[:12]]

        return [Finding(
            detector=self.name,
            vector=self.vector,
            title="Possible HSTS pin supercookie",
            description=(
                "A fan-out of subdomain HSTS state was exercised on load. This "
                "is the shape of an HSTS-pin supercookie, though it can also be "
                "benign infrastructure — treat as a lead, not proof."),
            reliability=admiralty.reliability_for_method("heuristic"),
            credibility=admiralty.credibility_for_corroboration(corroboration),
            confidence=score,
            severity=admiralty.confidence_to_severity(score, self.severity_cap),
            evidence=evidence,
            recommendations=[
                "Modern browsers cap/partition HSTS to limit this; confirm "
                "manually by diffing HSTS state before/after a wipe.",
            ],
            raw={"subdomains": subdomains},
        )]
