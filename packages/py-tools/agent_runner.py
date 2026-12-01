#!/usr/bin/env python3
"""Direct tool-calling CLI runner for Ollama and OpenAI-compatible local servers (llama.cpp, LM Studio, vLLM)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from core.registry import ToolRegistry
from core.tools import build_default_registry

SYSTEM_PROMPT = (
    "You are a concise local assistant with access to workspace tools. "
    "Call tools when you need real files, web content, or saved notes. "
    "Never invent file contents or tool outputs."
)


def _post_json(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read(2048).decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"HTTP {error.code} from {url}: {detail or error.reason}") from error
    except URLError as error:
        raise RuntimeError(f"Could not connect to {url}: {error.reason}") from error


def run_tool_loop(
    registry: ToolRegistry,
    backend: str,
    host: str,
    model: str,
    prompt: str,
    max_steps: int = 6,
    timeout: float = 120.0,
) -> str:
    base = host.rstrip("/")
    tools = registry.list_openai_tools()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    for _step in range(max_steps):
        if backend == "ollama":
            data = _post_json(
                f"{base}/api/chat",
                {"model": model, "messages": messages, "tools": tools, "stream": False},
                timeout=timeout,
            )
            message = data.get("message") or {}
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                return str(message.get("content") or "").strip()
            messages.append(message)
            for call in tool_calls:
                fn = call.get("function") or {}
                name = str(fn.get("name") or "")
                result = registry.call(name, fn.get("arguments"))
                messages.append({
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(result, ensure_ascii=False),
                })
        else:
            data = _post_json(
                f"{base}/v1/chat/completions",
                {"model": model, "messages": messages, "tools": tools, "stream": False},
                timeout=timeout,
            )
            choices = data.get("choices") or []
            if not choices:
                raise RuntimeError("OpenAI-compatible server returned no choices.")
            message = choices[0].get("message") or {}
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                return str(message.get("content") or "").strip()
            messages.append(message)
            for call in tool_calls:
                fn = call.get("function") or {}
                name = str(fn.get("name") or "")
                result = registry.call(name, fn.get("arguments"))
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id", name),
                    "content": json.dumps(result, ensure_ascii=False),
                })

    return "Stopped after reaching max tool-calling steps without a final answer."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run local-ai-tools with Ollama or OpenAI-compatible local models.")
    parser.add_argument("--root", type=Path, default=Path("."), help="Workspace root directory")
    parser.add_argument("--memory-db", type=Path, default=None, help="SQLite file path for local memory")
    parser.add_argument("--list-tools", action="store_true", help="Print registered tools as JSON and exit")
    parser.add_argument("--call-tool", help="Directly invoke one tool by name without calling a model")
    parser.add_argument("--args", default="{}", help="JSON arguments for --call-tool")
    parser.add_argument("--backend", choices=("ollama", "openai"), default="ollama")
    parser.add_argument("--host", help="Server base URL (default: Ollama 11434 or OpenAI 8080)")
    parser.add_argument("--model", help="Local model name (e.g. qwen2.5-coder:7b)")
    parser.add_argument("--prompt", help="User prompt for the tool-calling loop")
    parser.add_argument("--max-steps", type=int, default=6, help="Maximum tool rounds (default: 6)")
    parser.add_argument("--timeout", type=float, default=120.0, help="HTTP timeout in seconds")
    args = parser.parse_args(argv)

    registry = build_default_registry(root_dir=args.root, memory_db=args.memory_db)

    if args.list_tools:
        print(json.dumps(registry.list_openai_tools(), ensure_ascii=False, indent=2))
        return 0

    if args.call_tool:
        outcome = registry.call(args.call_tool, args.args)
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
        return 0 if outcome.get("ok") else 1

    if not args.model or not args.prompt:
        parser.error("--model and --prompt are required unless using --list-tools or --call-tool")

    default_host = "http://127.0.0.1:11434" if args.backend == "ollama" else "http://127.0.0.1:8080"
    try:
        answer = run_tool_loop(
            registry=registry,
            backend=args.backend,
            host=args.host or default_host,
            model=args.model,
            prompt=args.prompt,
            max_steps=max(1, args.max_steps),
            timeout=args.timeout,
        )
    except RuntimeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
