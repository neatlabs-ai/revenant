/* REVENANT mission control — frontend logic (vanilla, no build step) */
(() => {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const SEV = { critical:"#ff3b3b", high:"#ff7a18", medium:"#f5a623",
    low:"#c8d44e", informational:"#7d8590", clean:"#3fb950" };
  const sevColor = s => SEV[s] || SEV.clean;

  const state = { engine:"chromium", settle:2500, es:null, activeId:null };

  // ---- preview mode (static, no server) -----------------------------------
  const PREVIEW = window.__REVENANT_PREVIEW__ || null;
  if (PREVIEW){
    const real = window.fetch.bind(window);
    const J = obj => Promise.resolve({ ok:true, json:async()=>obj });
    window.fetch = (url, opts) => {
      const u = String(url);
      if (u === "/api/reports") return J(PREVIEW.list);
      const m = u.match(/\/api\/reports\/(\d+)/);
      if (m) return J(PREVIEW.reports[m[1]]);
      if (u.includes("/api/analyze")) return J({ report_id:PREVIEW.open });
      return real(url, opts);
    };
  }

  // ---- views --------------------------------------------------------------
  const views = { launch:$("#viewLaunch"), capture:$("#viewCapture"),
    report:$("#viewReport") };
  function show(name){
    for (const [k,el] of Object.entries(views)) el.hidden = (k !== name);
  }
  function setStatus(text, cls){
    $("#statusText").textContent = text;
    const led = $("#statusLed");
    led.className = "led" + (cls ? " " + cls : "");
  }

  // ---- options ------------------------------------------------------------
  $("#enginePills").addEventListener("click", e => {
    const b = e.target.closest(".pill"); if (!b) return;
    $$(".pill").forEach(p => p.classList.remove("active"));
    b.classList.add("active"); state.engine = b.dataset.engine;
  });
  $("#settle").addEventListener("input", e => {
    state.settle = +e.target.value;
    $("#settleVal").textContent = state.settle + "ms";
  });
  $("#newAuditBtn").addEventListener("click", () => { show("launch"); $("#urlInput").focus(); });

  // ---- launch -------------------------------------------------------------
  $("#auditBtn").addEventListener("click", startAudit);
  $("#urlInput").addEventListener("keydown", e => { if (e.key === "Enter") startAudit(); });

  const dz = $("#dropzone"), fi = $("#fileInput");
  dz.addEventListener("click", () => fi.click());
  dz.addEventListener("dragover", e => { e.preventDefault(); dz.classList.add("over"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("over"));
  dz.addEventListener("drop", e => {
    e.preventDefault(); dz.classList.remove("over");
    if (e.dataTransfer.files[0]) analyzeTrace(e.dataTransfer.files[0]);
  });
  fi.addEventListener("change", () => { if (fi.files[0]) analyzeTrace(fi.files[0]); });

  // ---- audit (live capture) ----------------------------------------------
  async function startAudit(){
    if (PREVIEW){ loadReport(PREVIEW.open); return; }
    const url = $("#urlInput").value.trim();
    if (!url) { $("#urlInput").focus(); return; }
    $("#auditBtn").disabled = true;
    setStatus("capturing…", "busy");
    resetTheater(url);
    show("capture");

    let job;
    try {
      const r = await fetch("/api/audit", { method:"POST",
        headers:{ "Content-Type":"application/json" },
        body: JSON.stringify({ url, engine:state.engine, settle:state.settle }) });
      job = await r.json();
      if (!r.ok) throw new Error(job.error || "audit failed");
    } catch (err) { theaterError(err.message); $("#auditBtn").disabled = false; return; }

    $("#captureTarget").textContent = job.url;
    const es = new EventSource(`/api/audit/${job.job_id}/stream`);
    state.es = es;
    es.onmessage = ev => onCaptureMsg(JSON.parse(ev.data));
    es.onerror = () => { /* server closes stream after done */ };
  }

  $("#cancelBtn").addEventListener("click", () => {
    if (state.es) state.es.close();
    setStatus("engine idle"); $("#auditBtn").disabled = false; show("launch");
  });

  function resetTheater(url){
    $("#capturePhase").textContent = "initializing…";
    $("#captureTarget").textContent = url;
    ["laneFresh","laneRevisit"].forEach(id => {
      const l = $("#"+id); l.classList.remove("active","done");
      $$("[data-k]", l).forEach(e => e.textContent = "0");
    });
    $$(".det").forEach(d => d.classList.remove("run","done"));
  }
  function ping(){ const p = $("#radarPing"); p.classList.remove("on");
    void p.offsetWidth; p.classList.add("on"); }
  function lane(label){ return $(label === "fresh" ? "#laneFresh" : "#laneRevisit"); }
  function setLaneStats(label, d){
    const l = lane(label);
    ["requests","redirects","favicons"].forEach(k => {
      if (d[k] != null) { const e = $(`[data-k="${k}"]`, l); if (e) e.textContent = d[k]; }
    });
  }

  function onCaptureMsg(msg){
    if (msg.event === "progress"){
      const p = msg.phase;
      if (p === "fresh-start"){ $("#capturePhase").textContent = "Pass 1 — fresh profile";
        lane("fresh").classList.add("active"); }
      else if (p === "progress"){ setLaneStats(msg.label, msg); ping(); }
      else if (p === "fresh-done"){ const l = lane("fresh");
        l.classList.remove("active"); l.classList.add("done"); setLaneStats("fresh", msg); }
      else if (p === "revisit-start"){ $("#capturePhase").textContent = "Pass 2 — warm revisit";
        lane("revisit").classList.add("active"); }
      else if (p === "revisit-done"){ const l = lane("revisit");
        l.classList.remove("active"); l.classList.add("done"); setLaneStats("revisit", msg); }
      else if (p === "analyzing"){ $("#capturePhase").textContent = "Analyzing — 5 detectors";
        runDetectorAnim(); }
    } else if (msg.event === "done"){
      if (state.es) state.es.close();
      $$(".det").forEach(d => { d.classList.remove("run"); d.classList.add("done"); });
      $("#capturePhase").textContent = "complete";
      setTimeout(() => loadReport(msg.report_id), 350);
    } else if (msg.event === "error"){
      if (state.es) state.es.close();
      theaterError(msg.message);
    }
  }

  function runDetectorAnim(){
    const dets = $$(".det"); let i = 0;
    (function step(){
      if (i >= dets.length) return;
      dets[i].classList.add("run");
      if (i > 0) { dets[i-1].classList.remove("run"); dets[i-1].classList.add("done"); }
      i++; setTimeout(step, 220);
    })();
  }

  function theaterError(message){
    setStatus("error", "err"); $("#auditBtn").disabled = false;
    $("#capturePhase").innerHTML = `<span style="color:var(--crit)">capture failed</span>`;
    const t = $("#captureTarget");
    let hint = message;
    if (/Playwright/i.test(message))
      hint = message + "  —  run: pip install playwright && playwright install chromium";
    t.innerHTML = `<span style="color:var(--dim);font-size:13px">${esc(hint)}</span>`;
  }

  // ---- analyze a saved trace ---------------------------------------------
  async function analyzeTrace(file){
    setStatus("analyzing trace…", "busy");
    const fd = new FormData(); fd.append("file", file);
    try {
      const r = await fetch("/api/analyze", { method:"POST", body: fd });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || "analyze failed");
      await loadReport(j.report_id);
    } catch (err){ setStatus("error", "err"); alert("Analyze failed: " + err.message); }
  }

  // ---- reports / history --------------------------------------------------
  async function loadHistory(){
    try {
      const r = await fetch("/api/reports"); const rows = await r.json();
      const h = $("#history");
      if (!rows.length){ h.innerHTML = '<div class="history-empty">No audits yet.</div>'; return; }
      h.innerHTML = rows.map(row => `
        <div class="hist ${row.id === state.activeId ? "active" : ""}" data-id="${row.id}">
          <span class="sevdot" style="background:${sevColor(row.worst_severity)}"></span>
          <div class="meta">
            <div class="h-target">${esc(domain(row.target))}</div>
            <div class="h-sub"><b>${row.worst_severity}</b><span>${row.n_findings} find</span>
              <span>${ago(row.created_at)}</span></div>
          </div>
        </div>`).join("");
      $$(".hist", h).forEach(el =>
        el.addEventListener("click", () => loadReport(+el.dataset.id)));
    } catch(e){ /* ignore */ }
  }

  async function loadReport(id){
    setStatus("rendering…", "busy");
    const r = await fetch(`/api/reports/${id}`);
    if (!r.ok){ setStatus("error","err"); return; }
    const rd = await r.json();
    state.activeId = id;
    renderReport(rd, id);
    show("report");
    setStatus("engine idle");
    $("#auditBtn").disabled = false;
    loadHistory();
    $(".main").scrollTo({ top:0 });
  }

  // ---- render report ------------------------------------------------------
  function renderReport(rd, id){
    const c = sevColor(rd.worst_severity);
    const fs = rd.fresh_summary, rs = rd.revisit_summary;
    const cell = (k, v, sub) => `<div class="dcell"><div class="dk">${k}</div>
      <div class="dv">${v}${sub ? ` <small>${sub}</small>` : ""}</div></div>`;
    const fto = (a,b) => `${a}<span class="arrowto">→</span>${b}`;

    const diff = [
      cell("requests", fto(fs.requests, rs.requests)),
      cell("redirects", fto(fs.redirects, rs.redirects)),
      cell("favicons", fto(fs.favicons, rs.favicons), `${rs.favicons_from_cache} cached`),
      cell("service workers", rs.service_workers),
      cell("cookies", fto(fs.cookies, rs.cookies)),
    ].join("");

    let findingsHtml;
    if (!rd.findings.length){
      findingsHtml = `<div class="clean-card"><div class="ok">CLEAN</div>
        <p>No persistent-tracking signatures detected in the observed traffic.
        Absence of a finding is not proof of absence of tracking.</p></div>`;
    } else {
      findingsHtml = `<div class="sec-h">Findings · ${rd.findings.length}</div>` +
        rd.findings.map((f, i) => findingCard(f, i)).join("");
    }

    $("#reportRoot").innerHTML = `
      <div class="rep-head">
        <div class="rep-bar">
          <div>
            <div class="kicker">// assessment</div>
            <div class="rep-target">target <b>${esc(rd.target)}</b></div>
          </div>
          <div class="rep-actions">
            <a class="actbtn" href="/report/${id}.html" target="_blank">↗ dossier</a>
            <a class="actbtn" href="/api/reports/${id}" target="_blank">{ } json</a>
            <button class="actbtn" id="againBtn">+ new audit</button>
          </div>
        </div>
        <div class="verdict" style="border-left-color:${c}">
          <span class="vsev" style="background:${c}">${rd.worst_severity}</span>
          <span class="vtxt">${esc(rd.verdict)}</span>
        </div>
        <div class="rep-meta">engine ${esc(rd.engine||"–")} · captured ${esc(rd.generated_at)}
          ${rd.final_url && rd.final_url !== rd.target ? "· resolved " + esc(rd.final_url) : ""}</div>
      </div>
      <div class="diffstrip">${diff}</div>
      ${findingsHtml}
      <div class="rep-foot">
        Admiralty Code — letter = detection-method reliability (A best … F unknown);
        digit = corroboration / credibility (1 confirmed … 6 unknown).
        REVENANT observes network &amp; storage behaviour only.
      </div>`;

    $("#againBtn").addEventListener("click", () => { show("launch"); $("#urlInput").focus(); });

    // wire interactions
    $$(".finding").forEach(card => {
      $(".fhead", card).addEventListener("click", () => toggleFinding(card));
    });
    // animate confidence bars + reveal stagger
    requestAnimationFrame(() => {
      $$(".finding").forEach((card, i) => card.style.animationDelay = (i*80) + "ms");
      setTimeout(() => $$(".cfill").forEach(f =>
        f.style.width = f.dataset.c + "%"), 250);
    });
    // chain viz toggles
    $$(".chainviz").forEach(wireChainViz);
  }

  function findingCard(f, i){
    const c = sevColor(f.severity);
    const ev = f.evidence.map(e => `<li>${esc(String(e))}</li>`).join("");
    const rec = f.recommendations.map(x => `<li>${esc(String(x))}</li>`).join("");
    const chain = (f.vector === "favicon-supercookie" && f.raw && f.raw.favicon_probes)
      ? chainViz(f.raw) : "";
    return `
    <div class="finding" style="border-left-color:${c}">
      <div class="fhead">
        <span class="ftitle">${esc(f.title)}</span>
        <span class="fvec">&lt;${esc(f.vector)}&gt;</span>
        <span class="fsev" style="background:${c}">${f.severity}</span>
        <span class="chev">▸</span>
      </div>
      <div class="fadm">
        <span class="admcode">${f.admiralty}</span>
        <span class="admlbl">${esc(rel(f.reliability))}<br>${esc(cred(f.credibility))}</span>
        <span class="cbar"><span class="ctrack"><span class="cfill" data-c="${f.confidence}"></span></span>
          <span class="cnum">confidence ${f.confidence}/100</span></span>
      </div>
      <div class="fbody"><div class="fbody-inner">
        <p>${esc(f.description)}</p>
        ${chain}
        <span class="lab">Evidence</span><ul class="ev">${ev}</ul>
        <span class="lab">Recommended action</span><ul class="ev rec">${rec}</ul>
      </div></div>
    </div>`;
  }

  function toggleFinding(card){
    const open = card.classList.toggle("open");
    const body = $(".fbody", card);
    const inner = body.querySelector(".fbody-inner");
    body.style.maxHeight = open ? (inner.scrollHeight + 48) + "px" : "0";
  }

  // chain visualization -------------------------------------------------------
  function chainViz(raw){
    const probes = raw.favicon_probes || [];
    const len = raw.chain_length || probes.length;
    const supp = Math.round((raw.suppression || 0) * 100);
    const bitsTxt = len <= 53 ? "2<sup>" + len + "</sup>" : "2^"+len;
    const hops = probes.map((p, i) => `
      <div class="hop lit" data-i="${i}">
        <span class="pip"></span><span class="node"></span><span class="idx">${i+1}</span>
      </div>`).join("");
    return `
    <div class="chainviz">
      <div class="chainviz-top">
        <div class="chainviz-cap"><b>${len}</b> hops · ${bitsTxt} addressable IDs ·
          <b>${supp}%</b> favicon suppression on revisit</div>
        <div class="toggle">
          <button class="mode on" data-mode="fresh">FRESH</button>
          <button class="mode" data-mode="revisit">REVISIT</button>
        </div>
      </div>
      <div class="hops">${hops}</div>
      <div class="chainviz-legend">
        <span><i class="lg-fetched"></i>favicon fetched (new bit)</span>
        <span><i class="lg-cached"></i>served from cache / suppressed = read channel</span>
      </div>
    </div>`;
  }
  function wireChainViz(viz){
    const hops = $$(".hop", viz);
    $$(".mode", viz).forEach(btn => btn.addEventListener("click", () => {
      $$(".mode", viz).forEach(b => b.classList.remove("on"));
      btn.classList.add("on");
      const fresh = btn.dataset.mode === "fresh";
      hops.forEach(h => {
        h.classList.toggle("lit", fresh);
        h.classList.toggle("cached", !fresh);
      });
    }));
  }

  // ---- helpers ------------------------------------------------------------
  const REL = { A:"Completely reliable", B:"Usually reliable", C:"Fairly reliable",
    D:"Not usually reliable", E:"Unreliable", F:"Reliability cannot be judged" };
  const CRED = { 1:"Confirmed by independent sources", 2:"Probably true",
    3:"Possibly true", 4:"Doubtful", 5:"Improbable", 6:"Truth cannot be judged" };
  const rel = r => REL[r] || r;
  const cred = c => CRED[c] || c;
  function esc(s){ return String(s).replace(/[&<>"]/g,
    m => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;" }[m])); }
  function domain(u){ try { return new URL(u).hostname || u; } catch { return u; } }
  function ago(iso){
    const d = (Date.now() - new Date(iso).getTime())/1000;
    if (d < 60) return "now"; if (d < 3600) return Math.floor(d/60)+"m";
    if (d < 86400) return Math.floor(d/3600)+"h"; return Math.floor(d/86400)+"d";
  }

  // ---- boot ---------------------------------------------------------------
  loadHistory();
  if (PREVIEW){ loadReport(PREVIEW.open); }
  else { show("launch"); $("#urlInput").focus(); }
  setStatus("engine idle");
})();
