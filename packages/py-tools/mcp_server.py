#!/usr/bin/env python3
"""Zero-dependency MCP v2 (Model Context Protocol) stdio server for local-ai-tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote

# Ensure `core` is importable whether run from repo root or packages/py-tools.
THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools import TOOL_PROFILES, build_default_registry
from core.tools_workspace import IGNORED_DIRS, resolve_within_root

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "local-ai-tools", "version": "2.0.0"}

TELEMETRY_RESOURCE_URI = "lat://telemetry/metrics"
WORKSPACE_INFO_URI = "lat://workspace/info"
PROFILES_RESOURCE_URI = "lat://tools/profiles"
WORKSPACE_FILE_PREFIX = "lat://workspace/file/"
MAX_RESOURCE_CHARS = 16000

_WELL_KNOWN_DOCS = (
    ("README.md", "Project README", "text/markdown"),
    ("TOOLS_CATALOG.md", "Tools Catalog", "text/markdown"),
    ("CHANGELOG.md", "Changelog", "text/markdown"),
    ("shared/tool-contract.md", "Local-Model Tool Contract", "text/markdown"),
)


PROMPT_DEFINITIONS: dict[str, dict[str, Any]] = {
    "code_review": {
        "name": "code_review",
        "description": "Structured local code review workflow using git_status, git_diff, symbol_refs, and todo_scan.",
        "arguments": [
            {"name": "focus", "description": "Optional review focus area (e.g. security, performance, tests)", "required": False},
            {"name": "lang", "description": "Output language: en or tr (default: en)", "required": False},
        ],
    },
    "repo_onboarding": {
        "name": "repo_onboarding",
        "description": "Explore an unfamiliar repository cleanly with repo_tree, deps_inspect, and doc_read.",
        "arguments": [
            {"name": "path", "description": "Relative directory to inspect (default: '.')", "required": False},
            {"name": "lang", "description": "Output language: en or tr (default: en)", "required": False},
        ],
    },
    "debug_logs": {
        "name": "debug_logs",
        "description": "Triage errors in a log file with log_tail, code_search, and think_step.",
        "arguments": [
            {"name": "log_path", "description": "Relative path to the log file", "required": True},
            {"name": "level", "description": "Severity filter such as ERROR or WARN (default: ERROR)", "required": False},
        ],
    },
    "data_profile": {
        "name": "data_profile",
        "description": "Analyze a local CSV or JSON dataset using csv_profile, json_schema_infer, and safe_calc.",
        "arguments": [
            {"name": "path", "description": "Relative path to the CSV or JSON file", "required": True},
        ],
    },
    "pipeline_design": {
        "name": "pipeline_design",
        "description": "Design a declarative local-ai-tools JSON DAG pipeline for a multi-step workflow.",
        "arguments": [
            {"name": "goal", "description": "Goal the multi-step pipeline should accomplish", "required": True},
        ],
    },
}


def register_telemetry_tool(registry: ToolRegistry) -> None:
    """Optionally register a tool exposing live in-memory telemetry alongside the MCP resource."""

    def telemetry_metrics(args: dict[str, Any]) -> dict[str, Any]:
        if args.get("reset") is True:
            registry.telemetry.reset()
        return registry.telemetry.snapshot()

    registry.register(
        ToolSpec(
            name="telemetry_metrics",
            description="Return in-memory per-tool telemetry metrics (call count, avg/p95 latency, error rate).",
            parameters={
                "type": "object",
                "properties": {
                    "reset": {"type": "boolean", "description": "If true, reset in-memory counters before returning snapshot"},
                },
            },
            handler=telemetry_metrics,
        )
    )


def _guess_mime(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".md":
        return "text/markdown"
    if suffix in {".json", ".jsonl"}:
        return "application/json"
    if suffix == ".csv":
        return "text/csv"
    return "text/plain"


def list_mcp_resources(registry: ToolRegistry) -> list[dict[str, Any]]:
    """Return all available MCP resources for the active workspace and server."""

    resources: list[dict[str, Any]] = [
        {
            "uri": TELEMETRY_RESOURCE_URI,
            "name": "Tool Telemetry Metrics",
            "description": "Live in-memory per-tool metrics: call count, avg/p95 latency, and error rate.",
            "mimeType": "application/json",
        },
        {
            "uri": WORKSPACE_INFO_URI,
            "name": "Workspace Overview",
            "description": "Configured workspace root, active tool profile, registered tools, and top-level entries.",
            "mimeType": "application/json",
        },
        {
            "uri": PROFILES_RESOURCE_URI,
            "name": "Tool Profiles",
            "description": "Focused tool profiles (minimal, coding, data, remote, all) for local models.",
            "mimeType": "application/json",
        },
    ]

    root = registry.root_dir
    if root is not None and root.is_dir():
        for rel_path, label, mime in _WELL_KNOWN_DOCS:
            candidate = root / rel_path
            try:
                resolved = resolve_within_root(root, rel_path)
            except ToolError:
                continue
            if candidate.exists() and resolved.is_file():
                resources.append(
                    {
                        "uri": f"{WORKSPACE_FILE_PREFIX}{rel_path}",
                        "name": label,
                        "description": f"Workspace document: {rel_path}",
                        "mimeType": mime,
                    }
                )
    return resources


def list_mcp_resource_templates() -> list[dict[str, Any]]:
    return [
        {
            "uriTemplate": f"{WORKSPACE_FILE_PREFIX}{{path}}",
            "name": "Workspace Text File",
            "description": "Read a UTF-8 file safely within the configured workspace root (bounded to 16,000 chars).",
            "mimeType": "text/plain",
        }
    ]


def read_mcp_resource(uri: str, registry: ToolRegistry) -> dict[str, Any]:
    """Resolve an MCP resource URI into a standard MCP resources/read payload."""

    if uri == TELEMETRY_RESOURCE_URI:
        payload = registry.telemetry.snapshot()
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(payload, ensure_ascii=False, indent=2),
                }
            ]
        }

    if uri == PROFILES_RESOURCE_URI:
        payload = {
            "active_profile": registry.profile,
            "active_tool_count": len(registry.names()),
            "active_tools": registry.names(),
            "profiles": {name: sorted(tools) for name, tools in sorted(TOOL_PROFILES.items())},
        }
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(payload, ensure_ascii=False, indent=2),
                }
            ]
        }

    if uri == WORKSPACE_INFO_URI:
        root = registry.root_dir
        top_entries: list[str] = []
        if root is not None and root.is_dir():
            for child in sorted(root.iterdir(), key=lambda p: p.name):
                if child.name in IGNORED_DIRS:
                    continue
                top_entries.append(child.name + ("/" if child.is_dir() else ""))
                if len(top_entries) >= 80:
                    break
        payload = {
            "root_dir": str(root) if root is not None else None,
            "profile": registry.profile,
            "tool_count": len(registry.names()),
            "tools": registry.names(),
            "top_entries": top_entries,
        }
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps(payload, ensure_ascii=False, indent=2),
                }
            ]
        }

    if uri.startswith(WORKSPACE_FILE_PREFIX):
        root = registry.root_dir
        if root is None or not root.is_dir():
            raise LookupError("Workspace root is not configured for file resources.")
        rel_raw = unquote(uri[len(WORKSPACE_FILE_PREFIX) :]).strip()
        if not rel_raw:
            raise ValueError("Workspace file URI must specify a relative path.")
        try:
            target = resolve_within_root(root, rel_raw)
        except ToolError as error:
            raise ValueError(error.message) from error
        if not target.exists() or not target.is_file():
            raise LookupError(f"Resource file not found: {rel_raw}")
        try:
            content = target.read_text(encoding="utf-8-sig")
        except UnicodeError as error:
            raise ValueError(f"Resource file is not UTF-8 text: {rel_raw}") from error
        if len(content) > MAX_RESOURCE_CHARS:
            content = content[:MAX_RESOURCE_CHARS] + "\n...[truncated]"
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": _guess_mime(target),
                    "text": content,
                }
            ]
        }

    raise LookupError(f"Resource not found: {uri}")


def list_mcp_prompts() -> list[dict[str, Any]]:
    return [dict(PROMPT_DEFINITIONS[name]) for name in sorted(PROMPT_DEFINITIONS.keys())]


def get_mcp_prompt(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    spec = PROMPT_DEFINITIONS.get(name)
    if spec is None:
        raise ValueError(f"Unknown prompt: {name}")

    for arg_def in spec.get("arguments", []):
        arg_name = arg_def["name"]
        if arg_def.get("required"):
            val = arguments.get(arg_name)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Missing required prompt argument: {arg_name}")

    lang = str(arguments.get("lang") or "en").strip().lower()
    is_tr = lang == "tr"

    if name == "code_review":
        focus = str(arguments.get("focus") or ("genel kod kalitesi, hata yönetimi ve testler" if is_tr else "correctness, edge cases, and tests")).strip()
        text = (
            f"1) git_status ve git_diff ile mevcut değişiklikleri incele.\n"
            f"2) Değiştirilen sembollerin referanslarını symbol_refs ile doğrula ve todo_scan çalıştır.\n"
            f"3) Odak alanı: {focus}. Kısa, eyleme dönük bir kod inceleme özeti yaz."
            if is_tr
            else f"1) Inspect current workspace changes using git_status and git_diff.\n"
            f"2) Verify modified symbol usages with symbol_refs and check annotations via todo_scan.\n"
            f"3) Focus on: {focus}. Produce a concise, actionable code review summary."
        )
    elif name == "repo_onboarding":
        target_path = str(arguments.get("path") or ".").strip() or "."
        text = (
            f"1) '{target_path}' dizinini repo_tree (max_depth=2) ile tara.\n"
            f"2) deps_inspect ve doc_read (README.md) kullanarak mimariyi ve giriş noktalarını çıkar.\n"
            f"3) Yeni bir geliştirici için 5 maddelik özet hazırla."
            if is_tr
            else f"1) Explore '{target_path}' with repo_tree (max_depth=2).\n"
            f"2) Run deps_inspect and doc_read (README.md) to map architecture and entry points.\n"
            f"3) Summarize how the repository is organized in 5 concise bullet points."
        )
    elif name == "debug_logs":
        log_path = str(arguments["log_path"]).strip()
        level = str(arguments.get("level") or "ERROR").strip().upper()
        text = (
            f"1) Call log_tail on '{log_path}' with level='{level}' to inspect recent failures.\n"
            f"2) Use code_search to locate the source lines throwing the error.\n"
            f"3) Record hypotheses via think_step and propose a minimal root-cause fix."
        )
    elif name == "data_profile":
        data_path = str(arguments["path"]).strip()
        text = (
            f"1) Inspect '{data_path}' using csv_profile (for CSV) or json_schema_infer & json_query (for JSON).\n"
            f"2) Check completeness, anomalies, and compute summary ratios with safe_calc.\n"
            f"3) Report key findings in a compact table."
        )
    else:  # pipeline_design
        goal = str(arguments["goal"]).strip()
        text = (
            f"Design a declarative local-ai-tools JSON DAG pipeline to achieve: {goal}.\n"
            f"Use step ids, explicit depends_on edges, {{{{steps.<id>.output.<field>}}}} variable interpolation, "
            f"and safe 'when' conditions. Validate the spec with `--dry-run` before execution."
        )

    return {
        "description": spec["description"],
        "messages": [
            {
                "role": "user",
                "content": {
                    "type": "text",
                    "text": text,
                },
            }
        ],
    }


def handle_rpc_message(message: dict[str, Any], registry: ToolRegistry) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 message and return a response object (or None for notifications)."""

    msg_id = message.get("id")
    method = message.get("method")
    raw_params = message.get("params")

    if "jsonrpc" in message and message.get("jsonrpc") != "2.0":
        return _error(msg_id, -32600, "Invalid Request: jsonrpc must be '2.0'")

    if not isinstance(method, str) or not method.strip():
        return _error(msg_id, -32600, "Invalid Request: missing method")

    # Notifications (no id) do not receive a JSON-RPC response.
    if msg_id is None:
        return None

    if raw_params is None:
        params: dict[str, Any] = {}
    elif isinstance(raw_params, dict):
        params = raw_params
    else:
        return _error(msg_id, -32602, "Invalid params: expected JSON object")

    if method == "initialize":
        return _result(
            msg_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                    "prompts": {"listChanged": False},
                },
                "serverInfo": SERVER_INFO,
            },
        )

    if method == "ping":
        return _result(msg_id, {})

    if method == "tools/list":
        return _result(msg_id, {"tools": registry.list_mcp_tools()})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or not name.strip():
            return _error(msg_id, -32602, "Invalid params: tool 'name' is required")
        if arguments is not None and not isinstance(arguments, (dict, str)):
            return _error(msg_id, -32602, "Invalid params: 'arguments' must be an object or JSON string")
        outcome = registry.call(name, arguments)
        return _result(
            msg_id,
            {
                "content": [{"type": "text", "text": json.dumps(outcome, ensure_ascii=False, indent=2, default=str)}],
                "isError": not outcome.get("ok", False),
            },
        )

    if method == "resources/list":
        return _result(msg_id, {"resources": list_mcp_resources(registry)})

    if method == "resources/templates/list":
        return _result(msg_id, {"resourceTemplates": list_mcp_resource_templates()})

    if method == "resources/read":
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri.strip():
            return _error(msg_id, -32602, "Invalid params: resource 'uri' is required")
        try:
            payload = read_mcp_resource(uri.strip(), registry)
        except LookupError as error:
            return _error(msg_id, -32002, str(error))
        except ValueError as error:
            return _error(msg_id, -32602, str(error))
        return _result(msg_id, payload)

    if method == "prompts/list":
        return _result(msg_id, {"prompts": list_mcp_prompts()})

    if method == "prompts/get":
        name = params.get("name")
        arguments = params.get("arguments")
        if not isinstance(name, str) or not name.strip():
            return _error(msg_id, -32602, "Invalid params: prompt 'name' is required")
        if arguments is None:
            parsed_args: dict[str, Any] = {}
        elif isinstance(arguments, dict):
            parsed_args = arguments
        else:
            return _error(msg_id, -32602, "Invalid params: prompt 'arguments' must be a JSON object")
        try:
            payload = get_mcp_prompt(name.strip(), parsed_args)
        except ValueError as error:
            return _error(msg_id, -32602, str(error))
        return _result(msg_id, payload)

    return _error(msg_id, -32601, f"Method not found: {method}")


