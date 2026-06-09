"""
REVENANT — capture layer (Playwright).

Loads the target twice through a *persistent* context so the second load sees a
warm cache:

    fresh   = launch into an empty user-data dir, record everything
    revisit = relaunch the SAME dir, record again

The diff between the two is what the favicon / ETag / storage detectors key on.

On Chromium we attach a CDP session to read `fromDiskCache` / `fromServiceWorker`
per response — that flag is the cleanest signal of "served from cache, not
re-requested". Other engines fall back to event-only capture.

Playwright is imported lazily so the detection engine and its tests run with no
browser installed.
"""

from __future__ import annotations

import shutil
import tempfile
import time

from .models import AuditInput, NetworkTrace, NetworkRecord, StorageState


_STORAGE_JS = r"""
() => {
  const out = {local: {}, session: {}, idb: [], caches: [], sw: []};
  try { for (let i=0;i<localStorage.length;i++){const k=localStorage.key(i);
        out.local[k]=localStorage.getItem(k);} } catch(e){}
  try { for (let i=0;i<sessionStorage.length;i++){const k=sessionStorage.key(i);
        out.session[k]=sessionStorage.getItem(k);} } catch(e){}
  return out;
}
"""

_ASYNC_PROBE_JS = r"""
async () => {
  const out = {idb: [], caches: [], sw: []};
  try { if (indexedDB.databases) {
        const dbs = await indexedDB.databases();
        out.idb = dbs.map(d => d.name).filter(Boolean); } } catch(e){}
  try { if (window.caches) { out.caches = await caches.keys(); } } catch(e){}
  try { if (navigator.serviceWorker) {
        const regs = await navigator.serviceWorker.getRegistrations();
        out.sw = regs.map(r => (r.active && r.active.scriptURL) || r.scope); } } catch(e){}
  return out;
}
"""


def _record_from_response(response, started_at, ended_at, cache_flags) -> NetworkRecord:
    req = response.request
    redirected_from = None
    try:
        rf = req.redirected_from
        redirected_from = rf.url if rf else None
    except Exception:
        pass
    flags = cache_flags.get(response.url, {})
    try:
        resp_headers = response.headers
    except Exception:
        resp_headers = {}
    try:
        req_headers = req.headers
    except Exception:
        req_headers = {}
    return NetworkRecord(
        url=response.url,
        method=req.method,
        status=response.status,
        resource_type=req.resource_type,
        request_headers=req_headers,
        response_headers=resp_headers,
        redirected_from=redirected_from,
        started_at=started_at,
        ended_at=ended_at,
        from_disk_cache=flags.get("from_disk_cache", False),
        from_service_worker=flags.get("from_service_worker", False),
    )


def _capture_once(p, user_data_dir, url, label, settle_ms, headless, engine,
                  emit=None) -> NetworkTrace:
    def _emit(phase, **info):
        if emit:
            emit(phase, label=label, **info)
    browser_type = getattr(p, engine)
    ctx = browser_type.launch_persistent_context(user_data_dir, headless=headless)
    trace = NetworkTrace(label=label, target_url=url)
    starts = {}
    cache_flags = {}

    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    # CDP cache flags (Chromium only)
    if engine == "chromium":
        try:
            cdp = ctx.new_cdp_session(page)
            cdp.send("Network.enable")

            def _on_resp(params):
                r = params.get("response", {})
                if r.get("url"):
                    cache_flags[r["url"]] = {
                        "from_disk_cache": bool(r.get("fromDiskCache")),
                        "from_service_worker": bool(r.get("fromServiceWorker")),
                    }
            cdp.on("Network.responseReceived", _on_resp)
        except Exception:
            pass

    t0 = time.time()

    def _on_request(request):
        starts[request] = (time.time() - t0) * 1000.0

    def _on_response(response):
        now = (time.time() - t0) * 1000.0
        start = starts.get(response.request, now)
        try:
            trace.records.append(
                _record_from_response(response, start, now, cache_flags))
            n = len(trace.records)
            if n % 5 == 0:
                _emit("progress", requests=n,
                      favicons=sum(1 for r in trace.records if r.is_favicon),
                      redirects=sum(1 for r in trace.records if r.is_redirect))
        except Exception:
            pass

    page.on("request", _on_request)
    page.on("response", _on_response)

    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
        trace.dom_content_loaded_at = (time.time() - t0) * 1000.0
        if resp:
            trace.final_url = resp.url
        page.wait_for_timeout(settle_ms)
        trace.load_at = (time.time() - t0) * 1000.0
        if not trace.final_url:
            trace.final_url = page.url
    except Exception as e:  # noqa: BLE001
        trace.error = f"{type(e).__name__}: {e}"

    # storage state
    storage = StorageState()
    try:
        sync = page.evaluate(_STORAGE_JS)
        origin = page.url
        storage.local_storage = {origin: sync.get("local", {})}
        storage.session_storage = {origin: sync.get("session", {})}
    except Exception:
        pass
    try:
        asyncp = page.evaluate(_ASYNC_PROBE_JS)
        origin = page.url
        storage.indexed_db = {origin: asyncp.get("idb", [])}
        storage.cache_storage = {origin: asyncp.get("caches", [])}
        storage.service_workers = asyncp.get("sw", [])
    except Exception:
        pass
    try:
        storage.cookies = ctx.cookies()
    except Exception:
        pass
    trace.storage = storage

    ctx.close()
    return trace


def capture(url, settle_ms=2500, headless=True, engine="chromium",
            progress_cb=None) -> AuditInput:
    """Run the fresh + warm-revisit capture and return an AuditInput.

    progress_cb(phase: str, info: dict) is called at phase boundaries and
    periodically with live request counts, for UI streaming.
    """
    def emit(phase, **info):
        if progress_cb:
            try:
                progress_cb(phase, info)
            except Exception:
                pass

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "Playwright is not installed. Run:\n"
            "    pip install playwright && playwright install chromium"
        ) from e

    user_data_dir = tempfile.mkdtemp(prefix="revenant-profile-")
    try:
        with sync_playwright() as p:
            emit("fresh-start", engine=engine)
            fresh = _capture_once(p, user_data_dir, url, "fresh",
                                  settle_ms, headless, engine, emit)
            emit("fresh-done", requests=len(fresh.records),
                 favicons=len(fresh.favicons), redirects=len(fresh.redirects))
            emit("revisit-start")
            revisit = _capture_once(p, user_data_dir, url, "revisit",
                                    settle_ms, headless, engine, emit)
            emit("revisit-done", requests=len(revisit.records),
                 favicons=len(revisit.favicons))
        emit("analyzing")
        return AuditInput(target_url=url, fresh=fresh, revisit=revisit)
    finally:
        shutil.rmtree(user_data_dir, ignore_errors=True)
