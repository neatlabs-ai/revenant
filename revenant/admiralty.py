"""
REVENANT — Admiralty Code (NATO System) rating.

Findings are scored on two independent axes so they slot directly into an
intelligence-product format:

  Reliability of the *detection method*  (A best … F unknown)
      How deterministic is the signal we matched? A direct observation of the
      full mechanical signature is A; a single soft heuristic is D/E.

  Credibility of the *finding*  (1 best … 6 unknown)
      How many independent signals corroborate it? Four-of-four → Confirmed (1).

A composite confidence (0–100) is also emitted for sorting and gating.
"""

from __future__ import annotations

RELIABILITY = {
    "A": "Completely reliable",
    "B": "Usually reliable",
    "C": "Fairly reliable",
    "D": "Not usually reliable",
    "E": "Unreliable",
    "F": "Reliability cannot be judged",
}

CREDIBILITY = {
    1: "Confirmed by independent sources",
    2: "Probably true",
    3: "Possibly true",
    4: "Doubtful",
    5: "Improbable",
    6: "Truth cannot be judged",
}

SEVERITY_ORDER = ["informational", "low", "medium", "high", "critical"]


def reliability_for_method(method_strength: str) -> str:
    """method_strength: 'signature' | 'strong' | 'partial' | 'heuristic' | 'unknown'"""
    return {
        "signature": "A",   # full mechanical signature observed directly
        "strong": "B",      # most of the signature, directly observed
        "partial": "C",     # part of the signature observed
        "heuristic": "D",   # soft / indirect indicator only
        "unknown": "F",
    }.get(method_strength, "F")


def credibility_for_corroboration(signals_hit: int) -> int:
    """How many independent corroborating signals fired."""
    if signals_hit >= 4:
        return 1
    if signals_hit == 3:
        return 2
    if signals_hit == 2:
        return 3
    if signals_hit == 1:
        return 4
    return 6


def confidence_to_severity(confidence: int, vector_max: str = "high") -> str:
    """Map composite confidence onto a severity band, capped at the vector's
    intrinsic maximum (a benign-but-noteworthy vector never reads 'critical')."""
    if confidence >= 85:
        band = "critical"
    elif confidence >= 65:
        band = "high"
    elif confidence >= 45:
        band = "medium"
    elif confidence >= 25:
        band = "low"
    else:
        band = "informational"
    cap = SEVERITY_ORDER.index(vector_max)
    return SEVERITY_ORDER[min(SEVERITY_ORDER.index(band), cap)]


def describe(reliability: str, credibility: int) -> str:
    return f"{reliability}{credibility} — {RELIABILITY.get(reliability,'?')}; {CREDIBILITY.get(credibility,'?')}"
