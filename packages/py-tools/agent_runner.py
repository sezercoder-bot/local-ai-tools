#!/usr/bin/env python3
"""Direct tool-calling CLI runner & benchmark for Ollama and OpenAI-compatible local servers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from core.pipeline import PipelineValidationError, load_pipeline_spec, run_pipeline
from core.registry import ToolRegistry
from core.tools import build_default_registry

SYSTEM_PROMPT = (
    "You are a concise local assistant with access to workspace tools. "
    "Call tools when you need real files, web content, calculations, or saved notes. "
    "Never invent file contents or tool outputs."
)

BENCHMARK_CASES = [
    {
        "id": "math_calc",
        "prompt": "Use safe_calc to compute (125 * 4) + sqrt(144) and reply with the exact number.",
        "expected_tool": "safe_calc",
        "expected_text": "512",
    },
    {
        "id": "repo_explore",
        "prompt": "Use repo_tree to list files in '.' and name the main README file.",
        "expected_tool": "repo_tree",
        "expected_text": "README.md",
    },
    {
        "id": "doc_read",
        "prompt": "Use doc_read on README.md (first 5 lines) and state the main title.",
        "expected_tool": "doc_read",
        "expected_text": "Local AI Tools",
    },
    {
        "id": "code_lookup",
        "prompt": "Use code_search to find where class ToolRegistry is defined and report the filename.",
        "expected_tool": "code_search",
        "expected_text": "registry.py",
    },
    {
        "id": "json_extract",
        "prompt": "Use json_query on shared/mcp-config.example.json to find the MCP server command.",
        "expected_tool": "json_query",
        "expected_text": "python3",
    },
]


def _post_json(url: str, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    try:
        request = Request(url, data=body, headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=timeout) as response:
            parsed = json.loads(response.read().decode("utf-8", errors="replace"))
    except HTTPError as error:
        detail = error.read(2048).decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"HTTP {error.code} from {url}: {detail or error.reason}") from error
    except (URLError, TimeoutError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise RuntimeError(f"Could not connect to {url}: {reason}") from error
    except ValueError as error:
        raise RuntimeError(f"Invalid JSON or URL for {url}: {error}") from error
    if not isinstance(parsed, dict):
        raise RuntimeError(f"Expected JSON object from {url}, got {type(parsed).__name__}")
    return parsed


def run_tool_loop_trace(
    registry: ToolRegistry,
    backend: str,
    host: str,
    model: str,
    prompt: str,
    max_steps: int = 6,
    timeout: float = 120.0,
) -> tuple[str, list[str]]:
    if backend not in ("ollama", "openai"):
        raise ValueError(f"Unsupported backend: {backend!r}. Use 'ollama' or 'openai'.")
    if max_steps < 1:
        raise ValueError("max_steps must be at least 1.")
    if timeout <= 0:
        raise ValueError("timeout must be positive.")
    base = host.rstrip("/")
    tools = registry.list_openai_tools()
    called_tools: list[str] = []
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
            message = data.get("message")
            if not isinstance(message, dict):
                raise RuntimeError("Ollama server returned malformed 'message' payload.")
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                raise RuntimeError("Ollama server returned malformed 'tool_calls' payload.")
            if not tool_calls:
                return str(message.get("content") or "").strip(), called_tools
            messages.append(message)
            for call in tool_calls:
                if not isinstance(call, dict):
                    continue
                fn = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = str(fn.get("name") or "")
                called_tools.append(name)
                result = registry.call(name, fn.get("arguments"))
                messages.append({
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                })
        else:
            data = _post_json(
                f"{base}/v1/chat/completions",
                {"model": model, "messages": messages, "tools": tools, "stream": False},
                timeout=timeout,
            )
            choices = data.get("choices") or []
            if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                raise RuntimeError("OpenAI-compatible server returned no valid choices.")
            message = choices[0].get("message")
            if not isinstance(message, dict):
                raise RuntimeError("OpenAI-compatible server returned malformed 'message' payload.")
            tool_calls = message.get("tool_calls") or []
            if not isinstance(tool_calls, list):
                raise RuntimeError("OpenAI-compatible server returned malformed 'tool_calls' payload.")
            if not tool_calls:
                return str(message.get("content") or "").strip(), called_tools
            messages.append(message)
            for call in tool_calls:
                if not isinstance(call, dict):
                    continue
                fn = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = str(fn.get("name") or "")
                called_tools.append(name)
                result = registry.call(name, fn.get("arguments"))
                messages.append({
                    "role": "tool",
                    "tool_call_id": call.get("id", name),
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                })

    return "Stopped after reaching max tool-calling steps without a final answer.", called_tools


def run_tool_loop(
    registry: ToolRegistry,
    backend: str,
    host: str,
    model: str,
    prompt: str,
    max_steps: int = 6,
    timeout: float = 120.0,
) -> str:
    answer, _tools = run_tool_loop_trace(registry, backend, host, model, prompt, max_steps, timeout)
    return answer


def run_benchmark(
    registry: ToolRegistry,
    backend: str,
    host: str,
    model: str,
    timeout: float = 120.0,
) -> str:
    rows = ["| Case | Expected Tool | Called Tools | Result | Time |", "| --- | --- | --- | --- | ---: |"]
    passed = 0
    total_time = 0.0
    for case in BENCHMARK_CASES:
        started = perf_counter()
        answer, called = run_tool_loop_trace(registry, backend, host, model, case["prompt"], max_steps=4, timeout=timeout)
        elapsed = perf_counter() - started
        total_time += elapsed
        tool_ok = case["expected_tool"] in called
        text_ok = case["expected_text"].casefold() in answer.casefold()
        ok = tool_ok and text_ok
        passed += int(ok)
        rows.append(
            f"| `{case['id']}` | `{case['expected_tool']}` | `{', '.join(called) or 'none'}` | "
            f"{'PASS' if ok else 'FAIL'} | {elapsed:.2f} s |"
        )
    pct = round((passed / len(BENCHMARK_CASES)) * 100)
    return "\n".join([
        "# Local Tool-Calling Benchmark",
        "",
        f"- **Model:** `{model}` (`{backend}`)",
        f"- **Score:** `{passed}/{len(BENCHMARK_CASES)}` ({pct}%)",
        f"- **Total time:** `{total_time:.2f} s`",
        "",
        *rows,
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run local-ai-tools with Ollama or OpenAI-compatible local models.")
    parser.add_argument("--root", type=Path, default=Path("."), help="Workspace root directory")
    parser.add_argument("--memory-db", type=Path, default=None, help="SQLite file path for local memory")
    parser.add_argument(
        "--profile",
        choices=("all", "minimal", "coding", "data", "remote"),
        default="all",
        help="Tool profile to expose (default: all)",
    )
    parser.add_argument("--list-tools", action="store_true", help="Print registered tools as JSON and exit")
    parser.add_argument("--call-tool", help="Directly invoke one tool by name without calling a model")
    parser.add_argument("--args", default="{}", help="JSON arguments for --call-tool")
    parser.add_argument("--pipeline", help="Run a declarative JSON pipeline file (or '-' for stdin, or inline JSON object)")
    parser.add_argument("--dry-run", action="store_true", help="Validate --pipeline and output execution plan without calling tools")
    parser.add_argument("--vars", default=None, help="JSON object overriding pipeline vars for --pipeline")
    parser.add_argument("--continue-on-error", action="store_true", help="Continue executing unaffected/fallback steps after a pipeline error")
    parser.add_argument("--bench", action="store_true", help="Run the 5-case local tool-calling benchmark")
    parser.add_argument("--backend", choices=("ollama", "openai"), default="ollama")
    parser.add_argument("--host", help="Server base URL (default: Ollama 11434 or OpenAI 8080)")
    parser.add_argument("--model", help="Local model name (e.g. qwen2.5-coder:7b)")
    parser.add_argument("--prompt", help="User prompt for the tool-calling loop")
    parser.add_argument("--max-steps", type=int, default=6, help="Maximum tool rounds (default: 6)")
    parser.add_argument("--timeout", type=float, default=120.0, help="HTTP timeout in seconds")
    args = parser.parse_args(argv)
    if not args.root.exists() or not args.root.is_dir():
        parser.error(f"--root must be an existing directory: {args.root}")
    if args.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0")

    vars_override: dict[str, Any] | None = None
    if args.vars is not None:
        try:
            loaded_vars = json.loads(args.vars)
        except ValueError as error:
            parser.error(f"--vars must be valid JSON: {error}")
        if not isinstance(loaded_vars, dict):
            parser.error("--vars must be a JSON object")
        vars_override = loaded_vars

    registry = build_default_registry(root_dir=args.root, memory_db=args.memory_db, profile=args.profile)

    if args.list_tools:
        print(json.dumps(registry.list_openai_tools(), ensure_ascii=False, indent=2))
        return 0

    if args.call_tool:
        outcome = registry.call(args.call_tool, args.args)
        print(json.dumps(outcome, ensure_ascii=False, indent=2, default=str))
        return 0 if outcome.get("ok") else 1

    if args.pipeline:
        raw_pipe = args.pipeline.strip()
        try:
            if raw_pipe == "-":
                text = sys.stdin.read()
                try:
                    spec = json.loads(text)
                except ValueError as error:
                    raise PipelineValidationError(f"Invalid pipeline JSON from stdin: {error}") from error
            elif raw_pipe.startswith("{"):
                try:
                    spec = json.loads(raw_pipe)
                except ValueError as error:
                    raise PipelineValidationError(f"Invalid inline pipeline JSON: {error}") from error
            else:
                spec = load_pipeline_spec(Path(raw_pipe))
            trace = run_pipeline(
                spec,
                registry,
                dry_run=args.dry_run,
                vars_override=vars_override,
                continue_on_error=args.continue_on_error,
            )
        except PipelineValidationError as error:
            print(json.dumps(error.to_dict(), ensure_ascii=False, indent=2))
            return 2
        except OSError as error:
            print(json.dumps({"ok": False, "error": f"Failed to read pipeline: {error}"}, ensure_ascii=False, indent=2))
            return 1
        print(json.dumps(trace, ensure_ascii=False, indent=2, default=str))
        return 0 if trace.get("ok") else 1

    default_host = "http://127.0.0.1:11434" if args.backend == "ollama" else "http://127.0.0.1:8080"

    if args.bench:
        if not args.model:
            parser.error("--model is required with --bench")
        try:
            print(run_benchmark(registry, args.backend, args.host or default_host, args.model, args.timeout))
        except RuntimeError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        return 0

    if not args.model or not args.prompt:
        parser.error("--model and --prompt are required unless using --list-tools, --call-tool, --pipeline, or --bench")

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
