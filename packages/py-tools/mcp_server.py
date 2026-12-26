#!/usr/bin/env python3
"""Zero-dependency MCP (Model Context Protocol) stdio server for local-ai-tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Ensure `core` is importable whether run from repo root or packages/py-tools.
THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from core.registry import ToolRegistry
from core.tools import build_default_registry

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "local-ai-tools", "version": "0.2.0"}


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
                "capabilities": {"tools": {"listChanged": False}},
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
    parser = argparse.ArgumentParser(description="Run local-ai-tools as an MCP stdio server.")
    parser.add_argument("--root", type=Path, default=Path("."), help="Workspace root directory for file tools")
    parser.add_argument("--memory-db", type=Path, default=None, help="SQLite file path for local memory")
    parser.add_argument(
        "--profile",
        choices=("all", "minimal", "coding", "data", "remote"),
        default="all",
        help="Tool profile to expose (smaller profiles improve 7B-8B local model accuracy)",
    )
    args = parser.parse_args(argv)
    if not args.root.exists() or not args.root.is_dir():
        parser.error(f"--root must be an existing directory: {args.root}")
    registry = build_default_registry(root_dir=args.root, memory_db=args.memory_db, profile=args.profile)
    return serve_stdio(registry)


if __name__ == "__main__":
    raise SystemExit(main())
