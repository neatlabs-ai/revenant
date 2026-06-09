"""
REVENANT — persistent client-side storage detector.

Surfaces the storage that survives a cookie wipe: localStorage / IndexedDB /
CacheStorage / service workers carrying identifier-shaped values that are still
present on the warm revisit. Service workers are weighted highest — they are
active code that can rehydrate other storage and re-identify the client.
"""

from __future__ import annotations

import math

from .base import Detector
from ..models import AuditInput, Finding, StorageState
from .. import admiralty


def _id_shaped(value: str) -> bool:
    if not isinstance(value, str) or len(value) < 12:
        return False
    from collections import Counter
    c = Counter(value)
    n = len(value)
    h = -sum((k / n) * math.log2(k / n) for k in c.values()) * n
    return h >= 48


class PersistentStorageDetector(Detector):
    vector = "persistent-storage"
    name = "Persistent client storage"
    severity_cap = "medium"

    def run(self, audit: AuditInput) -> list[Finding]:
        s: StorageState = audit.revisit.storage
        findings_ev = []
        weight = 0

        id_ls = [(o, k) for o, kv in s.local_storage.items()
                 for k, v in kv.items() if _id_shaped(v)]
        if id_ls:
            weight += min(len(id_ls), 4) * 8
            findings_ev.append(f"{len(id_ls)} identifier-shaped localStorage "
                               f"value(s) persisted across revisit.")
            findings_ev += [f"  localStorage[{o}] :: {k}" for o, k in id_ls[:6]]

        idb = sum(len(v) for v in s.indexed_db.values())
        if idb:
            weight += min(idb, 4) * 6
            findings_ev.append(f"{idb} IndexedDB database(s) persisted.")

        if s.service_workers:
            weight += 30
            findings_ev.append(f"{len(s.service_workers)} active service "
                               f"worker(s) — can rehydrate identity in the "
                               f"background.")
            findings_ev += [f"  sw scope: {u}" for u in s.service_workers[:4]]

        caches = sum(len(v) for v in s.cache_storage.values())
        if caches:
            weight += min(caches, 4) * 4
            findings_ev.append(f"{caches} CacheStorage bucket(s) persisted.")

        if weight == 0:
            return []

        score = min(weight, 100)
        corroboration = sum(bool(x) for x in
                            (id_ls, idb, s.service_workers, caches))
        strength = "strong" if s.service_workers or id_ls else "heuristic"

        return [Finding(
            detector=self.name,
            vector=self.vector,
            title="Persistent client-side storage",
            description=(
                "Identifier-bearing client storage survived the simulated wipe "
                "/ revisit. Unlike cookies, these surfaces are often missed by "
                "casual 'clear history' actions and can re-establish identity."),
            reliability=admiralty.reliability_for_method(strength),
            credibility=admiralty.credibility_for_corroboration(corroboration),
            confidence=score,
            severity=admiralty.confidence_to_severity(score, self.severity_cap),
            evidence=findings_ev,
            recommendations=[
                "Use 'clear site data' (all storage), not just cookies, for "
                "this origin; unregister service workers explicitly.",
                "Prefer per-site containers so this storage cannot be read "
                "outside the site that set it.",
            ],
            raw={"id_localStorage": id_ls,
                 "indexeddb": idb,
                 "service_workers": s.service_workers,
                 "caches": caches},
        )]
