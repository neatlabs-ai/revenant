"""REVENANT — audit engine: run detectors, assemble + (de)serialize reports."""

from __future__ import annotations

import dataclasses
import datetime as _dt
import json

from .models import (AuditInput, NetworkTrace, NetworkRecord, StorageState,
                     Finding)
from .detectors import ALL_DETECTORS
from .admiralty import SEVERITY_ORDER, describe


@dataclasses.dataclass
class AuditReport:
    target: str
    final_url: str
    generated_at: str
    findings: list                      # list[Finding] sorted worst-first
    fresh_summary: dict
    revisit_summary: dict
    engine: str = "chromium"
    notes: list = dataclasses.field(default_factory=list)

    @property
    def worst_severity(self) -> str:
        if not self.findings:
            return "clean"
        return max((f.severity for f in self.findings),
                   key=lambda s: SEVERITY_ORDER.index(s))

    @property
    def verdict(self) -> str:
        ws = self.worst_severity
        return {
            "clean": "No persistent-tracking signatures detected.",
            "informational": "Trace artifacts noted; no tracking confirmed.",
            "low": "Weak persistence indicators present.",
            "medium": "Persistent-tracking behaviour likely.",
            "high": "Persistent-tracking behaviour detected.",
            "critical": "Active supercookie tracking detected.",
        }[ws]


def _summary(trace: NetworkTrace) -> dict:
    return {
        "requests": len(trace.records),
        "redirects": len(trace.redirects),
        "favicons": len(trace.favicons),
        "favicons_from_cache": sum(1 for r in trace.favicons if r.from_disk_cache),
        "service_workers": len(trace.storage.service_workers),
        "cookies": len(trace.storage.cookies),
        "error": trace.error,
    }


def run_audit(audit: AuditInput, engine: str = "chromium") -> AuditReport:
    findings: list[Finding] = []
    notes = []
    for det in ALL_DETECTORS:
        try:
            findings.extend(det.run(audit))
        except Exception as e:  # noqa: BLE001
            notes.append(f"detector {det.name} errored: {type(e).__name__}: {e}")

    findings.sort(key=lambda f: (SEVERITY_ORDER.index(f.severity), f.confidence),
                  reverse=True)

    return AuditReport(
        target=audit.target_url,
        final_url=audit.fresh.final_url or audit.target_url,
        generated_at=_dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        findings=findings,
        fresh_summary=_summary(audit.fresh),
        revisit_summary=_summary(audit.revisit),
        engine=engine,
        notes=notes,
    )


# --- (de)serialization --------------------------------------------------------

def trace_to_dict(t: NetworkTrace) -> dict:
    d = dataclasses.asdict(t)
    return d


def trace_from_dict(d: dict) -> NetworkTrace:
    records = [NetworkRecord(**r) for r in d.get("records", [])]
    storage = StorageState(**d.get("storage", {}))
    return NetworkTrace(
        label=d.get("label", ""),
        target_url=d.get("target_url", ""),
        final_url=d.get("final_url", ""),
        records=records,
        storage=storage,
        nav_started_at=d.get("nav_started_at", 0.0),
        dom_content_loaded_at=d.get("dom_content_loaded_at", 0.0),
        load_at=d.get("load_at", 0.0),
        error=d.get("error"),
    )


def audit_to_json(audit: AuditInput) -> str:
    return json.dumps({
        "target_url": audit.target_url,
        "fresh": trace_to_dict(audit.fresh),
        "revisit": trace_to_dict(audit.revisit),
    }, indent=2)


def audit_from_json(text: str) -> AuditInput:
    d = json.loads(text)
    return AuditInput(
        target_url=d["target_url"],
        fresh=trace_from_dict(d["fresh"]),
        revisit=trace_from_dict(d["revisit"]),
    )


def report_to_dict(r: AuditReport) -> dict:
    return {
        "target": r.target,
        "final_url": r.final_url,
        "generated_at": r.generated_at,
        "engine": r.engine,
        "verdict": r.verdict,
        "worst_severity": r.worst_severity,
        "fresh_summary": r.fresh_summary,
        "revisit_summary": r.revisit_summary,
        "notes": r.notes,
        "findings": [
            {
                "detector": f.detector,
                "vector": f.vector,
                "title": f.title,
                "admiralty": f.admiralty,
                "admiralty_long": describe(f.reliability, f.credibility),
                "reliability": f.reliability,
                "credibility": f.credibility,
                "confidence": f.confidence,
                "severity": f.severity,
                "description": f.description,
                "evidence": f.evidence,
                "recommendations": f.recommendations,
                "raw": f.raw,
            }
            for f in r.findings
        ],
    }
