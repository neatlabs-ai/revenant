"""
REVENANT — favicon supercookie detector.

The mechanical signature of a favicon-cache supercookie (Strehle 2021 / UIC):

  1. On a fresh profile, the initial navigation runs through a chain of
     same-site HTTP redirects (301/302/303/307/308) with NO user interaction.
  2. Interleaved with those hops, the browser is steered to fetch favicons at
     a sequence of DISTINCT paths/subdomains — one probe per bit.
  3. The chain length sits in the log2(population) band: ~16–32 hops encodes
     65k–4B unique IDs. Eight bits is enough to be suspicious.
  4. The whole chain fires as a tight automated burst (~2s for 32 hops),
     before meaningful content render.
  5. CONFIRMER: on a warm revisit, the favicon probes are suppressed (served
     from disk cache / not re-requested). The server reads that cache state to
     reconstruct the ID — so the favicon fetch pattern *changes* between the
     fresh and warm loads while the redirect scaffold persists.

We gate on (1) and then accumulate corroboration from (2)–(5). The revisit
suppression (5) is the smoking gun that the cache is being used as a read
channel rather than for ordinary caching.
"""

from __future__ import annotations

from .base import Detector
from ..models import AuditInput, Finding, NetworkTrace, NetworkRecord
from .. import admiralty


# bit-count band where a redirect chain looks like an ID encoder
_BITS_STRONG = (16, 32)      # textbook range
_BITS_PLAUSIBLE = (8, 40)    # still suspicious
_MIN_CHAIN = 6               # below this it's almost certainly benign