def _result(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def serve_stdio(registry: ToolRegistry) -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError as error:
            reply = _error(None, -32700, f"Parse error: {error}")
        else:
            if not isinstance(message, dict):
                reply = _error(None, -32600, "Invalid Request: expected JSON object")
            else:
                try:
                    reply = handle_rpc_message(message, registry)
                except Exception as error:  # pragma: no cover - defensive server boundary
                    reply = _error(message.get("id"), -32603, f"Internal error: {error}")
        if reply is not None:
            try:
                sys.stdout.write(json.dumps(reply, ensure_ascii=False, default=str) + "\n")
                sys.stdout.flush()
            except BrokenPipeError:
                return 0
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run local-ai-tools as an MCP v2 stdio server.")
    parser.add_argument("--root", type=Path, default=Path("."), help="Workspace root directory for file tools")
    parser.add_argument("--memory-db", type=Path, default=None, help="SQLite file path for local memory")
    parser.add_argument(
        "--profile",
        choices=("all", "minimal", "coding", "data", "remote"),
        default="all",
        help="Tool profile to expose (smaller profiles improve 7B-8B local model accuracy)",
    )
    parser.add_argument(
        "--enable-telemetry-tool",
        action="store_true",
        help="Also expose telemetry_metrics as an MCP tool in addition to lat://telemetry/metrics resource",
    )
    args = parser.parse_args(argv)
    if not args.root.exists() or not args.root.is_dir():
        parser.error(f"--root must be an existing directory: {args.root}")
    registry = build_default_registry(root_dir=args.root, memory_db=args.memory_db, profile=args.profile)
    if args.enable_telemetry_tool:
        register_telemetry_tool(registry)
    return serve_stdio(registry)


if __name__ == "__main__":
    raise SystemExit(main())
