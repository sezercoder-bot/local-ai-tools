"""Dual-compatible tool registry (MCP + OpenAI/Ollama function calling)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

from core.telemetry import ToolTelemetry


class ToolError(Exception):
    """Actionable error returned to the calling model."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]

    def to_mcp(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.parameters,
        }

    def to_openai(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """Stores tool definitions and executes calls with local-model-safe responses."""

    def __init__(self, root_dir: Path | None = None, profile: str = "all") -> None:
        self._tools: dict[str, ToolSpec] = {}
        self.root_dir: Path | None = root_dir.resolve() if root_dir is not None else None
        self.profile: str = profile
        self.telemetry: ToolTelemetry = ToolTelemetry()

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def has_tool(self, name: str) -> bool:
        return isinstance(name, str) and name in self._tools

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def keep_only(self, allowed: set[str]) -> None:
        self._tools = {name: spec for name, spec in self._tools.items() if name in allowed}

    def list_mcp_tools(self) -> list[dict[str, Any]]:
        return [spec.to_mcp() for spec in self._tools.values()]

    def list_openai_tools(self) -> list[dict[str, Any]]:
        return [spec.to_openai() for spec in self._tools.values()]

    def call(self, name: str, arguments: dict[str, Any] | str | None = None) -> dict[str, Any]:
        started = perf_counter()

        def _finish(result: dict[str, Any], metric_name: str | None = None) -> dict[str, Any]:
            elapsed_ms = (perf_counter() - started) * 1000.0
            key = metric_name if metric_name is not None else (name if isinstance(name, str) and name.strip() else "<invalid>")
            self.telemetry.record(key, ok=bool(result.get("ok", False)), latency_ms=elapsed_ms)
            return result

        if not isinstance(name, str) or not name.strip():
            return _finish(
                {
                    "ok": False,
                    "error": "Tool name must be a non-empty string.",
                    "hint": f"Choose one of: {', '.join(self._tools.keys())}",
                },
                metric_name="<invalid>",
            )
        spec = self._tools.get(name)
        if spec is None:
            return _finish(
                {
                    "ok": False,
                    "error": f"Unknown tool: {name}",
                    "hint": f"Choose one of: {', '.join(self._tools.keys())}",
                },
                metric_name=name,
            )

        if arguments is None:
            parsed: dict[str, Any] = {}
        elif isinstance(arguments, str):
            try:
                loaded = json.loads(arguments) if arguments.strip() else {}
            except ValueError as error:
                return _finish(
                    {
                        "ok": False,
                        "error": f"Invalid JSON arguments: {error}",
                        "hint": "Pass a valid JSON object matching the tool parameters.",
                    },
                    metric_name=name,
                )
            if not isinstance(loaded, dict):
                return _finish(
                    {
                        "ok": False,
                        "error": "Tool arguments must be a JSON object.",
                        "hint": "Wrap parameters in a JSON object like {\"key\": \"value\"}.",
                    },
                    metric_name=name,
                )
            parsed = loaded
        elif isinstance(arguments, dict):
            parsed = arguments
        else:
            return _finish(
                {
                    "ok": False,
                    "error": "Unsupported arguments format.",
                    "hint": "Pass a dictionary of named arguments.",
                },
                metric_name=name,
            )

        try:
            payload = spec.handler(parsed)
        except ToolError as error:
            response: dict[str, Any] = {"ok": False, "error": error.message}
            if error.hint:
                response["hint"] = error.hint
            return _finish(response, metric_name=name)
        except Exception as error:  # pragma: no cover - defensive fallback
            return _finish(
                {
                    "ok": False,
                    "error": f"Tool execution failed: {error}",
                    "hint": "Check parameter values and retry with simpler inputs.",
                },
                metric_name=name,
            )

        if not isinstance(payload, dict):
            return _finish(
                {
                    "ok": False,
                    "error": f"Tool '{name}' returned a non-object result.",
                    "hint": "Tool handlers must return a dictionary payload.",
                },
                metric_name=name,
            )

        return _finish({"ok": True, **payload}, metric_name=name)