class FaviconSupercookieDetector(Detector):
    vector = "favicon-supercookie"
    name = "Favicon-cache supercookie"
    severity_cap = "critical"

    def run(self, audit: AuditInput) -> list[Finding]:
        site = audit.site
        chain = self._navigation_redirect_chain(audit.fresh, site)
        chain_len = len(chain)

        # Gate: a same-site redirect chain on initial load.
        if chain_len < _MIN_CHAIN:
            return []

        fresh_probes = self._favicon_probes_during(audit.fresh, chain)
        # each distinct favicon ORIGIN+path is a separate cache slot = one bit
        distinct_targets = {(p.host, p.path) for p in fresh_probes}
        n_distinct = len(distinct_targets)

        # revisit suppression
        fresh_fav = len(audit.fresh.favicons)
        revisit_fav = len(audit.revisit.favicons)
        revisit_cached = sum(1 for r in audit.revisit.favicons if r.from_disk_cache)
        suppression = 0.0
        if fresh_fav > 0:
            suppression = max(0.0, (fresh_fav - revisit_fav) / fresh_fav)
        # cache-served favicons on revisit also count as suppression evidence
        if revisit_fav > 0:
            suppression = max(suppression, revisit_cached / revisit_fav)

        # timing burst
        burst_ms = self._chain_duration(chain)
        tight_burst = chain_len >= 2 and burst_ms <= (chain_len * 120 + 800)

        # --- score the signals ------------------------------------------------
        signals = []          # (name, weight, hit)
        score = 0

        # gate already passed — the chain itself
        in_strong = _BITS_STRONG[0] <= chain_len <= _BITS_STRONG[1]
        in_plausible = _BITS_PLAUSIBLE[0] <= chain_len <= _BITS_PLAUSIBLE[1]
        if in_strong:
            score += 30
        elif in_plausible:
            score += 22
        else:
            score += 12
        signals.append(("same-site redirect chain", chain_len, True))

        probe_ratio = (n_distinct / chain_len) if chain_len else 0
        probing = n_distinct >= 4 and probe_ratio >= 0.5
        if probing:
            score += 26
        elif n_distinct >= 2:
            score += 12
        signals.append(("per-hop favicon probing", n_distinct, probing))

        confirmed_suppression = suppression >= 0.5
        if confirmed_suppression:
            score += 30
        elif suppression >= 0.25:
            score += 14
        signals.append(("warm-revisit favicon suppression",
                        round(suppression, 2), confirmed_suppression))

        if tight_burst:
            score += 14
        signals.append(("automated timing burst", f"{int(burst_ms)}ms", tight_burst))

        score = min(score, 100)

        # corroboration = number of strong signals beyond the gate
        corroborating = sum(1 for s in (in_strong or in_plausible,
                                        probing, confirmed_suppression, tight_burst) if s)

        # method strength → reliability
        if probing and confirmed_suppression:
            strength = "signature"     # A
        elif probing or confirmed_suppression:
            strength = "strong"        # B
        else:
            strength = "partial"       # C
        reliability = admiralty.reliability_for_method(strength)
        credibility = admiralty.credibility_for_corroboration(corroborating)
        severity = admiralty.confidence_to_severity(score, self.severity_cap)

        evidence = [
            f"Initial navigation traversed {chain_len} same-site redirect "
            f"({chain[0].site}) hops before content render.",
            f"~2^{chain_len} addressable IDs from this chain length."
            if chain_len else "",
            f"{n_distinct} distinct favicon probe targets during the chain "
            f"(probe/hop ratio {probe_ratio:.2f}).",
            f"Fresh load fetched {fresh_fav} favicons; warm revisit fetched "
            f"{revisit_fav} ({revisit_cached} from disk cache) — "
            f"{suppression*100:.0f}% suppression.",
            f"Redirect chain completed in {int(burst_ms)}ms "
            f"({'burst' if tight_burst else 'not a tight burst'}).",
        ]
        evidence = [e for e in evidence if e]
        evidence += [f"  hop {i+1}: {r.status} {r.url}" for i, r in enumerate(chain[:40])]

        return [Finding(
            detector=self.name,
            vector=self.vector,
            title="Favicon-cache supercookie signature",
            description=(
                "The site steers a fresh browser through a long chain of same-"
                "site redirects while probing favicons at distinct paths, then "
                "reads which favicons are cached on return to reconstruct a "
                "persistent identifier. This survives cookie/cache clearing, "
                "incognito, VPNs and ad blockers on browsers that have not "
                "partitioned the favicon cache."
            ),
            reliability=reliability,
            credibility=credibility,
            confidence=score,
            severity=severity,
            evidence=evidence,
            recommendations=[
                "Treat this host as a persistent-tracking origin; isolate it in "
                "a dedicated container/profile or block it outright.",
                "Use a browser with cache partitioning (current Chromium, "
                "Safari) — the favicon cache is keyed to the top-level site "
                "there, which defeats this read channel.",
                "Force favicon revalidation / clear the favicon cache between "
                "sessions for this origin.",
                "If you operate the surrounding network, flag the redirect "
                "fan-out pattern at the proxy and strip the favicon probes.",
            ],
            raw={
                "chain_length": chain_len,
                "distinct_favicon_targets": n_distinct,
                "probe_ratio": round(probe_ratio, 3),
                "fresh_favicons": fresh_fav,
                "revisit_favicons": revisit_fav,
                "revisit_cached_favicons": revisit_cached,
                "suppression": round(suppression, 3),
                "burst_ms": int(burst_ms),
                "signals": [{"name": n, "value": v, "hit": h} for n, v, h in signals],
                # --- visualization payload ---
                "chain_hops": [{"status": r.status, "url": r.url, "host": r.host}
                               for r in chain[:48]],
                "favicon_probes": [{"url": p.url, "host": p.host,
                                    "cached": p.from_disk_cache}
                                   for p in fresh_probes[:48]],
            },
        )]

    # --- helpers --------------------------------------------------------------
    def _navigation_redirect_chain(self, trace: NetworkTrace, site: str):
        """Longest run of same-site document redirects starting at the target."""
        docs = sorted(
            (r for r in trace.records
             if r.resource_type in ("document", "") and r.is_redirect
             and r.site == site),
            key=lambda r: r.started_at,
        )
        return docs

    def _favicon_probes_during(self, trace: NetworkTrace, chain):
        if not chain:
            window = (0.0, float("inf"))
        else:
            start = min(c.started_at for c in chain)
            end = max(c.ended_at or c.started_at for c in chain)
            # favicons usually fire just after each hop; pad the window
            window = (start - 50, end + 1500)
        return [r for r in trace.favicons if window[0] <= r.started_at <= window[1]]

    def _chain_duration(self, chain) -> float:
        if len(chain) < 2:
            return 0.0
        start = min(c.started_at for c in chain)
        end = max((c.ended_at or c.started_at) for c in chain)
        return max(0.0, end - start)
