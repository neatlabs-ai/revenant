"""
REVENANT web — Flask mission control.

Run:
    python -m webapp.app           # http://127.0.0.1:7777
    REVENANT_PORT=8080 python -m webapp.app

Routes
    GET  /                         dashboard SPA
    POST /api/audit                {url,engine,settle} -> {job_id}  (live capture)
    GET  /api/audit/<job>/stream   SSE progress; final event carries report_id
    POST /api/analyze              upload a saved trace JSON -> {report_id}
    GET  /api/reports              history
    GET  /api/reports/<id>         full report JSON
    DELETE /api/reports/<id>       remove
    GET  /report/<id>.html         standalone HTML dossier
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
import uuid

# allow `python webapp/app.py` from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import (Flask, Response, jsonify, request, render_template,
                   stream_with_context, abort)

from revenant.engine import run_audit, report_to_dict, audit_from_json
from revenant.report import render_html_from_dict
from webapp import store

# --- job registry -------------------------------------------------------------
_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


def _new_job() -> str:
    jid = uuid.uuid4().hex[:12]
    with _JOBS_LOCK:
        _JOBS[jid] = {"q": queue.Queue(), "done": False,
                      "report_id": None, "error": None}
    return jid


def _push(jid, event, **data):
    with _JOBS_LOCK:
        job = _JOBS.get(jid)
    if job:
        job["q"].put({"event": event, **data})


def _run_audit_job(jid, url, engine, settle):
    from revenant.capture import capture     # lazy: needs Playwright

    def progress(phase, info):
        _push(jid, "progress", phase=phase, **info)

    try:
        audit = capture(url, settle_ms=settle, headless=True, engine=engine,
                        progress_cb=progress)
        report = run_audit(audit, engine=engine)
        rd = report_to_dict(report)
        rid = store.save_report(rd)
        with _JOBS_LOCK:
            _JOBS[jid]["report_id"] = rid
            _JOBS[jid]["done"] = True
        _push(jid, "done", report_id=rid, worst=rd["worst_severity"])
    except Exception as e:  # noqa: BLE001
        with _JOBS_LOCK:
            _JOBS[jid]["error"] = f"{type(e).__name__}: {e}"
            _JOBS[jid]["done"] = True
        _push(jid, "error", message=f"{type(e).__name__}: {e}")


def create_app():
    app = Flask(__name__)
    store.init_db()

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/api/audit")
    def api_audit():
        body = request.get_json(force=True, silent=True) or {}
        url = (body.get("url") or "").strip()
        if not url:
            return jsonify(error="url required"), 400
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        engine = body.get("engine", "chromium")
        settle = int(body.get("settle", 2500))
        jid = _new_job()
        t = threading.Thread(target=_run_audit_job,
                             args=(jid, url, engine, settle), daemon=True)
        t.start()
        return jsonify(job_id=jid, url=url)

    @app.get("/api/audit/<jid>/stream")
    def api_stream(jid):
        with _JOBS_LOCK:
            job = _JOBS.get(jid)
        if not job:
            abort(404)

        @stream_with_context
        def gen():
            yield "retry: 2000\n\n"
            while True:
                try:
                    msg = job["q"].get(timeout=30)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(msg)}\n\n"
                if msg["event"] in ("done", "error"):
                    break
        return Response(gen(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache",
                                 "X-Accel-Buffering": "no"})

    @app.post("/api/analyze")
    def api_analyze():
        # accept an uploaded trace file or a raw JSON body
        raw = None
        if "file" in request.files:
            raw = request.files["file"].read().decode("utf-8", "replace")
        else:
            raw = request.get_data(as_text=True)
        if not raw:
            return jsonify(error="no trace provided"), 400
        try:
            audit = audit_from_json(raw)
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"invalid trace: {e}"), 400
        report = run_audit(audit)
        rd = report_to_dict(report)
        rid = store.save_report(rd)
        return jsonify(report_id=rid, worst=rd["worst_severity"])

    @app.get("/api/reports")
    def api_reports():
        return jsonify(store.list_reports())

    @app.get("/api/reports/<int:rid>")
    def api_report(rid):
        rd = store.get_report(rid)
        if not rd:
            abort(404)
        return jsonify(rd)

    @app.delete("/api/reports/<int:rid>")
    def api_delete(rid):
        store.delete_report(rid)
        return jsonify(ok=True)

    @app.get("/report/<int:rid>.html")
    def report_html(rid):
        rd = store.get_report(rid)
        if not rd:
            abort(404)
        return render_html_from_dict(rd)

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("REVENANT_PORT", "7777"))
    print(f"\n  REVENANT mission control  ->  http://127.0.0.1:{port}\n")
    app.run(host="127.0.0.1", port=port, threaded=True, debug=False)
