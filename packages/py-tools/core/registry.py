"""Dual-compatible tool registry (MCP + OpenAI/Ollama function calling)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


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

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def keep_only(self, allowed: set[str]) -> None:
        self._tools = {name: spec for name, spec in self._tools.items() if name in allowed}

    def list_mcp_tools(self) -> list[dict[str, Any]]:
        return [spec.to_mcp() for spec in self._tools.values()]

    def list_openai_tools(self) -> list[dict[str, Any]]:
        return [spec.to_openai() for spec in self._tools.values()]

    def call(self, name: str, arguments: dict[str, Any] | str | None = None) -> dict[str, Any]:
        if not isinstance(name, str) or not name.strip():
            return {
                "ok": False,
                "error": "Tool name must be a non-empty string.",
                "hint": f"Choose one of: {', '.join(self._tools.keys())}",
            }
        spec = self._tools.get(name)
        if spec is None:
            return {
                "ok": False,
                "error": f"Unknown tool: {name}",
                "hint": f"Choose one of: {', '.join(self._tools.keys())}",
            }

        if arguments is None:
            parsed: dict[str, Any] = {}
        elif isinstance(arguments, str):
            try:
                loaded = json.loads(arguments) if arguments.strip() else {}
            except ValueError as error:
                return {
                    "ok": False,
                    "error": f"Invalid JSON arguments: {error}",
                    "hint": "Pass a valid JSON object matching the tool parameters.",
                }
            if not isinstance(loaded, dict):
                return {
                    "ok": False,
                    "error": "Tool arguments must be a JSON object.",
                    "hint": "Wrap parameters in a JSON object like {\"key\": \"value\"}.",
                }
            parsed = loaded
        elif isinstance(arguments, dict):
            parsed = arguments
        else:
            return {
                "ok": False,
                "error": "Unsupported arguments format.",
                "hint": "Pass a dictionary of named arguments.",
            }

        try:
            payload = spec.handler(parsed)
        except ToolError as error:
            response: dict[str, Any] = {"ok": False, "error": error.message}
            if error.hint:
                response["hint"] = error.hint
            return response
        except Exception as error:  # pragma: no cover - defensive fallback
            return {
                "ok": False,
                "error": f"Tool execution failed: {error}",
                "hint": "Check parameter values and retry with simpler inputs.",
            }

        if not isinstance(payload, dict):
            return {
                "ok": False,
                "error": f"Tool '{name}' returned a non-object result.",
                "hint": "Tool handlers must return a dictionary payload.",
            }

        return {"ok": True, **payload}
