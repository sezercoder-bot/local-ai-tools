"""Remote & local LLM control tools for Ollama and OpenAI-compatible servers (llama.cpp, LM Studio, vLLM)."""

from __future__ import annotations

import json
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int


def _validate_host(raw_host: str | None, default_host: str) -> str:
    host = (raw_host or default_host).strip().rstrip("/")
    parsed = urlsplit(host)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ToolError(f"Invalid server host: {host}", hint="Use http://127.0.0.1:11434 or another http(s) URL.")
    return host


def _http_json(url: str, payload: dict[str, Any] | None = None, timeout: float = 15.0) -> tuple[dict[str, Any], float]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = Request(url, data=data, headers=headers)
    started = perf_counter()
    try:
        with urlopen(req, timeout=timeout) as resp:
            elapsed_ms = round((perf_counter() - started) * 1000, 1)
            body = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(body) if body.strip() else {}
            if not isinstance(parsed, dict):
                raise ToolError(f"Unexpected non-object JSON from {url}")
            return parsed, elapsed_ms
    except HTTPError as error:
        detail = error.read(1024).decode("utf-8", errors="replace").strip()
        raise ToolError(f"Server returned HTTP {error.code}: {detail or error.reason}") from error
    except (URLError, OSError) as error:
        raise ToolError(f"Could not reach LLM server at {url}: {error}", hint="Check host URL and whether the server is running.") from error
    except ValueError as error:
        raise ToolError(f"Invalid JSON returned from {url}: {error}") from error


