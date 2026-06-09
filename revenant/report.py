"""REVENANT — report renderers (console + HTML dossier)."""

from __future__ import annotations

import html

from .engine import AuditReport, report_to_dict
from .admiralty import RELIABILITY, CREDIBILITY


_SEV_COLOR = {
    "critical": "#ff3b3b", "high": "#ff7a18", "medium": "#f5a623",
    "low": "#c8d44e", "informational": "#7d8590", "clean": "#3fb950",
}
_SEV_ANSI = {
    "critical": "\033[97;41m", "high": "\033[30;48;5;208m",
    "medium": "\033[30;43m", "low": "\033[30;42m",
    "informational": "\033[37;100m", "clean": "\033[30;42m",
}
_RESET = "\033[0m"


# --- console ------------------------------------------------------------------

def render_console(r: AuditReport, color=True) -> str:
    def tag(sev):
        label = f" {sev.upper()} "
        if color and sev in _SEV_ANSI:
            return f"{_SEV_ANSI[sev]}{label}{_RESET}"
        return f"[{label.strip()}]"

    L = []
    L.append("=" * 72)
    L.append("  REVENANT // persistent-tracking auditor")
    L.append("=" * 72)
    L.append(f"  target   : {r.target}")
    if r.final_url and r.final_url != r.target:
        L.append(f"  resolved : {r.final_url}")
    L.append(f"  engine   : {r.engine}    captured: {r.generated_at}")
    L.append(f"  verdict  : {tag(r.worst_severity)}  {r.verdict}")
    L.append("-" * 72)
    fs, rs = r.fresh_summary, r.revisit_summary
    L.append(f"  load diff (fresh -> revisit):")
    L.append(f"    requests {fs['requests']:>4} -> {rs['requests']:<4}   "
             f"redirects {fs['redirects']:>3} -> {rs['redirects']:<3}")
    L.append(f"    favicons {fs['favicons']:>4} -> {rs['favicons']:<4}   "
             f"(from cache on revisit: {rs['favicons_from_cache']})")
    L.append(f"    service-workers {rs['service_workers']}   "
             f"cookies {fs['cookies']} -> {rs['cookies']}")
    for n in (fs.get("error"), rs.get("error")):
        if n:
            L.append(f"    ! capture note: {n}")
    L.append("-" * 72)

    if not r.findings:
        L.append("  No persistent-tracking signatures detected.")
        L.append("=" * 72)
        return "\n".join(L)

    L.append(f"  FINDINGS: {len(r.findings)}")
    L.append("")
    for i, f in enumerate(r.findings, 1):
        L.append(f"  [{i}] {tag(f.severity)} {f.title}   "
                 f"<{f.vector}>")
        L.append(f"      Admiralty {f.admiralty}  "
                 f"({RELIABILITY[f.reliability]}; {CREDIBILITY[f.credibility]})"
                 f"  · confidence {f.confidence}/100")
        # wrap description
        L.append(f"      {f.description}")
        L.append("      evidence:")
        for e in f.evidence:
            L.append(f"        - {e}")
        L.append("      recommendations:")
        for rec in f.recommendations:
            L.append(f"        > {rec}")
        L.append("")
    L.append("=" * 72)
    return "\n".join(L)


# --- HTML ---------------------------------------------------------------------

_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>REVENANT // {target}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Oswald:wght@300;500;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{{
  --bg:#0a0b0d; --panel:#111317; --panel2:#15181d; --line:#23272e;
  --ink:#e6e9ee; --dim:#8b93a0; --amber:#f5a623; --amber2:#ffcd6b;
  --crit:#ff3b3b; --high:#ff7a18; --med:#f5a623; --low:#c8d44e;
  --info:#7d8590; --clean:#3fb950;
}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);
  font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:14px;
  line-height:1.55;
  background-image:repeating-linear-gradient(0deg,transparent,transparent 3px,rgba(255,255,255,.012) 3px,rgba(255,255,255,.012) 4px);}}
