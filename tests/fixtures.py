"""Synthetic NetworkTrace fixtures — no browser required.

Each builder returns an AuditInput modelling a known scenario so the detection
engine can be validated deterministically.
"""

from __future__ import annotations

from revenant.models import (AuditInput, NetworkTrace, NetworkRecord,
                             StorageState)


def _doc_redirect(url, t, nxt):
    return NetworkRecord(url=url, status=302, resource_type="document",
                         response_headers={"location": nxt},
                         started_at=t, ended_at=t + 25)


def _favicon(url, t, cached=False):
    return NetworkRecord(url=url, status=200, resource_type="image",
                         started_at=t, ended_at=t + 15, from_disk_cache=cached)


# --- 1. favicon supercookie ---------------------------------------------------

def favicon_supercookie(bits=24) -> AuditInput:
    target = "https://example.com/"
    fresh = NetworkTrace("fresh", target, final_url="https://example.com/home")
    revisit = NetworkTrace("revisit", target, final_url="https://example.com/home")

    for i in range(bits):
        t = i * 60.0
        nxt = f"https://track.example.com/r/{i+1}"
        fresh.records.append(_doc_redirect(f"https://track.example.com/r/{i}", t, nxt))
        fresh.records.append(_favicon(f"https://n{i}.example.com/favicon.ico", t + 35))
        # revisit: same redirect scaffold, favicons now served from cache
        revisit.records.append(_doc_redirect(f"https://track.example.com/r/{i}", t, nxt))
        revisit.records.append(_favicon(f"https://n{i}.example.com/favicon.ico",
                                        t + 35, cached=True))

    fresh.records.append(NetworkRecord(url="https://example.com/home", status=200,
                                       resource_type="document",
                                       started_at=bits * 60 + 40))
    revisit.records.append(NetworkRecord(url="https://example.com/home", status=200,
                                         resource_type="document",
                                         started_at=bits * 60 + 40))
    return AuditInput(target, fresh, revisit)


# --- 2. benign site -----------------------------------------------------------

def benign() -> AuditInput:
    target = "https://example.org/"
    def build(label, cached):
        tr = NetworkTrace(label, target, final_url=target)
        tr.records += [
            NetworkRecord(url=target, status=200, resource_type="document", started_at=0),
            NetworkRecord(url="https://example.org/app.js", status=200,
                          resource_type="script", started_at=40),
            NetworkRecord(url="https://example.org/style.css", status=200,
                          resource_type="stylesheet", started_at=55),
            _favicon("https://example.org/favicon.ico", 70, cached=cached),
        ]
        tr.storage = StorageState(cookies=[{"name": "sid", "domain": "example.org"}])
        return tr
    return AuditInput(target, build("fresh", False), build("revisit", True))


# --- 3. ETag tracking ---------------------------------------------------------

def etag_tracking() -> AuditInput:
    target = "https://shop.test/"
    etag = "9f2a8b1c4d6e0f3a7b5c2d9e1f4a8c0b"   # 32 hex, high entropy
    fresh = NetworkTrace("fresh", target, final_url=target)
    fresh.records += [
        NetworkRecord(url=target, status=200, resource_type="document", started_at=0),
        NetworkRecord(url="https://px.tracker.io/p?id=new", status=200,
                      resource_type="image",
                      response_headers={"etag": f'"{etag}"',
                                        "cache-control": "max-age=31536000"},
                      started_at=50),
    ]
    revisit = NetworkTrace("revisit", target, final_url=target)
    revisit.records += [
        NetworkRecord(url=target, status=200, resource_type="document", started_at=0),
        NetworkRecord(url="https://px.tracker.io/p?id=new", status=304,
                      resource_type="image",
                      request_headers={"if-none-match": f'"{etag}"'},
                      started_at=50),
    ]
    return AuditInput(target, fresh, revisit)


# --- 4. persistent storage / service worker -----------------------------------

def persistent_storage() -> AuditInput:
    target = "https://app.test/"
    fresh = NetworkTrace("fresh", target, final_url=target)
    fresh.records.append(NetworkRecord(url=target, status=200,
                                       resource_type="document"))
    revisit = NetworkTrace("revisit", target, final_url=target)
    revisit.records.append(NetworkRecord(url=target, status=200,
                                         resource_type="document"))
    revisit.storage = StorageState(
        local_storage={target: {"uid": "X7kP2qLm9Zr4Ts8Wv1Yb6Nc"}},
        service_workers=["https://app.test/sw.js"],
        indexed_db={target: ["__keyval"]},
    )
    return AuditInput(target, fresh, revisit)


# --- 5. bounce tracking -------------------------------------------------------

def bounce_tracking() -> AuditInput:
    target = "https://news.test/"
    fresh = NetworkTrace("fresh", target, final_url=target)
    fresh.records += [
        NetworkRecord(url="https://news.test/click", status=302,
                      resource_type="document",
                      response_headers={"location": "https://go.doubleclick.net/x"},
                      started_at=0, ended_at=20),
        NetworkRecord(url="https://go.doubleclick.net/x", status=302,
                      resource_type="document",
                      response_headers={"location": "https://news.test/article"},
                      started_at=25, ended_at=45),
        NetworkRecord(url="https://news.test/article", status=200,
                      resource_type="document", started_at=60),
    ]
    revisit = NetworkTrace("revisit", target, final_url=target)
    revisit.records.append(NetworkRecord(url="https://news.test/article",
                                         status=200, resource_type="document"))
    return AuditInput(target, fresh, revisit)
