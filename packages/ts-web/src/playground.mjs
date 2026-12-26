#!/usr/bin/env node
/**
 * Zero-dependency Local AI Tools Web Playground (EN / TR).
 * Launches a local HTTP UI on 127.0.0.1:4173 to inspect and invoke all 30+ tools live.
 */

import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execFile } from "node:child_process";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../../..");
const RUNNER = path.join(REPO_ROOT, "packages/py-tools/agent_runner.py");
const PORT = Number(process.env.LAT_PORT || 4173);
const HOST = "127.0.0.1";

function runPython(args) {
  return new Promise((resolve, reject) => {
    execFile("python3", [RUNNER, "--root", REPO_ROOT, ...args], { maxBuffer: 2 * 1024 * 1024 }, (err, stdout, stderr) => {
      const trimmed = (stdout || "").trim();
      if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
        try {
          return resolve(JSON.parse(trimmed));
        } catch {
          // fall through
        }
      }
      if (err) return reject(new Error(stderr || err.message));
      resolve({ raw: stdout || "" });
    });
  });
}

const HTML = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Local AI Tools Playground</title>
  <style>
    :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#58a6ff; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); }
    header { display:flex; justify-content:space-between; align-items:center; padding:14px 20px; border-bottom:1px solid var(--border); background:var(--card); }
    h1 { margin:0; font-size:18px; }
    .lang { display:flex; gap:8px; }
    button { background:#21262d; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:6px 12px; cursor:pointer; }
    button.primary { background:#238636; border-color:#2ea043; font-weight:600; }
    button:hover { border-color:var(--accent); }
    main { display:grid; grid-template-columns:300px 1fr; height:calc(100vh - 57px); }
    aside { border-right:1px solid var(--border); padding:12px; overflow:auto; }
    #search { width:100%; padding:8px; margin-bottom:10px; border-radius:6px; border:1px solid var(--border); background:var(--bg); color:var(--text); }
    .tool-item { padding:8px 10px; border-radius:6px; cursor:pointer; margin-bottom:4px; border:1px solid transparent; }
    .tool-item:hover, .tool-item.active { background:var(--card); border-color:var(--accent); }
    .tool-name { font-family:ui-monospace,monospace; font-size:13px; color:var(--accent); }
    .tool-desc { font-size:12px; color:var(--muted); margin-top:2px; }
    section { padding:18px; overflow:auto; display:flex; flex-direction:column; gap:12px; }
    textarea, pre { width:100%; font-family:ui-monospace,monospace; font-size:13px; background:var(--card); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:12px; }
    textarea { min-height:110px; resize:vertical; }
    pre { min-height:240px; overflow:auto; white-space:pre-wrap; }
    .muted { color:var(--muted); font-size:13px; }
  </style>
</head>
<body>
  <header>
    <h1 id="title">Local AI Tools — Interactive Playground</h1>
    <div class="lang">
      <button onclick="setLang('en')">EN</button>
      <button onclick="setLang('tr')">TR</button>
    </div>
  </header>
  <main>
    <aside>
      <input id="search" placeholder="Filter tools..." oninput="renderList()" />
      <div id="list"></div>
    </aside>
    <section>
      <div id="selected-name" class="tool-name"></div>
      <div id="selected-desc" class="muted"></div>
      <label id="lbl-args" class="muted">JSON Arguments</label>
      <textarea id="args">{}</textarea>
      <div><button id="run-btn" class="primary" onclick="runTool()">Run Tool</button></div>
      <label id="lbl-out" class="muted">Output</label>
      <pre id="out">{}</pre>
    </section>
  </main>
  <script>
    const I18N = {
      en: { title: "Local AI Tools — Interactive Playground", search: "Filter tools...", args: "JSON Arguments", run: "Run Tool", out: "Output" },
      tr: { title: "Local AI Tools — Etkileşimli Test Alanı", search: "Araç filtrele...", args: "JSON Argümanları", run: "Aracı Çalıştır", out: "Çıktı" }
    };
    let tools = [], active = null, lang = "en";
    function setLang(next) {
      lang = next;
      const t = I18N[lang];
      document.getElementById("title").textContent = t.title;
      document.getElementById("search").placeholder = t.search;
      document.getElementById("lbl-args").textContent = t.args;
      document.getElementById("run-btn").textContent = t.run;
      document.getElementById("lbl-out").textContent = t.out;
    }
    function renderList() {
      const q = document.getElementById("search").value.toLowerCase();
      const box = document.getElementById("list");
      box.innerHTML = "";
      tools.filter(t => t.function.name.includes(q) || t.function.description.toLowerCase().includes(q)).forEach(t => {
        const div = document.createElement("div");
        div.className = "tool-item" + (active && active.function.name === t.function.name ? " active" : "");
        const nameEl = document.createElement("div");
        nameEl.className = "tool-name";
        nameEl.textContent = t.function.name;
        const descEl = document.createElement("div");
        descEl.className = "tool-desc";
        descEl.textContent = t.function.description;
        div.appendChild(nameEl);
        div.appendChild(descEl);
        div.onclick = () => selectTool(t);
        box.appendChild(div);
      });
    }
    function selectTool(t) {
      active = t;
      document.getElementById("selected-name").textContent = t.function.name;
      document.getElementById("selected-desc").textContent = t.function.description;
      const sample = {};
      const props = (t.function.parameters && t.function.parameters.properties) || {};
      const req = (t.function.parameters && t.function.parameters.required) || [];
      req.forEach(k => { sample[k] = props[k] && props[k].type === "integer" ? 1 : ""; });
      document.getElementById("args").value = JSON.stringify(sample, null, 2);
      renderList();
    }
    async function runTool() {
      if (!active) return;
      document.getElementById("out").textContent = "...";
      const res = await fetch("/api/call", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: active.function.name, args: document.getElementById("args").value })
      });
      document.getElementById("out").textContent = JSON.stringify(await res.json(), null, 2);
    }
    fetch("/api/tools").then(r => r.json()).then(data => { tools = data; renderList(); if (tools[0]) selectTool(tools[0]); });
  </script>
