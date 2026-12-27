#!/usr/bin/env node
/**
 * Zero-dependency Local AI Tools Web Playground v2 (EN / TR).
 * Launches a local HTTP UI on 127.0.0.1:4173 with:
 *   - Interactive Tool Explorer (40 tools)
 *   - Visual + JSON DAG Pipeline Builder with live wave preview & dry-run validation
 *   - Execution Trace Viewer with per-step latency waterfall & payload inspector
 */

import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";
import { I18N, SAMPLE_PIPELINES, validatePipelineDraft } from "./pipeline-ui.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../../..");
const RUNNER = path.join(REPO_ROOT, "packages/py-tools/agent_runner.py");
const PORT = Number(process.env.LAT_PORT || 4173);
const HOST = "127.0.0.1";
const MAX_BODY_BYTES = 1_000_000;
const MAX_STDOUT_BYTES = 4 * 1024 * 1024;
const MAX_STORED_TRACES = 50;

function runPython(args, { repoRoot = REPO_ROOT, stdinText = null, timeoutMs = 30_000 } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn("python3", [RUNNER, "--root", repoRoot, ...args], {
      stdio: ["pipe", "pipe", "pipe"],
    });
    const outChunks = [];
    const errChunks = [];
    let outBytes = 0;
    let settled = false;

    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        child.kill("SIGKILL");
        reject(new Error(`Python runner timed out after ${timeoutMs} ms`));
      }
    }, timeoutMs);

    child.stdout.on("data", (chunk) => {
      outBytes += chunk.length;
      if (outBytes <= MAX_STDOUT_BYTES) {
        outChunks.push(chunk);
      }
    });
    child.stderr.on("data", (chunk) => {
      if (errChunks.length < 32) errChunks.push(chunk);
    });
    child.on("error", (err) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        reject(err);
      }
    });
    child.on("close", (code) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      const stdout = Buffer.concat(outChunks).toString("utf8").trim();
      const stderr = Buffer.concat(errChunks).toString("utf8").trim();
      if (stdout.startsWith("{") || stdout.startsWith("[")) {
        try {
          return resolve({ exitCode: code ?? 0, data: JSON.parse(stdout) });
        } catch {
          // fall through
        }
      }
      if (code !== 0) {
        return reject(new Error(stderr || `Runner exited with code ${code}`));
      }
      resolve({ exitCode: 0, data: { raw: stdout } });
    });

    if (stdinText !== null) {
      child.stdin.write(stdinText);
    }
    child.stdin.end();
  });
}

function readBodyLimited(req, maxBytes) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let totalBytes = 0;
    let tooLarge = false;
    req.on("data", (chunk) => {
      totalBytes += chunk.length;
      if (totalBytes > maxBytes) {
        tooLarge = true;
        chunks.length = 0;
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => {
      if (tooLarge) return resolve({ tooLarge: true, body: "" });
      resolve({ tooLarge: false, body: Buffer.concat(chunks).toString("utf8") });
    });
    req.on("error", reject);
  });
}

function sendJson(res, status, payload) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(payload));
}

async function parseJsonRequestBody(req, res) {
  const { tooLarge, body } = await readBodyLimited(req, MAX_BODY_BYTES);
  if (tooLarge) {
    sendJson(res, 413, { ok: false, error: "Payload too large" });
    return null;
  }
  let parsed;
  try {
    parsed = JSON.parse(body || "{}");
  } catch (parseErr) {
    sendJson(res, 400, { ok: false, error: `Invalid JSON: ${parseErr.message}` });
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    sendJson(res, 400, { ok: false, error: "Request body must be a JSON object" });
    return null;
  }
  return parsed;
}

