"""REVENANT — command-line interface."""

from __future__ import annotations

import argparse
import json
import sys

from .engine import (run_audit, report_to_dict, audit_to_json, audit_from_json,
                     AuditReport)
from .report import render_console, render_html
from .admiralty import SEVERITY_ORDER

_EXIT = {"clean": 0, "informational": 0, "low": 0,
         "medium": 1, "high": 2, "critical": 2}


def _emit(report: AuditReport, args):
    if args.json:
        with open(args.json, "w") as fh:
            json.dump(report_to_dict(report), fh, indent=2)
        print(f"[+] JSON written  -> {args.json}", file=sys.stderr)
    if args.html:
        with open(args.html, "w") as fh:
            fh.write(render_html(report))
        print(f"[+] HTML written  -> {args.html}", file=sys.stderr)
    if not args.quiet:
        print(render_console(report, color=not args.no_color))


def cmd_audit(args):
    from .capture import capture     # lazy: needs Playwright
    print(f"[*] capturing {args.url} (fresh + warm revisit, engine={args.engine}) ...",
          file=sys.stderr)
    audit = capture(args.url, settle_ms=args.settle, headless=not args.headed,
                    engine=args.engine)
    if args.save_trace:
        with open(args.save_trace, "w") as fh:
            fh.write(audit_to_json(audit))
        print(f"[+] trace saved   -> {args.save_trace}", file=sys.stderr)
    report = run_audit(audit, engine=args.engine)
    _emit(report, args)
    return _EXIT[report.worst_severity]


def cmd_analyze(args):
    with open(args.trace) as fh:
        audit = audit_from_json(fh.read())
    report = run_audit(audit)
    _emit(report, args)
    return _EXIT[report.worst_severity]


def build_parser():
    p = argparse.ArgumentParser(
        prog="revenant",
        description="REVENANT — favicon supercookie & persistent-tracking auditor.")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", metavar="PATH", help="write JSON report")
    common.add_argument("--html", metavar="PATH", help="write HTML dossier")
    common.add_argument("--quiet", action="store_true", help="suppress console report")
    common.add_argument("--no-color", action="store_true", help="plain console output")

    a = sub.add_parser("audit", parents=[common],
                       help="capture a live URL and assess it")
    a.add_argument("url")
    a.add_argument("--engine", default="chromium",
                   choices=["chromium", "firefox", "webkit"])
    a.add_argument("--settle", type=int, default=2500,
                   help="ms to wait after DOMContentLoaded (default 2500)")
    a.add_argument("--headed", action="store_true", help="run with a visible browser")
    a.add_argument("--save-trace", metavar="PATH",
                   help="persist the raw capture for later --analyze")
    a.set_defaults(func=cmd_audit)

    n = sub.add_parser("analyze", parents=[common],
                       help="re-assess a saved trace (no browser needed)")
    n.add_argument("trace", help="path to a trace JSON from --save-trace")
    n.set_defaults(func=cmd_analyze)

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except RuntimeError as e:
        print(f"[!] {e}", file=sys.stderr)
        return 3
    except FileNotFoundError as e:
        print(f"[!] file not found: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