</body>
</html>`;

const MAX_BODY_BYTES = 1_000_000;

export function createPlaygroundServer() {
  return http.createServer(async (req, res) => {
    try {
      if (req.method === "GET" && req.url === "/") {
        res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
        return res.end(HTML);
      }
      if (req.method === "GET" && req.url === "/api/tools") {
        const tools = await runPython(["--list-tools"]);
        res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
        return res.end(JSON.stringify(tools));
      }
      if (req.method === "POST" && req.url === "/api/call") {
        let body = "";
        let totalBytes = 0;
        for await (const chunk of req) {
          totalBytes += Buffer.byteLength(chunk);
          if (totalBytes > MAX_BODY_BYTES) {
            res.writeHead(413, { "Content-Type": "application/json; charset=utf-8" });
            return res.end(JSON.stringify({ ok: false, error: "Payload too large" }));
          }
          body += chunk;
        }
        let parsed;
        try {
          parsed = JSON.parse(body || "{}");
        } catch (parseErr) {
          res.writeHead(400, { "Content-Type": "application/json; charset=utf-8" });
          return res.end(JSON.stringify({ ok: false, error: `Invalid JSON: ${parseErr.message}` }));
        }
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          res.writeHead(400, { "Content-Type": "application/json; charset=utf-8" });
          return res.end(JSON.stringify({ ok: false, error: "Request body must be a JSON object" }));
        }
        const toolName = typeof parsed.name === "string" ? parsed.name.trim() : "";
        if (!toolName) {
          res.writeHead(400, { "Content-Type": "application/json; charset=utf-8" });
          return res.end(JSON.stringify({ ok: false, error: "Tool 'name' is required" }));
        }
        let serializedArgs = "{}";
        if (parsed.args !== undefined && parsed.args !== null) {
          if (typeof parsed.args === "string") {
            serializedArgs = parsed.args;
          } else if (typeof parsed.args === "object" && !Array.isArray(parsed.args)) {
            serializedArgs = JSON.stringify(parsed.args);
          } else {
            res.writeHead(400, { "Content-Type": "application/json; charset=utf-8" });
            return res.end(JSON.stringify({ ok: false, error: "'args' must be a JSON object or JSON string" }));
          }
        }
        const result = await runPython(["--call-tool", toolName, "--args", serializedArgs]);
        res.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
        return res.end(JSON.stringify(result));
      }
      res.writeHead(404, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: false, error: "Not found" }));
    } catch (error) {
      res.writeHead(500, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ ok: false, error: String(error.message || error) }));
    }
  });
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  createPlaygroundServer().listen(PORT, HOST, () => {
    console.log(`Local AI Tools Playground running at http://${HOST}:${PORT}`);
  });
}