function buildHtml() {
  const i18nJson = JSON.stringify(I18N).replace(/</g, "\\u003c");
  const samplesJson = JSON.stringify(SAMPLE_PIPELINES).replace(/</g, "\\u003c");
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Local AI Tools Playground v2</title>
  <style>
    :root {
      --bg:#0d1117; --card:#161b22; --panel:#1c2128; --border:#30363d;
      --text:#e6edf3; --muted:#8b949e; --accent:#58a6ff;
      --ok:#238636; --ok-soft:#1b3b24; --err:#da3633; --err-soft:#3d1b1b;
      --warn:#d29922; --warn-soft:#382b12; --plan:#388bfd; --plan-soft:#172b45;
    }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); }
    header {
      display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center;
      gap:12px; padding:12px 18px; border-bottom:1px solid var(--border); background:var(--card);
    }
    h1 { margin:0; font-size:17px; }
    .tabs, .lang, .row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
    button {
      background:#21262d; color:var(--text); border:1px solid var(--border);
      border-radius:6px; padding:6px 12px; cursor:pointer; font-size:13px;
    }
    button.primary { background:var(--ok); border-color:#2ea043; font-weight:600; }
    button.secondary { background:#1f6feb; border-color:#388bfd; font-weight:600; }
    button.danger { background:var(--err-soft); border-color:var(--err); color:#ff9a98; }
    button.active { border-color:var(--accent); color:var(--accent); background:var(--panel); }
    button:hover { border-color:var(--accent); }
    .badge {
      display:inline-block; padding:2px 7px; border-radius:999px; font-size:11px;
      font-weight:600; font-family:ui-monospace,monospace; border:1px solid var(--border);
    }
    .badge.ok { background:var(--ok-soft); border-color:#2ea043; color:#7ee787; }
    .badge.error { background:var(--err-soft); border-color:#f85149; color:#ff7b72; }
    .badge.skipped { background:var(--warn-soft); border-color:var(--warn); color:#e3b341; }
    .badge.planned { background:var(--plan-soft); border-color:var(--plan); color:#79c0ff; }
    .view { display:none; height:calc(100vh - 58px); }
    .view.active { display:grid; }
    #view-tools { grid-template-columns:300px 1fr; }
    #view-pipeline { grid-template-columns:1.15fr 0.85fr; }
    #view-traces { grid-template-columns:320px 1fr; }
    aside { border-right:1px solid var(--border); padding:12px; overflow:auto; }
    .pane { padding:16px; overflow:auto; display:flex; flex-direction:column; gap:12px; }
    .pane.split-right { border-left:1px solid var(--border); }
    input, select, textarea {
      background:var(--bg); color:var(--text); border:1px solid var(--border);
      border-radius:6px; padding:7px 9px; font-size:13px;
    }
    input.full, select.full { width:100%; }
    textarea, pre {
      width:100%; font-family:ui-monospace,monospace; font-size:12px;
      background:var(--card); color:var(--text); border:1px solid var(--border);
      border-radius:8px; padding:10px;
    }
    textarea { min-height:92px; resize:vertical; }
    pre { min-height:180px; margin:0; overflow:auto; white-space:pre-wrap; }
    .tool-item, .trace-item {
      padding:8px 10px; border-radius:6px; cursor:pointer; margin-bottom:5px;
      border:1px solid transparent; background:rgba(22,27,34,0.4);
    }
    .tool-item:hover, .tool-item.active, .trace-item:hover, .trace-item.active {
      background:var(--card); border-color:var(--accent);
    }
    .tool-name { font-family:ui-monospace,monospace; font-size:13px; color:var(--accent); }
    .tool-desc, .muted { font-size:12px; color:var(--muted); }
    .card {
      background:var(--card); border:1px solid var(--border); border-radius:8px;
      padding:12px; display:flex; flex-direction:column; gap:8px;
    }
    .step-grid { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
    .wave-row { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
    .wave-chip {
      font-family:ui-monospace,monospace; font-size:12px; padding:4px 8px;
      background:var(--panel); border:1px solid var(--border); border-radius:6px;
    }
    .kpis { display:grid; grid-template-columns:repeat(auto-fit, minmax(120px, 1fr)); gap:8px; }
    .kpi { background:var(--panel); border:1px solid var(--border); border-radius:6px; padding:8px 10px; }
    .kpi-val { font-size:17px; font-weight:700; font-family:ui-monospace,monospace; margin-top:2px; }
    .wf-row {
      background:var(--card); border:1px solid var(--border); border-radius:8px;
      padding:10px; display:flex; flex-direction:column; gap:6px;
    }
    .wf-bar-wrap { background:var(--bg); border:1px solid var(--border); border-radius:999px; height:8px; overflow:hidden; }
    .wf-bar { height:100%; background:var(--accent); }
    .wf-bar.ok { background:#2ea043; }
    .wf-bar.error { background:#f85149; }
    .wf-bar.skipped { background:#d29922; }
    details summary { cursor:pointer; font-size:12px; color:var(--accent); }
    @media (max-width: 900px) {
      #view-tools, #view-pipeline, #view-traces { grid-template-columns:1fr; height:auto; }
      aside, .pane.split-right { border:none; border-bottom:1px solid var(--border); }
    }
  </style>
</head>
<body>
  <header>
    <h1 id="title">Local AI Tools — Interactive Playground v2</h1>
    <div class="tabs">
      <button id="tab-tools" class="active" onclick="switchTab('tools')">Tools Explorer</button>
      <button id="tab-pipeline" onclick="switchTab('pipeline')">Pipeline Builder</button>
      <button id="tab-traces" onclick="switchTab('traces')">Trace Viewer</button>
    </div>
    <div class="lang">
      <button id="lang-en" class="active" onclick="setLang('en')">EN</button>
      <button id="lang-tr" onclick="setLang('tr')">TR</button>
    </div>
  </header>

  <section id="view-tools" class="view active">
    <aside>
      <input id="search" class="full" placeholder="Filter tools..." oninput="renderList()" />
      <div id="list" style="margin-top:8px;"></div>
    </aside>
    <div class="pane">
      <div id="selected-name" class="tool-name"></div>
      <div id="selected-desc" class="muted"></div>
      <label id="lbl-args" class="muted">JSON Arguments</label>
      <textarea id="args">{}</textarea>
      <div class="row">
        <button id="run-btn" class="primary" onclick="runTool()">Run Tool</button>
        <span id="tool-latency" class="muted"></span>
      </div>
      <label id="lbl-out" class="muted">Output</label>
      <pre id="out">{}</pre>
    </div>
  </section>

  <section id="view-pipeline" class="view">
    <div class="pane">
      <div class="card">
        <div class="row">
          <label id="lbl-templates" class="muted">Sample Pipelines</label>
          <select id="sample-select" style="flex:1;"></select>
          <button id="btn-load-sample" onclick="loadSelectedSample()">Load Template</button>
        </div>
        <div class="step-grid">
          <div>
            <label id="lbl-pipe-name" class="muted">Pipeline Name</label>
            <input id="pipe-name" class="full" oninput="syncFromMeta()" />
          </div>
          <div>
            <label id="lbl-pipe-desc" class="muted">Description</label>
            <input id="pipe-desc" class="full" oninput="syncFromMeta()" />
          </div>
        </div>
        <div>
          <label id="lbl-pipe-vars" class="muted">Variables (JSON)</label>
          <textarea id="pipe-vars" style="min-height:56px;" oninput="syncFromMeta()">{}</textarea>
        </div>
        <div id="lbl-interp-hint" class="muted"></div>
      </div>

      <div class="row" style="justify-content:space-between;">
        <strong id="lbl-steps-heading" style="font-size:14px;">Pipeline Steps (Visual Editor)</strong>
        <button id="btn-add-step" onclick="addStep()">+ Add Step</button>
      </div>
      <div id="steps-editor" style="display:flex; flex-direction:column; gap:10px;"></div>
    </div>

    <div class="pane split-right">
      <div class="row">
        <button id="btn-validate-pipe" class="secondary" onclick="validatePipelineServer()">Validate / Dry-Run</button>
        <button id="btn-run-pipe" class="primary" onclick="runPipelineServer()">Run Pipeline</button>
        <span id="dag-status-badge" class="badge planned">...</span>
      </div>
      <div class="card">
        <strong id="lbl-dag-preview" style="font-size:13px;">DAG Execution Waves</strong>
        <div id="dag-waves" style="display:flex; flex-direction:column; gap:6px;"></div>
      </div>
      <label id="lbl-raw-json" class="muted">Pipeline JSON Spec</label>
      <textarea id="pipe-json" style="min-height:240px;" oninput="syncFromRawJson()"></textarea>
      <label id="lbl-pipe-out" class="muted">Output</label>
      <pre id="pipe-out">{}</pre>
    </div>
  </section>

  <section id="view-traces" class="view">
    <aside>
      <div class="row" style="justify-content:space-between; margin-bottom:10px;">
        <strong id="lbl-trace-history" style="font-size:14px;">Execution Traces</strong>
        <div class="row">
          <button id="btn-refresh-traces" onclick="fetchTraces()">Refresh</button>
          <button id="btn-clear-traces" class="danger" onclick="clearTraces()">Clear</button>
        </div>
      </div>
      <div id="trace-list"></div>
    </aside>
    <div class="pane" id="trace-detail"></div>
  </section>

  <script>
    const I18N = ${i18nJson};
    const SAMPLES = ${samplesJson};
    let tools = [];
    let active = null;
    let lang = "en";
    let activeTab = "tools";
    let pipelineDraft = JSON.parse(JSON.stringify(SAMPLES[0].spec));
    let traces = [];
    let selectedTraceId = null;

    function t(key) {
      return (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
    }

    function switchTab(tab) {
      activeTab = tab;
      ["tools", "pipeline", "traces"].forEach((name) => {
        document.getElementById("view-" + name).classList.toggle("active", name === tab);
        document.getElementById("tab-" + name).classList.toggle("active", name === tab);
      });
      if (tab === "traces") fetchTraces();
    }

    function setLang(next) {
      lang = next === "tr" ? "tr" : "en";
      document.documentElement.lang = lang;
      document.getElementById("lang-en").classList.toggle("active", lang === "en");
      document.getElementById("lang-tr").classList.toggle("active", lang === "tr");
      document.getElementById("title").textContent = t("title");
      document.getElementById("tab-tools").textContent = t("tabTools");
      document.getElementById("tab-pipeline").textContent = t("tabPipeline");
      document.getElementById("tab-traces").textContent = t("tabTraces") + (traces.length ? " (" + traces.length + ")" : "");
      document.getElementById("search").placeholder = t("search");
      document.getElementById("lbl-args").textContent = t("args");
      document.getElementById("run-btn").textContent = t("run");
      document.getElementById("lbl-out").textContent = t("out");
      document.getElementById("lbl-templates").textContent = t("pipelineTemplates");
      document.getElementById("btn-load-sample").textContent = t("loadSample");
      document.getElementById("lbl-pipe-name").textContent = t("pipelineName");
      document.getElementById("lbl-pipe-desc").textContent = t("pipelineDesc");
      document.getElementById("lbl-pipe-vars").textContent = t("pipelineVars");
      document.getElementById("lbl-interp-hint").textContent = t("interpolationHint");
      document.getElementById("lbl-steps-heading").textContent = t("stepsHeading");
      document.getElementById("btn-add-step").textContent = t("addStep");
      document.getElementById("lbl-dag-preview").textContent = t("dagPreview");
      document.getElementById("btn-validate-pipe").textContent = t("validateBtn");
      document.getElementById("btn-run-pipe").textContent = t("runPipelineBtn");
      document.getElementById("lbl-raw-json").textContent = t("rawJson");
      document.getElementById("lbl-pipe-out").textContent = t("out");
      document.getElementById("lbl-trace-history").textContent = t("traceHistory");
      document.getElementById("btn-refresh-traces").textContent = t("refreshTraces");
      document.getElementById("btn-clear-traces").textContent = t("clearTraces");
      renderSampleSelect();
      renderPipelineEditor();
      renderTraceList();
      renderSelectedTrace();
    }

    function renderSampleSelect() {
      const sel = document.getElementById("sample-select");
      const current = sel.value || SAMPLES[0].id;
      sel.replaceChildren();
      SAMPLES.forEach((s) => {
        const opt = document.createElement("option");
        opt.value = s.id;
        opt.textContent = (s.title && s.title[lang]) || s.id;
        if (s.id === current) opt.selected = true;
        sel.appendChild(opt);
      });
    }

    function loadSelectedSample() {
      const id = document.getElementById("sample-select").value;
      const found = SAMPLES.find((s) => s.id === id) || SAMPLES[0];
      pipelineDraft = JSON.parse(JSON.stringify(found.spec));
      renderPipelineEditor();
    }

    function renderList() {
      const q = document.getElementById("search").value.toLowerCase();
      const box = document.getElementById("list");
      box.replaceChildren();
      tools
        .filter((item) => item.function.name.toLowerCase().includes(q) || item.function.description.toLowerCase().includes(q))
        .forEach((item) => {
          const itemEl = document.createElement("div");
          itemEl.className = "tool-item" + (active && active.function.name === item.function.name ? " active" : "");
          const nameEl = document.createElement("div");
          nameEl.className = "tool-name";
          nameEl.textContent = item.function.name;
          const descEl = document.createElement("div");
          descEl.className = "tool-desc";
          descEl.textContent = item.function.description;
          itemEl.appendChild(nameEl);
          itemEl.appendChild(descEl);
          itemEl.onclick = () => selectTool(item);
          box.appendChild(itemEl);
        });
    }

    function selectTool(item) {
      active = item;
      document.getElementById("selected-name").textContent = item.function.name;
      document.getElementById("selected-desc").textContent = item.function.description;
      const sample = {};
      const props = (item.function.parameters && item.function.parameters.properties) || {};
      const req = (item.function.parameters && item.function.parameters.required) || [];
      req.forEach((k) => { sample[k] = props[k] && props[k].type === "integer" ? 1 : ""; });
      document.getElementById("args").value = JSON.stringify(sample, null, 2);
      renderList();
    }

    async function runTool() {
      if (!active) return;
      document.getElementById("out").textContent = "...";
      const t0 = performance.now();
      const res = await fetch("/api/call", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: active.function.name, args: document.getElementById("args").value })
      });
      const data = await res.json();
      const dt = (performance.now() - t0).toFixed(1);
      document.getElementById("tool-latency").textContent = dt + " ms";
      document.getElementById("out").textContent = JSON.stringify(data, null, 2);
      fetchTraces();
    }

    function computeLocalDag(spec) {
      const steps = Array.isArray(spec.steps) ? spec.steps : [];
      const ids = new Set(steps.map((s) => s.id).filter(Boolean));
      const deps = {};
      const errors = [];
      const phRe = /\\{\\{\\s*steps\\.([A-Za-z_][A-Za-z0-9_-]*)/g;
      steps.forEach((s) => {
        if (!s.id) { errors.push("Missing step id"); return; }
        const set = new Set();
        (Array.isArray(s.depends_on) ? s.depends_on : []).forEach((d) => {
          if (d === s.id) errors.push("Self dependency: " + s.id);
          else if (!ids.has(d)) errors.push("Unknown step: " + d);
          else set.add(d);
        });
        const serialized = JSON.stringify(s.args || {}) + " " + String(s.when || "");
        let m;
        phRe.lastIndex = 0;
        while ((m = phRe.exec(serialized)) !== null) {
          if (m[1] === s.id) errors.push("Self ref: " + s.id);
          else if (!ids.has(m[1])) errors.push("Unknown step ref: " + m[1]);
          else set.add(m[1]);
        }
        deps[s.id] = [...set];
      });
      if (errors.length) return { valid: false, errors, levels: [] };
      const indeg = {};
      const children = {};
      ids.forEach((id) => { indeg[id] = deps[id].length; children[id] = []; });
      Object.entries(deps).forEach(([id, ds]) => ds.forEach((d) => children[d].push(id)));
      let wave = [...ids].filter((id) => indeg[id] === 0);
      const levels = [];
      let seen = 0;
      while (wave.length) {
        levels.push(wave);
        seen += wave.length;
        const next = [];
        wave.forEach((id) => {
          children[id].forEach((c) => {
            indeg[c] -= 1;
            if (indeg[c] === 0) next.push(c);
          });
        });
        wave = next;
      }
      if (seen !== ids.size) return { valid: false, errors: [t("cycleDetected")], levels: [] };
      return { valid: true, errors: [], levels };
    }

    function renderDagPreview() {
      const result = computeLocalDag(pipelineDraft);
      const badge = document.getElementById("dag-status-badge");
      const wavesEl = document.getElementById("dag-waves");
      wavesEl.replaceChildren();
      if (result.valid) {
        badge.className = "badge ok";
        badge.textContent = t("validDag") + " (" + result.levels.length + ")";
        result.levels.forEach((wave, idx) => {
          const row = document.createElement("div");
          row.className = "wave-row";
          const lbl = document.createElement("span");
          lbl.className = "badge planned";
          lbl.textContent = t("waveLabel") + " " + idx;
          row.appendChild(lbl);
          wave.forEach((sid) => {
            const chip = document.createElement("span");
            chip.className = "wave-chip";
            chip.textContent = sid;
            row.appendChild(chip);
          });
          wavesEl.appendChild(row);
        });
      } else {
        badge.className = "badge error";
        badge.textContent = t("invalidDag");
        result.errors.forEach((errMsg) => {
          const el = document.createElement("div");
          el.className = "muted";
          el.style.color = "#ff7b72";
          el.textContent = errMsg;
          wavesEl.appendChild(el);
        });
      }
    }

    function renderPipelineEditor(skipRawJson = false) {
      document.getElementById("pipe-name").value = pipelineDraft.name || "";
      document.getElementById("pipe-desc").value = pipelineDraft.description || "";
      document.getElementById("pipe-vars").value = JSON.stringify(pipelineDraft.vars || {}, null, 2);
      if (!skipRawJson) {
        document.getElementById("pipe-json").value = JSON.stringify(pipelineDraft, null, 2);
      }

      const container = document.getElementById("steps-editor");
      container.replaceChildren();
      const steps = Array.isArray(pipelineDraft.steps) ? pipelineDraft.steps : [];
      steps.forEach((step, idx) => {
        const card = document.createElement("div");
        card.className = "card";

        const headerRow = document.createElement("div");
        headerRow.className = "row";
        headerRow.style.justifyContent = "space-between";
        const heading = document.createElement("span");
        heading.className = "tool-name";
        heading.textContent = "#" + (idx + 1) + " " + (step.id || "(new)");
        headerRow.appendChild(heading);

        const controls = document.createElement("div");
        controls.className = "row";
        const upBtn = document.createElement("button");
        upBtn.textContent = t("moveUp");
        upBtn.disabled = idx === 0;
        upBtn.onclick = () => moveStep(idx, -1);
        const downBtn = document.createElement("button");
        downBtn.textContent = t("moveDown");
        downBtn.disabled = idx === steps.length - 1;
        downBtn.onclick = () => moveStep(idx, 1);
        const rmBtn = document.createElement("button");
        rmBtn.className = "danger";
        rmBtn.textContent = t("removeStep");
        rmBtn.onclick = () => { pipelineDraft.steps.splice(idx, 1); renderPipelineEditor(); };
        controls.append(upBtn, downBtn, rmBtn);
        headerRow.appendChild(controls);
        card.appendChild(headerRow);

        const grid = document.createElement("div");
        grid.className = "step-grid";

        const idWrap = document.createElement("div");
        const idLbl = document.createElement("label");
        idLbl.className = "muted";
        idLbl.textContent = t("stepId");
        const idInput = document.createElement("input");
        idInput.className = "full";
        idInput.value = step.id || "";
        idInput.oninput = () => { step.id = idInput.value.trim(); syncJsonAndDag(); };
        idWrap.append(idLbl, idInput);

        const toolWrap = document.createElement("div");
        const toolLbl = document.createElement("label");
        toolLbl.className = "muted";
        toolLbl.textContent = t("stepTool");
        const toolSel = document.createElement("select");
        toolSel.className = "full";
        const toolNames = tools.map((x) => x.function.name);
        if (step.tool && !toolNames.includes(step.tool)) toolNames.unshift(step.tool);
        toolNames.forEach((name) => {
          const opt = document.createElement("option");
          opt.value = name;
          opt.textContent = name;
          if (name === step.tool) opt.selected = true;
          toolSel.appendChild(opt);
        });
        toolSel.onchange = () => { step.tool = toolSel.value; syncJsonAndDag(); };
        toolWrap.append(toolLbl, toolSel);

        const depWrap = document.createElement("div");
        const depLbl = document.createElement("label");
        depLbl.className = "muted";
        depLbl.textContent = t("stepDeps");
        const depInput = document.createElement("input");
        depInput.className = "full";
        depInput.value = (step.depends_on || []).join(", ");
        depInput.oninput = () => {
          const parsed = depInput.value.split(",").map((v) => v.trim()).filter(Boolean);
          if (parsed.length) step.depends_on = parsed; else delete step.depends_on;
          syncJsonAndDag();
        };
        depWrap.append(depLbl, depInput);

        const whenWrap = document.createElement("div");
        const whenLbl = document.createElement("label");
        whenLbl.className = "muted";
        whenLbl.textContent = t("stepWhen");
        const whenInput = document.createElement("input");
        whenInput.className = "full";
        whenInput.value = step.when === undefined || step.when === null ? "" : String(step.when);
        whenInput.placeholder = "{{steps.prev.output.ok}} == true";
        whenInput.oninput = () => {
          if (whenInput.value.trim()) step.when = whenInput.value.trim(); else delete step.when;
          syncJsonAndDag();
        };
        whenWrap.append(whenLbl, whenInput);

        grid.append(idWrap, toolWrap, depWrap, whenWrap);
        card.appendChild(grid);

        const argsLbl = document.createElement("label");
        argsLbl.className = "muted";
        argsLbl.textContent = t("stepArgs");
        const argsArea = document.createElement("textarea");
        argsArea.style.minHeight = "64px";
        argsArea.value = JSON.stringify(step.args || {}, null, 2);
        argsArea.oninput = () => {
          try {
            step.args = JSON.parse(argsArea.value || "{}");
            argsArea.style.borderColor = "";
            syncJsonAndDag();
          } catch {
            argsArea.style.borderColor = "#f85149";
          }
        };
        card.append(argsLbl, argsArea);

        const coeLbl = document.createElement("label");
        coeLbl.className = "row muted";
        const coeBox = document.createElement("input");
        coeBox.type = "checkbox";
        coeBox.checked = Boolean(step.continue_on_error);
        coeBox.onchange = () => {
          if (coeBox.checked) step.continue_on_error = true; else delete step.continue_on_error;
          syncJsonAndDag();
        };
        const coeText = document.createElement("span");
        coeText.textContent = t("stepContinue");
        coeLbl.append(coeBox, coeText);
        card.appendChild(coeLbl);

        container.appendChild(card);
      });
      renderDagPreview();
    }

    function syncJsonAndDag() {
      document.getElementById("pipe-json").value = JSON.stringify(pipelineDraft, null, 2);
      renderDagPreview();
    }

    function syncFromMeta() {
      pipelineDraft.name = document.getElementById("pipe-name").value.trim() || "unnamed-pipeline";
      pipelineDraft.description = document.getElementById("pipe-desc").value;
      try {
        pipelineDraft.vars = JSON.parse(document.getElementById("pipe-vars").value || "{}");
        document.getElementById("pipe-vars").style.borderColor = "";
      } catch {
        document.getElementById("pipe-vars").style.borderColor = "#f85149";
      }
      syncJsonAndDag();
    }

    function syncFromRawJson() {
      try {
        const parsed = JSON.parse(document.getElementById("pipe-json").value);
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
          pipelineDraft = parsed;
          document.getElementById("pipe-json").style.borderColor = "";
          renderPipelineEditor(true);
        }
      } catch {
        document.getElementById("pipe-json").style.borderColor = "#f85149";
      }
    }

    function addStep() {
      if (!Array.isArray(pipelineDraft.steps)) pipelineDraft.steps = [];
      const nextNum = pipelineDraft.steps.length + 1;
      const defaultTool = tools[0] ? tools[0].function.name : "safe_calc";
      pipelineDraft.steps.push({ id: "step_" + nextNum, tool: defaultTool, args: {} });
      renderPipelineEditor();
    }

    function moveStep(idx, delta) {
      const target = idx + delta;
      if (target < 0 || target >= pipelineDraft.steps.length) return;
      const copy = [...pipelineDraft.steps];
      const [item] = copy.splice(idx, 1);
      copy.splice(target, 0, item);
      pipelineDraft.steps = copy;
      renderPipelineEditor();
    }

    async function validatePipelineServer() {
      document.getElementById("pipe-out").textContent = "...";
      const res = await fetch("/api/pipeline/validate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pipeline: pipelineDraft })
      });
      const data = await res.json();
      document.getElementById("pipe-out").textContent = JSON.stringify(data, null, 2);
      const badge = document.getElementById("dag-status-badge");
      if (data.ok && data.valid) {
        badge.className = "badge ok";
        badge.textContent = t("validDag");
      } else {
        badge.className = "badge error";
        badge.textContent = t("invalidDag");
      }
    }

    async function runPipelineServer() {
      document.getElementById("pipe-out").textContent = "...";
      const res = await fetch("/api/pipeline/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pipeline: pipelineDraft })
      });
      const data = await res.json();
      document.getElementById("pipe-out").textContent = JSON.stringify(data, null, 2);
      await fetchTraces();
      if (data.trace_id) {
        selectedTraceId = data.trace_id;
        switchTab("traces");
      }
    }

    async function fetchTraces() {
      const res = await fetch("/api/traces");
      const data = await res.json();
      traces = Array.isArray(data.traces) ? data.traces : [];
      document.getElementById("tab-traces").textContent = t("tabTraces") + (traces.length ? " (" + traces.length + ")" : "");
      if (!selectedTraceId && traces[0]) selectedTraceId = traces[0].trace_id;
      if (selectedTraceId && !traces.some((tr) => tr.trace_id === selectedTraceId)) {
        selectedTraceId = traces[0] ? traces[0].trace_id : null;
      }
      renderTraceList();
      renderSelectedTrace();
    }

    async function clearTraces() {
      await fetch("/api/traces", { method: "DELETE" });
      selectedTraceId = null;
      await fetchTraces();
    }

    function statusBadgeClass(status) {
      if (status === "ok") return "badge ok";
      if (status === "error") return "badge error";
      if (status === "skipped") return "badge skipped";
      return "badge planned";
    }

    function statusLabel(status) {
      if (status === "ok") return t("statusOk");
      if (status === "error") return t("statusError");
      if (status === "skipped") return t("statusSkipped");
      if (status === "planned") return t("statusPlanned");
      return String(status || "").toUpperCase();
    }

    function renderTraceList() {
      const box = document.getElementById("trace-list");
      box.replaceChildren();
      if (!traces.length) {
        const empty = document.createElement("div");
        empty.className = "muted";
        empty.textContent = t("noTraces");
        box.appendChild(empty);
        return;
      }
      traces.forEach((tr) => {
        const item = document.createElement("div");
        item.className = "trace-item" + (tr.trace_id === selectedTraceId ? " active" : "");
        const top = document.createElement("div");
        top.className = "row";
        top.style.justifyContent = "space-between";
        const name = document.createElement("span");
        name.className = "tool-name";
        name.textContent = tr.pipeline || tr.tool || "trace";
        const st = tr.dry_run ? "planned" : tr.ok ? "ok" : "error";
        const pill = document.createElement("span");
        pill.className = statusBadgeClass(st);
        pill.textContent = statusLabel(st);
        top.append(name, pill);

        const meta = document.createElement("div");
        meta.className = "muted";
        meta.textContent = (Number(tr.total_latency_ms || 0).toFixed(2)) + " ms · " + (tr.recorded_at || "");
        item.append(top, meta);
        item.onclick = () => { selectedTraceId = tr.trace_id; renderTraceList(); renderSelectedTrace(); };
        box.appendChild(item);
      });
    }

    function renderSelectedTrace() {
      const panel = document.getElementById("trace-detail");
      panel.replaceChildren();
      const tr = traces.find((x) => x.trace_id === selectedTraceId);
      if (!tr) {
        const empty = document.createElement("div");
        empty.className = "muted";
        empty.textContent = t("noTraces");
        panel.appendChild(empty);
        return;
      }

      const header = document.createElement("div");
      header.className = "row";
      header.style.justifyContent = "space-between";
      const h2 = document.createElement("strong");
      h2.style.fontSize = "16px";
      h2.textContent = tr.pipeline || tr.tool || "trace";
      const overall = tr.dry_run ? "planned" : tr.ok ? "ok" : "error";
      const pill = document.createElement("span");
      pill.className = statusBadgeClass(overall);
      pill.textContent = statusLabel(overall);
      header.append(h2, pill);
      panel.appendChild(header);

      const summary = tr.summary || { succeeded: tr.ok ? 1 : 0, failed: tr.ok ? 0 : 1, skipped: 0 };
      const kpis = document.createElement("div");
      kpis.className = "kpis";
      [
        [t("totalLatency"), Number(tr.total_latency_ms || 0).toFixed(2) + " ms"],
        [t("succeeded"), String(summary.succeeded || 0)],
        [t("failed"), String(summary.failed || 0)],
        [t("skipped"), String(summary.skipped || 0)],
      ].forEach(([label, val]) => {
        const card = document.createElement("div");
        card.className = "kpi";
        const l = document.createElement("div");
        l.className = "muted";
        l.textContent = label;
        const v = document.createElement("div");
        v.className = "kpi-val";
        v.textContent = val;
        card.append(l, v);
        kpis.appendChild(card);
      });
      panel.appendChild(kpis);

      const wfTitle = document.createElement("strong");
      wfTitle.style.fontSize = "13px";
      wfTitle.textContent = t("stepTimeline");
      panel.appendChild(wfTitle);

      const steps = Array.isArray(tr.steps) ? tr.steps : [];
      const maxLat = Math.max(0.001, ...steps.map((s) => Number(s.latency_ms || 0)));

      steps.forEach((step) => {
        const row = document.createElement("div");
        row.className = "wf-row";

        const top = document.createElement("div");
        top.className = "row";
        top.style.justifyContent = "space-between";

        const left = document.createElement("div");
        left.className = "row";
        const wave = document.createElement("span");
        wave.className = "badge planned";
        wave.textContent = t("waveLabel") + " " + (step.level ?? 0);
        const idEl = document.createElement("span");
        idEl.className = "tool-name";
        idEl.textContent = step.id + " (" + step.tool + ")";
        const stBadge = document.createElement("span");
        stBadge.className = statusBadgeClass(step.status);
        stBadge.textContent = statusLabel(step.status);
        left.append(wave, idEl, stBadge);

        const latEl = document.createElement("span");
        latEl.className = "muted";
        latEl.textContent = Number(step.latency_ms || 0).toFixed(2) + " ms";
        top.append(left, latEl);
        row.appendChild(top);

        const barWrap = document.createElement("div");
        barWrap.className = "wf-bar-wrap";
        const bar = document.createElement("div");
        bar.className = "wf-bar " + (step.status || "");
        const pct = step.status === "skipped" || step.status === "planned"
          ? 0
          : Math.max(4, Math.min(100, Math.round((Number(step.latency_ms || 0) / maxLat) * 100)));
        bar.style.width = pct + "%";
        barWrap.appendChild(bar);
        row.appendChild(barWrap);

        if (step.skip_reason || step.error) {
          const note = document.createElement("div");
          note.className = "muted";
          note.style.color = step.error ? "#ff7b72" : "#e3b341";
          note.textContent = step.error || step.skip_reason;
          row.appendChild(note);
        }

        const det = document.createElement("details");
        const sum = document.createElement("summary");
        sum.textContent = t("resolvedArgs") + " / " + t("stepOutput");
        const pre = document.createElement("pre");
        pre.style.minHeight = "80px";
        pre.style.marginTop = "6px";
        pre.textContent = JSON.stringify({ resolved_args: step.resolved_args ?? step.args ?? {}, output: step.output ?? null }, null, 2);
        det.append(sum, pre);
        row.appendChild(det);

        panel.appendChild(row);
      });
    }

    fetch("/api/tools").then((r) => r.json()).then((data) => {
      tools = data;
      renderList();
      if (tools[0]) selectTool(tools[0]);
      setLang("en");
      fetchTraces();
    });
  </script>
</body>
</html>`;
}

const HTML = buildHtml();

export function createPlaygroundServer({ repoRoot = REPO_ROOT } = {}) {
  const traceStore = [];
  let traceCounter = 0;

  function recordTrace(entry) {
    traceCounter += 1;
    const enriched = {
      trace_id: `tr-${traceCounter}`,
      recorded_at: new Date().toISOString(),
      ...entry,
    };
    traceStore.unshift(enriched);
    if (traceStore.length > MAX_STORED_TRACES) {
      traceStore.length = MAX_STORED_TRACES;
    }
    return enriched;
  }

  return http.createServer(async (req, res) => {
    try {
      const urlPath = (req.url || "/").split("?")[0];

      if (req.method === "GET" && urlPath === "/") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        return res.end(HTML);
      }

      if (req.method === "GET" && urlPath === "/api/tools") {
        const { data } = await runPython(["--list-tools"], { repoRoot });
        return sendJson(res, 200, data);
      }

      if (req.method === "GET" && urlPath === "/api/pipelines/samples") {
        return sendJson(res, 200, { ok: true, samples: SAMPLE_PIPELINES });
      }

      if (req.method === "GET" && urlPath === "/api/traces") {
        return sendJson(res, 200, { ok: true, count: traceStore.length, traces: traceStore });
      }

      if (req.method === "DELETE" && urlPath === "/api/traces") {
        const cleared = traceStore.length;
        traceStore.length = 0;
        return sendJson(res, 200, { ok: true, cleared });
      }

      if (req.method === "POST" && urlPath === "/api/call") {
        const parsed = await parseJsonRequestBody(req, res);
        if (!parsed) return;

        const toolName = typeof parsed.name === "string" ? parsed.name.trim() : "";
        if (!toolName) {
          return sendJson(res, 400, { ok: false, error: "Tool 'name' is required" });
        }

        let serializedArgs = "{}";
        let argsForTrace = {};
        if (parsed.args !== undefined && parsed.args !== null) {
          if (typeof parsed.args === "string") {
            serializedArgs = parsed.args;
            try {
              argsForTrace = JSON.parse(parsed.args || "{}");
            } catch {
              argsForTrace = parsed.args;
            }
          } else if (typeof parsed.args === "object" && !Array.isArray(parsed.args)) {
            serializedArgs = JSON.stringify(parsed.args);
            argsForTrace = parsed.args;
          } else {
            return sendJson(res, 400, { ok: false, error: "'args' must be a JSON object or JSON string" });
          }
        }

        const started = performance.now();
        const { data: result } = await runPython(["--call-tool", toolName, "--args", serializedArgs], { repoRoot });
        const latencyMs = Number((performance.now() - started).toFixed(3));
        const ok = Boolean(result && result.ok);

        recordTrace({
          kind: "tool",
          ok,
          dry_run: false,
          pipeline: toolName,
          tool: toolName,
          total_latency_ms: latencyMs,
          levels: [[toolName]],
          summary: { total: 1, succeeded: ok ? 1 : 0, failed: ok ? 0 : 1, skipped: 0 },
          steps: [
            {
              id: toolName,
              tool: toolName,
              level: 0,
              depends_on: [],
              status: ok ? "ok" : "error",
              latency_ms: latencyMs,
              resolved_args: argsForTrace,
              output: result,
              error: ok ? undefined : result?.error,
            },
          ],
        });

        return sendJson(res, 200, result);
      }

      if (req.method === "POST" && (urlPath === "/api/pipeline/validate" || urlPath === "/api/pipeline/run")) {
        const parsed = await parseJsonRequestBody(req, res);
        if (!parsed) return;

        const spec = parsed.pipeline && typeof parsed.pipeline === "object" && !Array.isArray(parsed.pipeline)
          ? parsed.pipeline
          : Array.isArray(parsed.steps)
            ? parsed
            : null;
        if (!spec) {
          return sendJson(res, 400, { ok: false, valid: false, error: "Expected 'pipeline' object with 'steps'" });
        }

        const isValidate = urlPath === "/api/pipeline/validate";
        const dryRun = isValidate || Boolean(parsed.dry_run);
        const continueOnError = Boolean(parsed.continue_on_error);

        // Fast JS structural + DAG check first for instant feedback on obvious schema/cycle errors.
        const draftCheck = validatePipelineDraft(spec);
        if (!draftCheck.valid) {
          return sendJson(res, 400, {
            ok: false,
            valid: false,
            error: draftCheck.errors[0],
            errors: draftCheck.errors,
            ...(draftCheck.cycle ? { cycle: draftCheck.cycle } : {}),
          });
        }

        const cliArgs = ["--pipeline", "-"];
        if (dryRun) cliArgs.push("--dry-run");
        if (continueOnError) cliArgs.push("--continue-on-error");
        if (parsed.vars !== undefined && parsed.vars !== null) {
          if (typeof parsed.vars !== "object" || Array.isArray(parsed.vars)) {
            return sendJson(res, 400, { ok: false, error: "'vars' must be a JSON object" });
          }
          cliArgs.push("--vars", JSON.stringify(parsed.vars));
        }

        const { exitCode, data } = await runPython(cliArgs, {
          repoRoot,
          stdinText: JSON.stringify(spec),
        });

        if (exitCode === 2 || data?.valid === false) {
          return sendJson(res, 400, data);
        }

        if (!isValidate) {
          const stored = recordTrace({ kind: "pipeline", ...data });
          return sendJson(res, 200, stored);
        }
        return sendJson(res, 200, data);
      }

      return sendJson(res, 404, { ok: false, error: "Not found" });
    } catch (error) {
      return sendJson(res, 500, { ok: false, error: String(error.message || error) });
    }
  });
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  createPlaygroundServer().listen(PORT, HOST, () => {
    console.log(`Local AI Tools Playground v2 running at http://${HOST}:${PORT}`);
  });
}