.wrap{{max-width:1000px;margin:0 auto;padding:0 22px 80px}}
.banner{{background:repeating-linear-gradient(45deg,#1a1c22,#1a1c22 12px,#16181d 12px,#16181d 24px);
  border-bottom:1px solid var(--line);text-align:center;
  font-family:'Oswald';letter-spacing:.42em;font-size:11px;color:var(--amber);
  padding:7px;text-transform:uppercase}}
header{{padding:40px 0 26px;border-bottom:1px solid var(--line)}}
.mark{{font-family:'Oswald';font-weight:700;font-size:64px;line-height:.9;
  letter-spacing:.06em;margin:0;color:var(--ink)}}
.mark span{{color:var(--amber)}}
.sub{{color:var(--dim);font-size:12px;letter-spacing:.32em;text-transform:uppercase;margin-top:4px}}
.meta{{margin-top:26px;display:grid;grid-template-columns:max-content 1fr;
  gap:4px 18px;font-size:13px}}
.meta dt{{color:var(--dim)}}
.meta dd{{margin:0;word-break:break-all}}
.verdict{{margin-top:24px;display:flex;align-items:center;gap:14px;
  padding:16px 18px;border:1px solid var(--line);background:var(--panel);
  border-left-width:4px}}
.verdict .pill{{font-family:'Oswald';font-weight:700;letter-spacing:.14em;
  padding:6px 14px;font-size:13px;text-transform:uppercase;color:#0a0b0d}}
.verdict .txt{{font-size:15px}}
.diff{{margin:30px 0;border:1px solid var(--line);background:var(--panel)}}
.diff h2,section h2{{font-family:'Oswald';font-weight:500;letter-spacing:.22em;
  text-transform:uppercase;font-size:13px;color:var(--amber);margin:0;
  padding:12px 18px;border-bottom:1px solid var(--line);background:var(--panel2)}}
.diffgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
  gap:1px;background:var(--line)}}
.cell{{background:var(--panel);padding:16px 18px}}
.cell .k{{color:var(--dim);font-size:11px;letter-spacing:.14em;text-transform:uppercase}}
.cell .v{{font-family:'Oswald';font-size:28px;font-weight:500;margin-top:4px}}
.cell .v small{{font-family:'IBM Plex Mono';font-size:13px;color:var(--dim);font-weight:400}}
.findings{{margin-top:40px}}
.f{{border:1px solid var(--line);background:var(--panel);margin-bottom:22px;
  border-left-width:4px}}
.f-head{{padding:18px 20px;display:flex;flex-wrap:wrap;gap:12px;align-items:baseline;
  border-bottom:1px solid var(--line)}}
.f-title{{font-family:'Oswald';font-weight:500;font-size:21px;letter-spacing:.02em;flex:1 1 320px}}
.sev{{font-family:'Oswald';font-weight:700;letter-spacing:.12em;font-size:12px;
  padding:5px 11px;color:#0a0b0d;text-transform:uppercase}}
.vec{{color:var(--dim);font-size:12px}}
.adm{{display:flex;gap:16px;flex-wrap:wrap;padding:14px 20px;background:var(--panel2);
  border-bottom:1px solid var(--line);font-size:12px}}
.adm .chip{{display:flex;align-items:center;gap:8px}}
.adm .code{{font-family:'Oswald';font-weight:700;font-size:20px;color:var(--amber2);
  border:1px solid var(--line);padding:2px 9px;background:var(--bg)}}
.adm .lbl{{color:var(--dim)}}
.bar{{flex:1 1 160px;min-width:160px;align-self:center}}
.bar .track{{height:7px;background:var(--bg);border:1px solid var(--line);position:relative}}
.bar .fill{{height:100%;background:linear-gradient(90deg,var(--amber),var(--amber2))}}
.bar .num{{font-size:11px;color:var(--dim);margin-top:3px}}
.f-body{{padding:18px 20px}}
.f-body p{{margin:0 0 16px;color:#cfd4dc}}
.lab{{color:var(--amber);font-size:11px;letter-spacing:.2em;text-transform:uppercase;
  display:block;margin:14px 0 8px}}
ul.ev{{margin:0;padding:0;list-style:none}}
ul.ev li{{padding:6px 0 6px 18px;border-bottom:1px dashed var(--line);position:relative;
  color:var(--dim);font-size:12.5px;white-space:pre-wrap;word-break:break-word}}
ul.ev li:before{{content:'»';position:absolute;left:0;color:var(--amber)}}
ul.rec li:before{{content:'+';color:var(--clean)}}
ul.rec li{{color:#cfd4dc}}
.clean{{text-align:center;padding:60px 20px;border:1px solid var(--line);
  background:var(--panel);margin-top:30px}}
.clean .big{{font-family:'Oswald';font-size:40px;color:var(--clean);letter-spacing:.1em}}
footer{{margin-top:46px;color:var(--dim);font-size:11px;border-top:1px solid var(--line);
  padding-top:18px;letter-spacing:.06em}}
.notes{{color:var(--high);font-size:12px;margin-top:10px}}
a{{color:var(--amber2)}}
</style></head><body>
<div class="banner">Persistent-Tracking Assessment · REVENANT · Handle as analytic product</div>
<div class="wrap">
<header>
  <h1 class="mark">REVEN<span>ANT</span></h1>
  <div class="sub">favicon supercookie &amp; persistent-tracking auditor</div>
  <dl class="meta">
    <dt>TARGET</dt><dd>{target}</dd>
    {resolved_row}
    <dt>ENGINE</dt><dd>{engine}</dd>
    <dt>CAPTURED</dt><dd>{generated_at}</dd>
  </dl>
  <div class="verdict" style="border-left-color:{vcolor}">
    <span class="pill" style="background:{vcolor}">{vsev}</span>
    <span class="txt">{verdict}</span>
  </div>
</header>

<div class="diff">
  <h2>Load diff · fresh → warm revisit</h2>
  <div class="diffgrid">
    {diff_cells}
  </div>
</div>

{findings_html}

<footer>
  Admiralty Code · letter = detection-method reliability (A best…F unknown) ·
  digit = corroboration / credibility (1 confirmed…6 unknown).<br>
  REVENANT inspects observable network &amp; storage behaviour; absence of a
  finding is not proof of absence of tracking. {notes_html}
</footer>
</div></body></html>"""


def _cell(k, v, sub=""):
    sub = f" <small>{sub}</small>" if sub else ""
    return f'<div class="cell"><div class="k">{k}</div><div class="v">{v}{sub}</div></div>'


def render_html(r: AuditReport) -> str:
    return render_html_from_dict(report_to_dict(r))


def render_html_from_dict(d: dict) -> str:
    worst = d["worst_severity"]
    vcolor = _SEV_COLOR.get(worst, "#7d8590")
    resolved_row = ""
    if d.get("final_url") and d["final_url"] != d["target"]:
        resolved_row = f"<dt>RESOLVED</dt><dd>{html.escape(d['final_url'])}</dd>"

    fs, rs = d["fresh_summary"], d["revisit_summary"]
    cells = "".join([
        _cell("requests", f"{fs['requests']}→{rs['requests']}"),
        _cell("redirects", f"{fs['redirects']}→{rs['redirects']}"),
        _cell("favicons", f"{fs['favicons']}→{rs['favicons']}",
              f"{rs['favicons_from_cache']} cached"),
        _cell("service workers", rs["service_workers"]),
        _cell("cookies", f"{fs['cookies']}→{rs['cookies']}"),
    ])

    findings = d["findings"]
    if not findings:
        findings_html = ('<div class="clean"><div class="big">CLEAN</div>'
                         '<p>No persistent-tracking signatures detected in the '
                         'observed traffic.</p></div>')
    else:
        parts = ['<section class="findings"><h2 style="border:0;background:none;'
                 'padding-left:0">Findings · %d</h2>' % len(findings)]
        for f in findings:
            sev_c = _SEV_COLOR.get(f["severity"], "#7d8590")
            ev = "".join(f"<li>{html.escape(str(e))}</li>" for e in f["evidence"])
            rec = "".join(f"<li>{html.escape(str(x))}</li>" for x in f["recommendations"])
            parts.append(f"""
<div class="f" style="border-left-color:{sev_c}">
  <div class="f-head">
    <span class="f-title">{html.escape(f['title'])}</span>
    <span class="vec">&lt;{html.escape(f['vector'])}&gt;</span>
    <span class="sev" style="background:{sev_c}">{f['severity']}</span>
  </div>
  <div class="adm">
    <span class="chip"><span class="code">{f['admiralty']}</span>
      <span class="lbl">{html.escape(RELIABILITY[f['reliability']])}<br>
      {html.escape(CREDIBILITY[f['credibility']])}</span></span>
    <span class="bar"><span class="track"><span class="fill" style="width:{f['confidence']}%"></span></span>
      <span class="num">confidence {f['confidence']}/100</span></span>
  </div>
  <div class="f-body">
    <p>{html.escape(f['description'])}</p>
    <span class="lab">Evidence</span><ul class="ev">{ev}</ul>
    <span class="lab">Recommended action</span><ul class="ev rec">{rec}</ul>
  </div>
</div>""")
        parts.append("</section>")
        findings_html = "".join(parts)

    notes_html = ""
    if d.get("notes"):
        notes_html = '<div class="notes">' + "<br>".join(
            html.escape(n) for n in d["notes"]) + "</div>"

    return _HTML.format(
        target=html.escape(d["target"]),
        resolved_row=resolved_row,
        engine=html.escape(d["engine"]),
        generated_at=html.escape(d["generated_at"]),
        vcolor=vcolor,
        vsev=worst.upper(),
        verdict=html.escape(d["verdict"]),
        diff_cells=cells,
        findings_html=findings_html,
        notes_html=notes_html,
    )
