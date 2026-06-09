"""
REVENANT — cache-validator (ETag / Last-Modified) tracking detector.

Trackers can stash an identifier in an ETag: the server hands a unique ETag
to a new visitor, the browser caches it, and on return the browser echoes it
back via `If-None-Match`, getting a 304. The validator round-trips the ID
without any cookie. Ordinary caching does the same thing structurally, so the
tracking tell is a HIGH-ENTROPY, unique-looking ETag on a small / beacon-like
or third-party resource that is then echoed back on revisit.
"""

from __future__ import annotations

import math

from .base import Detector
from ..models import AuditInput, Finding, _header
from ..models import _HEX_TOKEN, _LONG_TOKEN
from .. import admiralty


def _entropy_bits(token: str) -> float:
    if not token:
        return 0.0
    from collections import Counter
    counts = Counter(token)
    n = len(token)
    h = -sum((c / n) * math.log2(c / n) for c in counts.values())
    return h * n  # total bits


class ETagTrackingDetector(Detector):
    vector = "etag-supercookie"
    name = "ETag / cache-validator tracking"
    severity_cap = "high"

    def run(self, audit: AuditInput) -> list[Finding]:
        site = audit.site
        suspects = []
        # ETags handed out on the fresh load that look like identifiers
        fresh_etags = {}
        for r in audit.fresh.records:
            tag = r.etag
            if not tag:
                continue
            looks_id = bool(_HEX_TOKEN.match(tag) or _LONG_TOKEN.match(tag)) \
                and _entropy_bits(tag) >= 48
            beaconish = (r.third_party_to(site)
                         or r.resource_type in ("xhr", "fetch", "image", "ping")
                         or any(w in r.url.lower()
                                for w in ("pixel", "beacon", "track", "tag", "id", "px")))
            if looks_id and beaconish:
                fresh_etags[r.url] = tag

        # confirm the validator round-trips on revisit
        echoed = []
        for r in audit.revisit.records:
            inm = _header(r.request_headers, "if-none-match").strip('"W/ ')
            if not inm:
                continue
            for url, tag in fresh_etags.items():
                if tag and (inm == tag or tag in inm):
                    echoed.append((url, tag, r.status))

        if not fresh_etags:
            return []

        confirmed = len(echoed) > 0
        score = 35 + min(len(fresh_etags), 4) * 6 + (35 if confirmed else 0)
        score = min(score, 100)
        corroboration = 1 + (1 if len(fresh_etags) > 1 else 0) + (2 if confirmed else 0)

        strength = "strong" if confirmed else "partial"
        reliability = admiralty.reliability_for_method(strength)
        credibility = admiralty.credibility_for_corroboration(corroboration)
        severity = admiralty.confidence_to_severity(score, self.severity_cap)

        evidence = [
            f"{len(fresh_etags)} high-entropy ETag(s) handed to a fresh client "
            f"on beacon-like / third-party resources.",
        ]
        evidence += [f"  ETag {tag[:24]}…  on {url}" for url, tag in list(fresh_etags.items())[:8]]
        if confirmed:
            evidence.append(
                f"{len(echoed)} of these were echoed back via If-None-Match on "
                f"revisit — the identifier round-tripped without a cookie.")
        else:
            evidence.append("Not observed echoed back on revisit (single-load "
                            "evidence only).")

        return [Finding(
            detector=self.name,
            vector=self.vector,
            title="ETag-based persistent identifier",
            description=(
                "A high-entropy cache validator (ETag) was issued to a fresh "
                "client on a tracking-shaped resource. ETags persist through "
                "cookie clearing and are echoed back automatically, letting a "
                "server re-identify the browser via the cache."),
            reliability=reliability,
            credibility=credibility,
            confidence=score,
            severity=severity,
            evidence=evidence,
            recommendations=[
                "Disable or partition the HTTP cache for this origin, or block "
                "the beacon resources outright.",
                "Browser-side: clearing site data must also evict validators — "
                "verify your privacy tooling does this, not just cookies.",
            ],
            raw={"fresh_etags": fresh_etags, "echoed": echoed},
        )]
