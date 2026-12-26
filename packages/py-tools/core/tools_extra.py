"""Extra practical tools: log tailing, Markdown TOC, JSON schema inference, file hashing, and local LLM port check."""

from __future__ import annotations

import hashlib
import json
import re
import socket
from pathlib import Path
from typing import Any

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int, resolve_within_root

KNOWN_LOCAL_LLM_PORTS = [
    {"name": "Ollama", "port": 11434},
    {"name": "llama.cpp (llama-server)", "port": 8080},
    {"name": "LM Studio", "port": 1234},
    {"name": "vLLM / OpenAI local", "port": 8000},
    {"name": "Local Tool Playground", "port": 4173},
]


def _infer_schema(value: Any, depth: int = 0) -> dict[str, Any]:
    if depth > 6:
        return {"type": "any"}
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if isinstance(value, list):
        if not value:
            return {"type": "array", "items": {}}
        return {"type": "array", "items": _infer_schema(value[0], depth + 1)}
    if isinstance(value, dict):
        props = {str(k): _infer_schema(v, depth + 1) for k, v in list(value.items())[:40]}
        return {"type": "object", "properties": props, "required": list(props.keys())}
    return {"type": "string"}


def register_extra_tools(registry: ToolRegistry, root: Path) -> None:
    def log_tail(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        lines_count = clamp_int(args.get("lines"), default=40, minimum=1, maximum=200)
        level = str(args.get("level") or "").strip().upper()
        if not raw_path:
            raise ToolError("path is required.", hint="Pass a relative log or text file path.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"Log file not found: {raw_path}")

        all_lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
        selected = all_lines[-lines_count:]
        if level:
            selected = [line for line in selected if level in line.upper()]
        rendered = "\n".join(selected)
        return {
            "path": target.relative_to(root).as_posix(),
            "total_lines": len(all_lines),
            "returned_lines": len(selected),
            "filter_level": level or None,
            "content": rendered[:4000],
        }

    def markdown_toc(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            raise ToolError("path is required.", hint="Pass a relative .md file path.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"Markdown file not found: {raw_path}")

        headings = []
        toc_lines = []
        in_fence = False
        for line_no, line in enumerate(target.read_text(encoding="utf-8-sig", errors="ignore").splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            match = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
            if match:
                level = len(match.group(1))
                title = match.group(2).strip()
                slug = re.sub(r"[^\w\s-]", "", title.lower()).strip().replace(" ", "-")
                headings.append({"level": level, "title": title, "slug": slug, "line": line_no})
                toc_lines.append(f"{'  ' * (level - 1)}- [{title}](#{slug})")
        return {
            "path": target.relative_to(root).as_posix(),
            "count": len(headings),
            "truncated": len(headings) > 80,
            "headings": headings[:80],
            "toc_markdown": "\n".join(toc_lines[:80]),
        }

    def json_schema_infer(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        raw_text = args.get("json_text")
        if raw_path:
            target = resolve_within_root(root, raw_path)
            if not target.exists() or not target.is_file():
                raise ToolError(f"JSON file not found: {raw_path}")
            source = target.read_text(encoding="utf-8-sig")
        elif isinstance(raw_text, str) and raw_text.strip():
            source = raw_text
        else:
            raise ToolError("Provide either 'path' or 'json_text'.")
        try:
            data = json.loads(source)
        except ValueError as error:
            raise ToolError(f"Invalid JSON input: {error}") from error
        return {"schema": _infer_schema(data)}

    def hash_file(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        algo = str(args.get("algorithm") or "sha256").strip().lower()
        if algo not in {"sha256", "sha1", "md5"}:
            raise ToolError(f"Unsupported algorithm: {algo}", hint="Use sha256, sha1, or md5.")
        if not raw_path:
            raise ToolError("path is required.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"File not found: {raw_path}")
        digest = hashlib.new(algo)
        with target.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return {
            "path": target.relative_to(root).as_posix(),
            "algorithm": algo,
            "size_bytes": target.stat().st_size,
            "digest": digest.hexdigest(),
        }

    def port_check(args: dict[str, Any]) -> dict[str, Any]:
        custom_port = args.get("port")
        if custom_port is not None:
            if isinstance(custom_port, bool):
                raise ToolError("port must be an integer between 1 and 65535.")
            if isinstance(custom_port, float) and not custom_port.is_integer():
                raise ToolError("port must be an integer between 1 and 65535.")
            try:
                parsed_port = int(custom_port)
            except (TypeError, ValueError) as error:
                raise ToolError(f"Invalid port: {custom_port!r}", hint="Provide an integer port between 1 and 65535.") from error
            if not (1 <= parsed_port <= 65535):
                raise ToolError(
                    f"Port out of range: {parsed_port}",
                    hint="Provide a port number between 1 and 65535.",
                )
            targets = [{"name": f"localhost:{parsed_port}", "port": parsed_port}]
        else:
            targets = KNOWN_LOCAL_LLM_PORTS
        results = []
        for item in targets:
            port = item["port"]
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(0.25)
                is_open = sock.connect_ex(("127.0.0.1", port)) == 0
            results.append({"service": item["name"], "host": "127.0.0.1", "port": port, "listening": is_open})
        return {"checked": len(results), "services": results}

    registry.register(ToolSpec(
        name="log_tail",
        description="Read the last N lines of a local log file with optional severity filtering (ERROR, WARN, INFO).",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative log file path"},
                "lines": {"type": "integer", "description": "Number of tail lines 1-200 (default 40)"},
                "level": {"type": "string", "description": "Optional filter keyword like ERROR or WARN"},
            },
            "required": ["path"],
        },
        handler=log_tail,
    ))
    registry.register(ToolSpec(
        name="markdown_toc",
        description="Generate a Markdown table of contents and heading list with line numbers from a local .md file.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative Markdown file path"},
            },
            "required": ["path"],
        },
        handler=markdown_toc,
    ))
    registry.register(ToolSpec(
        name="json_schema_infer",
        description="Quicktype-style helper: infer a compact JSON Schema from a local JSON file or JSON string.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative JSON file path"},
                "json_text": {"type": "string", "description": "Or raw JSON text string"},
            },
        },
        handler=json_schema_infer,
    ))
    registry.register(ToolSpec(
        name="hash_file",
        description="Compute SHA-256, SHA-1, or MD5 checksum and byte size of a local workspace file.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path"},
                "algorithm": {"type": "string", "description": "sha256 (default), sha1, or md5"},
            },
            "required": ["path"],
        },
        handler=hash_file,
    ))
    registry.register(ToolSpec(
        name="port_check",
        description="Check whether common local AI servers (Ollama 11434, llama.cpp 8080, LM Studio 1234, vLLM 8000) are listening on 127.0.0.1.",
        parameters={
            "type": "object",
            "properties": {
                "port": {"type": "integer", "description": "Optional specific localhost port to check"},
            },
        },
        handler=port_check,
    ))
