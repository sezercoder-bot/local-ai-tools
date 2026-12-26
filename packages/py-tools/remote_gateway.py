#!/usr/bin/env python3
"""Token-protected Remote Control Gateway + mobile-friendly EN/TR UI for local AI models & all 40 tools."""

from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from core.registry import ToolRegistry
from core.tools import build_default_registry

REMOTE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Local AI Remote Control</title>
  <style>
    :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#58a6ff; --ok:#238636; --danger:#da3633; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); }
    header { display:flex; justify-content:space-between; align-items:center; padding:14px 18px; background:var(--card); border-bottom:1px solid var(--border); }
    h1 { margin:0; font-size:17px; }
    .wrap { max-width:960px; margin:16px auto; padding:0 14px; display:grid; gap:14px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px; display:grid; gap:10px; }
    .row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
    input, select, textarea { background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:6px; padding:8px 10px; font-size:14px; }
    input.grow, select.grow, textarea { flex:1; min-width:180px; }
    textarea { width:100%; min-height:80px; font-family:ui-monospace,monospace; }
    button { background:#21262d; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:8px 12px; cursor:pointer; font-size:13px; }
    button.ok { background:var(--ok); border-color:#2ea043; font-weight:600; }
    button.danger { background:var(--danger); border-color:#f85149; }
    button.tab.active { border-color:var(--accent); color:var(--accent); }
    pre { margin:0; background:var(--bg); border:1px solid var(--border); border-radius:8px; padding:12px; overflow:auto; max-height:360px; font-size:12px; white-space:pre-wrap; }
    .muted { color:var(--muted); font-size:12px; }
    .hidden { display:none; }
    .hist-item { font-family:ui-monospace,monospace; font-size:12px; padding:4px 8px; border-radius:4px; background:var(--bg); border:1px solid var(--border); cursor:pointer; }
  </style>
</head>
<body>
  <header>
    <h1 id="t-title">Local AI Remote Control</h1>
    <div class="row">
      <button class="tab active" id="tab-llm" onclick="switchTab('llm')">Remote LLM</button>
      <button class="tab" id="tab-tools" onclick="switchTab('tools')">All Tools</button>
      <button onclick="setLang('en')">EN</button>
      <button onclick="setLang('tr')">TR</button>
    </div>
  </header>
  <div class="wrap">
    <div class="card">
      <div class="row">
        <input id="token" type="password" class="grow" placeholder="Bearer Token" onchange="loadTools()" />
        <input id="llm-host" class="grow" value="http://127.0.0.1:11434" placeholder="LLM Host URL" />
        <select id="backend">
          <option value="ollama">ollama</option>
          <option value="openai">openai (llama.cpp / LM Studio / vLLM)</option>
        </select>
      </div>
    </div>

    <div id="panel-llm" class="card">
      <div class="row">
        <button onclick="callTool('port_check', {})" id="b-ports">Scan Local Ports</button>
        <button onclick="callTool('llm_health', hostArgs())" id="b-health">Health</button>
        <button onclick="callTool('llm_models', hostArgs())" id="b-models">List Models</button>
        <button onclick="callTool('llm_running', {host: val('llm-host')})" id="b-running">Running (VRAM)</button>
      </div>
      <div class="row">
        <input id="model" class="grow" placeholder="Model name (e.g. qwen2.5-coder:7b)" />
        <button class="danger" onclick="callTool('llm_unload', {model: val('model'), host: val('llm-host')})" id="b-unload">Unload VRAM</button>
      </div>
      <textarea id="prompt" placeholder="Send a prompt remotely to your local AI..."></textarea>
      <div class="row">
        <button class="ok" onclick="callTool('llm_chat', {...hostArgs(), model: val('model'), prompt: val('prompt')})" id="b-send">Send Prompt</button>
      </div>
    </div>

    <div id="panel-tools" class="card hidden">
      <div class="row">
        <select id="tool-select" class="grow"></select>
        <button onclick="loadTools()" id="b-refresh">Load Tools</button>
      </div>
      <textarea id="tool-args">{}</textarea>
      <div class="row">
        <button class="ok" onclick="runSelectedTool()" id="b-run-tool">Run Selected Tool</button>
      </div>
    </div>

    <div class="card">
      <div class="muted" id="t-out">Output</div>
      <pre id="out">{}</pre>
      <div class="muted" id="t-hist">Recent Calls</div>
      <div id="hist" class="row"></div>
    </div>
  </div>
  <script>
    const I18N = {
      en: { title: "Local AI Remote Control", tabLlm: "Remote LLM", tabTools: "All Tools", ports: "Scan Local Ports", health: "Health", models: "List Models", running: "Running (VRAM)", unload: "Unload VRAM", send: "Send Prompt", refresh: "Load Tools", runTool: "Run Selected Tool", out: "Output", hist: "Recent Calls" },
      tr: { title: "Yerel AI Uzaktan Kontrol", tabLlm: "Uzaktan LLM", tabTools: "Tüm Araçlar", ports: "Yerel Portları Tara", health: "Sağlık", models: "Modelleri Listele", running: "Çalışanlar (VRAM)", unload: "VRAM Boşalt", send: "İstem Gönder", refresh: "Araçları Yükle", runTool: "Seçili Aracı Çalıştır", out: "Çıktı", hist: "Son Çağrılar" }
    };
    const val = (id) => document.getElementById(id).value.trim();
    const hostArgs = () => ({ backend: val("backend"), host: val("llm-host") });
    const history = [];

    function setLang(l) {
      const t = I18N[l];
      document.getElementById("t-title").textContent = t.title;
      document.getElementById("tab-llm").textContent = t.tabLlm;
      document.getElementById("tab-tools").textContent = t.tabTools;
      document.getElementById("b-ports").textContent = t.ports;
      document.getElementById("b-health").textContent = t.health;
      document.getElementById("b-models").textContent = t.models;
      document.getElementById("b-running").textContent = t.running;
      document.getElementById("b-unload").textContent = t.unload;
      document.getElementById("b-send").textContent = t.send;
      document.getElementById("b-refresh").textContent = t.refresh;
      document.getElementById("b-run-tool").textContent = t.runTool;
      document.getElementById("t-out").textContent = t.out;
      document.getElementById("t-hist").textContent = t.hist;
    }

    function switchTab(tab) {
      document.getElementById("panel-llm").classList.toggle("hidden", tab !== "llm");
      document.getElementById("panel-tools").classList.toggle("hidden", tab !== "tools");
      document.getElementById("tab-llm").classList.toggle("active", tab === "llm");
      document.getElementById("tab-tools").classList.toggle("active", tab === "tools");
      if (tab === "tools") loadTools();
    }

    async function loadTools() {
      const tok = val("token");
      if (!tok) return;
      const res = await fetch("/api/tools", { headers: { "Authorization": "Bearer " + tok } });
      const data = await res.json();
      if (!data.ok || !Array.isArray(data.tools)) return;
      const sel = document.getElementById("tool-select");
      sel.innerHTML = "";
      data.tools.forEach(t => {
        const opt = document.createElement("option");
        opt.value = t.function.name;
        opt.textContent = t.function.name + " — " + t.function.description.slice(0, 60);
        sel.appendChild(opt);
      });
    }

    function runSelectedTool() {
      const name = document.getElementById("tool-select").value;
      try {
        const args = JSON.parse(document.getElementById("tool-args").value || "{}");
        callTool(name, args);
      } catch (e) {
        document.getElementById("out").textContent = JSON.stringify({ ok: false, error: "Invalid JSON: " + e.message }, null, 2);
      }
    }

    function pushHistory(name, args) {
      history.unshift({ name, args });
      if (history.length > 10) history.pop();
      const box = document.getElementById("hist");
      box.innerHTML = "";
      history.forEach(item => {
        const chip = document.createElement("span");
        chip.className = "hist-item";
        chip.textContent = item.name;
        chip.onclick = () => callTool(item.name, item.args);
        box.appendChild(chip);
      });
    }

    async function callTool(name, args) {
      document.getElementById("out").textContent = "...";
      pushHistory(name, args);
      const res = await fetch("/api/call", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Authorization": "Bearer " + val("token") },
        body: JSON.stringify({ name, arguments: args })
      });
      document.getElementById("out").textContent = JSON.stringify(await res.json(), null, 2);
    }
  </script>
</body>
</html>
"""


def create_remote_gateway(
    host: str,
    port: int,
    token: str,
    registry: ToolRegistry,
) -> ThreadingHTTPServer:
    """Create a token-protected HTTP server exposing local AI tools remotely."""

    cleaned_token = (token or "").strip()
    if not cleaned_token:
        raise ValueError("Remote gateway token must not be empty.")
    expected = cleaned_token.encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            except BrokenPipeError:
                return

        def _authorized(self) -> bool:
            header = self.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return False
            supplied = header[7:].strip().encode("utf-8")
            return hmac.compare_digest(supplied, expected)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/":
                body = REMOTE_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if not self._authorized():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Unauthorized. Provide Authorization: Bearer <token>."})
                return
            if self.path == "/api/health":
                self._send_json(HTTPStatus.OK, {"ok": True, "service": "local-ai-remote-gateway", "tools": len(registry.names())})
                return
            if self.path == "/api/tools":
                self._send_json(HTTPStatus.OK, {"ok": True, "tools": registry.list_openai_tools()})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if not self._authorized():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Unauthorized. Provide Authorization: Bearer <token>."})
                return
            if self.path != "/api/call":
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0:
                    raise ValueError("Content-Length must be non-negative")
                if length > 1_000_000:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Payload too large"})
                    return
                body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                payload = json.loads(body)
                if not isinstance(payload, dict):
                    raise ValueError("Expected JSON object")
            except (UnicodeDecodeError, ValueError) as error:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Invalid JSON: {error}"})
                return

            name = str(payload.get("name") or "")
            arguments = payload.get("arguments", {})
            outcome = registry.call(name, arguments)
            status = HTTPStatus.OK if outcome.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, outcome)

    return ThreadingHTTPServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a token-protected Remote Control Gateway for local AI models.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (use 0.0.0.0 only on trusted LAN/Tailscale)")
    parser.add_argument("--port", type=int, default=4174, help="HTTP port (default: 4174)")
    parser.add_argument("--root", type=Path, default=Path("."), help="Workspace root directory")
    parser.add_argument("--profile", choices=("all", "minimal", "coding", "data", "remote"), default="all")
    parser.add_argument("--token", default=os.environ.get("LAT_REMOTE_TOKEN", ""), help="Bearer API token (auto-generated if omitted)")
    args = parser.parse_args(argv)
    if not (1 <= args.port <= 65535):
        parser.error("--port must be between 1 and 65535")
    if not args.root.exists() or not args.root.is_dir():
        parser.error(f"--root must be an existing directory: {args.root}")

    token = args.token.strip() or secrets.token_urlsafe(24)
    registry = build_default_registry(root_dir=args.root, profile=args.profile)
    server = create_remote_gateway(args.host, args.port, token, registry)
    print(f"Local AI Remote Control Gateway listening on http://{args.host}:{args.port} (profile={args.profile}, tools={len(registry.names())})")
    print(f"Bearer Token: {token}")
    print("Tip: Pair with Tailscale or SSH port-forwarding for secure phone/laptop remote access.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
