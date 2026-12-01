# Local-Model Tool Contract · Yerel Model Araç Sözleşmesi

All tools across `py-tools` (Python), `go-core` (Go), and `ts-web` (TypeScript) follow these rules so small and medium local models (7B–32B) can call them reliably:

1. **Flat, simple schemas:** Prefer primitive parameters (`string`, `integer`, `boolean`) over deeply nested objects.
2. **Bounded outputs (context-safe):** Never dump unbounded text into the context window. Cap responses (default `4000` characters) and return pagination hints (`page`, `total_pages`, `truncated`).
3. **Actionable errors:** When a call fails (missing file, bad argument, timeout), return a short JSON error with a `hint` telling the model what to try next.
4. **Dual compatibility:** Every tool exposes an OpenAI/Ollama-compatible JSON Schema (`name`, `description`, `parameters`) and can be invoked through both **MCP (JSON-RPC 2.0 stdio)** and direct **Ollama / llama.cpp tool calling**.
5. **Safe defaults:** Read-only by default, ignore `.git`/`node_modules`/`__pycache__`, and restrict file access when a root directory is configured.
