"""REVENANT detector registry."""

from .favicon_supercookie import FaviconSupercookieDetector
from .etag_tracking import ETagTrackingDetector
from .redirect_bounce import RedirectBounceDetector
from .persistent_storage import PersistentStorageDetector
from .hsts_supercookie import HSTSSupercookieDetector

# Order = report order. Favicon supercookie leads.
ALL_DETECTORS = [
    FaviconSupercookieDetector(),
    ETagTrackingDetector(),
    RedirectBounceDetector(),
    PersistentStorageDetector(),
    HSTSSupercookieDetector(),
]

__all__ = ["ALL_DETECTORS"]