def register_remote_llm_tools(registry: ToolRegistry) -> None:
    def llm_health(args: dict[str, Any]) -> dict[str, Any]:
        backend = str(args.get("backend") or "ollama").strip().lower()
        default_host = "http://127.0.0.1:11434" if backend == "ollama" else "http://127.0.0.1:8080"
        host = _validate_host(args.get("host"), default_host)
        endpoint = "/api/version" if backend == "ollama" else "/v1/models"
        data, elapsed_ms = _http_json(f"{host}{endpoint}", timeout=5.0)
        return {
            "backend": backend,
            "host": host,
            "healthy": True,
            "latency_ms": elapsed_ms,
            "version": data.get("version") if backend == "ollama" else None,
            "model_count": len(data.get("data", [])) if backend != "ollama" and isinstance(data.get("data"), list) else None,
        }

    def llm_models(args: dict[str, Any]) -> dict[str, Any]:
        backend = str(args.get("backend") or "ollama").strip().lower()
        default_host = "http://127.0.0.1:11434" if backend == "ollama" else "http://127.0.0.1:8080"
        host = _validate_host(args.get("host"), default_host)
        if backend == "ollama":
            data, elapsed_ms = _http_json(f"{host}/api/tags", timeout=10.0)
            models = [
                {
                    "name": m.get("name"),
                    "size_gb": round(m["size"] / 1_000_000_000, 2) if isinstance(m.get("size"), int) else None,
                    "quantization": (m.get("details") or {}).get("quantization_level") if isinstance(m.get("details"), dict) else None,
                }
                for m in (data.get("models") or [])
                if isinstance(m, dict)
            ]
        else:
            data, elapsed_ms = _http_json(f"{host}/v1/models", timeout=10.0)
            models = [{"name": m.get("id")} for m in (data.get("data") or []) if isinstance(m, dict)]
        return {"backend": backend, "host": host, "latency_ms": elapsed_ms, "count": len(models), "models": models[:100]}

    def llm_running(args: dict[str, Any]) -> dict[str, Any]:
        host = _validate_host(args.get("host"), "http://127.0.0.1:11434")
        data, elapsed_ms = _http_json(f"{host}/api/ps", timeout=10.0)
        running = [
            {
                "name": m.get("name"),
                "size_vram_gb": round(m["size_vram"] / 1_000_000_000, 2) if isinstance(m.get("size_vram"), int) else None,
                "expires_at": m.get("expires_at"),
            }
            for m in (data.get("models") or [])
            if isinstance(m, dict)
        ]
        return {"host": host, "latency_ms": elapsed_ms, "count": len(running), "running": running}

    def llm_unload(args: dict[str, Any]) -> dict[str, Any]:
        model = str(args.get("model") or "").strip()
        if not model:
            raise ToolError("model is required.", hint="Call llm_running first to see loaded model names.")
        host = _validate_host(args.get("host"), "http://127.0.0.1:11434")
        data, elapsed_ms = _http_json(
            f"{host}/api/generate",
            payload={"model": model, "prompt": "", "keep_alive": 0, "stream": False},
            timeout=20.0,
        )
        return {
            "host": host,
            "model": model,
            "unloaded": bool(data.get("done", True)),
            "done_reason": data.get("done_reason", "unload"),
            "latency_ms": elapsed_ms,
        }

    def llm_chat(args: dict[str, Any]) -> dict[str, Any]:
        backend = str(args.get("backend") or "ollama").strip().lower()
        model = str(args.get("model") or "").strip()
        prompt = str(args.get("prompt") or "").strip()
        system = str(args.get("system") or "").strip()
        max_tokens = clamp_int(args.get("max_tokens"), default=256, minimum=1, maximum=4096)
        if not model or not prompt:
            raise ToolError("Both model and prompt are required.")
        default_host = "http://127.0.0.1:11434" if backend == "ollama" else "http://127.0.0.1:8080"
        host = _validate_host(args.get("host"), default_host)

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        if backend == "ollama":
            data, elapsed_ms = _http_json(
                f"{host}/api/chat",
                payload={"model": model, "messages": messages, "stream": False, "options": {"num_predict": max_tokens}},
                timeout=120.0,
            )
            reply = str((data.get("message") or {}).get("content") or "").strip()
        else:
            data, elapsed_ms = _http_json(
                f"{host}/v1/chat/completions",
                payload={"model": model, "messages": messages, "max_tokens": max_tokens, "stream": False},
                timeout=120.0,
            )
            choices = data.get("choices") or []
            reply = str((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""

        return {"backend": backend, "host": host, "model": model, "latency_ms": elapsed_ms, "reply": reply[:4000]}

    registry.register(ToolSpec(
        name="llm_health",
        description="Check health, latency, and version of a local or remote Ollama / OpenAI-compatible AI server.",
        parameters={
            "type": "object",
            "properties": {
                "backend": {"type": "string", "description": "ollama (default) or openai"},
                "host": {"type": "string", "description": "Server URL (e.g. http://127.0.0.1:11434 or LAN/Tailscale URL)"},
            },
        },
        handler=llm_health,
    ))
    registry.register(ToolSpec(
        name="llm_models",
        description="List installed/available models on a local or remote Ollama / llama.cpp / LM Studio / vLLM server.",
        parameters={
            "type": "object",
            "properties": {
                "backend": {"type": "string", "description": "ollama (default) or openai"},
                "host": {"type": "string", "description": "Server URL"},
            },
        },
        handler=llm_models,
    ))
    registry.register(ToolSpec(
        name="llm_running",
        description="Show which Ollama models are currently loaded in RAM/VRAM with memory usage and expiry.",
        parameters={
            "type": "object",
            "properties": {
                "host": {"type": "string", "description": "Ollama server URL (default http://127.0.0.1:11434)"},
            },
        },
        handler=llm_running,
    ))
    registry.register(ToolSpec(
        name="llm_unload",
        description="Safely unload a running Ollama model from RAM/VRAM (keep_alive=0) to free memory remotely.",
        parameters={
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Loaded Ollama model tag to unload"},
                "host": {"type": "string", "description": "Ollama server URL (default http://127.0.0.1:11434)"},
            },
            "required": ["model"],
        },
        handler=llm_unload,
    ))
    registry.register(ToolSpec(
        name="llm_chat",
        description="Send a prompt remotely to a local/LAN Ollama or OpenAI-compatible model and return the response + latency.",
        parameters={
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Model name/tag"},
                "prompt": {"type": "string", "description": "Prompt text"},
                "system": {"type": "string", "description": "Optional system prompt"},
                "backend": {"type": "string", "description": "ollama (default) or openai"},
                "host": {"type": "string", "description": "Server URL"},
                "max_tokens": {"type": "integer", "description": "Max tokens (default 256)"},
            },
            "required": ["model", "prompt"],
        },
        handler=llm_chat,
    ))
