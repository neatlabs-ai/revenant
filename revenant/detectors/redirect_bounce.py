"""
REVENANT — redirect bounce-tracking detector.

Distinct from the favicon supercookie (which stays on one site), bounce
tracking routes the navigation THROUGH one or more third-party domains so the
tracker can set/read its own first-party storage in passing. Tell: navigation
redirect hops that cross to a different registrable domain — especially a
tracker-shaped one — and then return.
"""

from __future__ import annotations

from .base import Detector
from ..models import AuditInput, Finding
from .. import admiralty

_TRACKER_HINTS = (
    "doubleclick", "adsrvr", "rubicon", "criteo", "taboola", "outbrain",
    "branch", "appsflyer", "adjust", "bounce", "click", "track", "redirect",
    "go.", "r.", "t.co", "lnk", "smart", "pixel", "tag",
)


class RedirectBounceDetector(Detector):
    vector = "bounce-tracking"
    name = "Redirect bounce tracking"
    severity_cap = "high"

    def run(self, audit: AuditInput) -> list[Finding]:
        site = audit.site
        nav = sorted(
            (r for r in audit.fresh.records
             if r.resource_type in ("document", "") and r.is_redirect),
            key=lambda r: r.started_at,
        )
        cross = [r for r in nav if r.site and r.site != site]
        if not cross:
            return []

        tracker_shaped = [r for r in cross
                          if any(h in r.host.lower() for h in _TRACKER_HINTS)]
        n_cross_sites = len({r.site for r in cross})

        score = 30 + min(n_cross_sites, 3) * 10 + (20 if tracker_shaped else 0)
        score = min(score, 100)
        corroboration = 1 + (1 if n_cross_sites > 1 else 0) + (1 if tracker_shaped else 0)
        strength = "strong" if tracker_shaped else "partial"

        evidence = [f"Navigation bounced through {n_cross_sites} third-party "
                    f"domain(s) before reaching {site}."]
        evidence += [f"  {r.status} via {r.host} → {r.location or '(next hop)'}"
                     for r in cross[:12]]

        return [Finding(
            detector=self.name,
            vector=self.vector,
            title="Cross-site redirect bounce",
            description=(
                "The navigation was routed through third-party domain(s) mid-"
                "redirect. Bounce tracking uses this brief first-party context "
                "on the intermediary to set or read its own storage, stitching "
                "identity across otherwise-isolated sites."),
            reliability=admiralty.reliability_for_method(strength),
            credibility=admiralty.credibility_for_corroboration(corroboration),
            confidence=score,
            severity=admiralty.confidence_to_severity(score, self.severity_cap),
            evidence=evidence,
            recommendations=[
                "Enable bounce-tracking mitigations (Privacy Sandbox / ITP-style "
                "transient-origin storage purging) or block the intermediary.",
                "Route untrusted navigations through an isolated profile.",
            ],
            raw={"cross_site_hops": [r.url for r in cross]},
        )]
