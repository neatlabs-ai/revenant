"""
REVENANT — core data models.

A "trace" is everything we observed during one page load: the ordered network
records plus the browser storage state at the end. The auditor captures two
traces of the same target — `fresh` (clean profile) and `revisit` (same warm
profile) — and the detectors reason over the pair.

These models are deliberately decoupled from Playwright so the detection engine
can be unit-tested against synthetic traces with no browser involved.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urlsplit


# --- a compact public-suffix heuristic ------------------------------------
# Full PSL is overkill for grouping redirect hops by site. This covers the
# common multi-label suffixes; everything else falls back to last-two-labels.
_MULTI_SUFFIXES = {
    "co.uk", "org.uk", "gov.uk", "ac.uk", "me.uk", "ltd.uk", "plc.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au",
    "co.nz", "co.jp", "or.jp", "ne.jp", "ac.jp", "go.jp",
    "com.br", "com.cn", "com.mx", "com.tr", "com.sg", "com.hk",
    "co.in", "co.za", "co.kr", "co.il", "com.ar", "com.tw",
    "gov.cn", "edu.cn", "org.cn", "net.cn",
}

_FAVICON_PATH = re.compile(r"/favicon\.(ico|png|gif|svg|jpg|jpeg|webp)$", re.I)
_HEX_TOKEN = re.compile(r"^[0-9a-fA-F]{16,}$")
_LONG_TOKEN = re.compile(r"^[A-Za-z0-9_\-]{20,}$")


def registrable_domain(host: str) -> str:
    """Best-effort eTLD+1. Heuristic, not a full PSL lookup — good enough to
    decide whether a redirect hop stays on the same site."""
    host = (host or "").lower().strip(".")
    if not host or _is_ip(host):
        return host
    labels = host.split(".")
    if len(labels) < 2:
        return host
    last_two = ".".join(labels[-2:])
    last_three = ".".join(labels[-3:]) if len(labels) >= 3 else ""
    if last_two in _MULTI_SUFFIXES and len(labels) >= 3:
        return ".".join(labels[-3:])
    return last_two


def _is_ip(host: str) -> bool:
    return bool(re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host)) or ":" in host


@dataclass
class NetworkRecord:
    """One request/response observed on the wire."""
    url: str
    method: str = "GET"
    status: int = 0
    resource_type: str = ""          # document, image, script, xhr, ...
    request_headers: dict = field(default_factory=dict)
    response_headers: dict = field(default_factory=dict)
    redirected_from: Optional[str] = None
    started_at: float = 0.0          # ms since navigation start
    ended_at: float = 0.0
    from_disk_cache: bool = False
    from_service_worker: bool = False

    # --- convenience views -------------------------------------------------
    @property
    def parts(self):
        return urlsplit(self.url)

    @property
    def host(self) -> str:
        return self.parts.hostname or ""

    @property
    def site(self) -> str:
        return registrable_domain(self.host)

    @property
    def path(self) -> str:
        return self.parts.path or "/"

    @property
    def scheme(self) -> str:
        return self.parts.scheme or ""

    @property
    def is_redirect(self) -> bool:
        return self.status in (301, 302, 303, 307, 308)

    @property
    def is_favicon(self) -> bool:
        if _FAVICON_PATH.search(self.path):
            return True
        # rel=icon resources routed as images with "favicon" in the name
        return self.resource_type == "image" and "favicon" in self.path.lower()

    @property
    def location(self) -> str:
        return _header(self.response_headers, "location")

    @property
    def etag(self) -> str:
        return _header(self.response_headers, "etag").strip('"W/ ')

    @property
    def cache_control(self) -> str:
        return _header(self.response_headers, "cache-control")

    def third_party_to(self, site: str) -> bool:
        return bool(self.site) and self.site != site


@dataclass
class StorageState:
    """End-of-load persistence surface, keyed by origin where relevant."""
    cookies: list = field(default_factory=list)               # [{name,domain,expires,...}]
    local_storage: dict = field(default_factory=dict)         # origin -> {k: v}
    session_storage: dict = field(default_factory=dict)
    indexed_db: dict = field(default_factory=dict)             # origin -> [db names]
    cache_storage: dict = field(default_factory=dict)          # origin -> [cache names]
    service_workers: list = field(default_factory=list)        # [scope urls]


@dataclass
class NetworkTrace:
    label: str                          # "fresh" | "revisit"
    target_url: str = ""
    final_url: str = ""
    records: list = field(default_factory=list)       # list[NetworkRecord]
    storage: StorageState = field(default_factory=StorageState)
    nav_started_at: float = 0.0
    dom_content_loaded_at: float = 0.0
    load_at: float = 0.0
    error: Optional[str] = None

    @property
    def site(self) -> str:
        host = urlsplit(self.target_url).hostname or ""
        return registrable_domain(host)

    @property
    def favicons(self):
        return [r for r in self.records if r.is_favicon]

    @property
    def redirects(self):
        return [r for r in self.records if r.is_redirect]


@dataclass
class AuditInput:
    target_url: str
    fresh: NetworkTrace
    revisit: NetworkTrace

    @property
    def site(self) -> str:
        return self.fresh.site or registrable_domain(
            urlsplit(self.target_url).hostname or "")


@dataclass
class Finding:
    detector: str
    vector: str                 # short machine code, e.g. "favicon-supercookie"
    title: str
    description: str
    reliability: str            # Admiralty A–F
    credibility: int            # Admiralty 1–6
    confidence: int             # 0–100 composite
    severity: str               # informational | low | medium | high | critical
    evidence: list = field(default_factory=list)
    recommendations: list = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    @property
    def admiralty(self) -> str:
        return f"{self.reliability}{self.credibility}"


def _header(headers: dict, name: str) -> str:
    if not headers:
        return ""
    name = name.lower()
    for k, v in headers.items():
        if k.lower() == name:
            return v if isinstance(v, str) else str(v)
    return ""
