"""Developer intelligence tools: offline Context7, Serena-style symbol refs, Repomix packer, deps & env checks."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int, iter_text_files, resolve_within_root


def register_dev_intel_tools(registry: ToolRegistry, root: Path) -> None:
    def local_docs_index(args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query") or "").strip()
        limit = clamp_int(args.get("limit"), default=5, minimum=1, maximum=20)
        if not query:
            raise ToolError("query is required.", hint="Pass a topic or keyword to search local Markdown docs.")
        terms = [t for t in re.findall(r"[^\W_]+", query.casefold()) if len(t) >= 2]
        if not terms:
            raise ToolError("query must contain searchable words.")

        scored: list[tuple[int, dict[str, Any]]] = []
        for path in iter_text_files(root, "*.md", root=root):
            try:
                text = path.read_text(encoding="utf-8-sig", errors="ignore")
            except OSError:
                continue
            sections = re.split(r"(?m)^(?=#{1,3}\s+)", text)
            for section in sections:
                clean = section.strip()
                if not clean:
                    continue
                lower = clean.casefold()
                score = sum(lower.count(term) for term in terms)
                if score > 0:
                    first_line = clean.splitlines()[0].lstrip("#").strip()
                    scored.append((
                        score,
                        {
                            "file": path.relative_to(root).as_posix(),
                            "heading": first_line[:120],
                            "score": score,
                            "excerpt": clean[:700],
                        },
                    ))
        scored.sort(key=lambda item: item[0], reverse=True)
        hits = [item[1] for item in scored[:limit]]
        return {"query": query, "count": len(hits), "sections": hits}

    def symbol_refs(args: dict[str, Any]) -> dict[str, Any]:
        symbol = str(args.get("symbol") or "").strip()
        subpath = str(args.get("path") or ".")
        limit = clamp_int(args.get("limit"), default=30, minimum=1, maximum=100)
        if not symbol or not re.match(r"^[A-Za-z_]\w*$", symbol):
            raise ToolError("symbol must be a valid identifier.", hint="Example: 'ToolRegistry' or 'scanTree'.")
        target = resolve_within_root(root, subpath)
        if not target.exists():
            raise ToolError(f"Path not found: {subpath}")

        word_re = re.compile(rf"\b{re.escape(symbol)}\b")
        def_re = re.compile(rf"^\s*(?:export\s+)?(?:async\s+)?(?:def|class|func|type|function|interface|const)\s+(?:\([^)]+\)\s+)?{re.escape(symbol)}\b")
        definitions: list[dict[str, Any]] = []
        references: list[dict[str, Any]] = []

        for file_path in iter_text_files(target, root=root):
            try:
                lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            rel = file_path.relative_to(root).as_posix()
            for line_no, line in enumerate(lines, 1):
                if not word_re.search(line):
                    continue
                entry = {"file": rel, "line": line_no, "snippet": line.strip()[:160]}
                if def_re.match(line):
                    definitions.append(entry)
                elif len(references) < limit:
                    references.append(entry)

        return {
            "symbol": symbol,
            "definition_count": len(definitions),
            "reference_count": len(references),
            "definitions": definitions[:20],
            "references": references,
        }

    def repo_pack(args: dict[str, Any]) -> dict[str, Any]:
        subpath = str(args.get("path") or ".")
        file_glob = str(args.get("glob") or "*")
        max_chars = clamp_int(args.get("max_chars"), default=8000, minimum=1000, maximum=24000)
        target = resolve_within_root(root, subpath)
        if not target.exists():
            raise ToolError(f"Path not found: {subpath}")

        parts: list[str] = []
        included: list[str] = []
        used = 0
        truncated = False
        for file_path in iter_text_files(target, file_glob, root=root):
            rel = file_path.relative_to(root).as_posix()
            try:
                body = file_path.read_text(encoding="utf-8-sig", errors="ignore")
            except OSError:
                continue
            block = f"### {rel}\n```\n{body.strip()}\n```\n"
            if used + len(block) > max_chars:
                remaining = max_chars - used
                if remaining > 200:
                    parts.append(block[:remaining] + "\n...[truncated]")
                    included.append(rel)
                truncated = True
                break
            parts.append(block)
            included.append(rel)
            used += len(block)

        return {
            "path": subpath,
            "files_included": len(included),
            "files": included,
            "truncated": truncated,
            "packed_chars": sum(len(p) for p in parts),
            "bundle": "\n".join(parts),
        }

    def deps_inspect(args: dict[str, Any]) -> dict[str, Any]:
        subpath = str(args.get("path") or ".")
        target = resolve_within_root(root, subpath)
        if not target.exists():
            raise ToolError(f"Path not found: {subpath}")

        manifests: list[dict[str, Any]] = []
        for path in iter_text_files(target, root=root):
            name = path.name
            rel = path.relative_to(root).as_posix()
            if name == "package.json":
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except ValueError:
                    continue
                manifests.append({
                    "ecosystem": "node",
                    "file": rel,
                    "dependencies": list((data.get("dependencies") or {}).keys()),
                    "devDependencies": list((data.get("devDependencies") or {}).keys()),
                })
            elif name == "go.mod":
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
                mod = next((l.split()[1] for l in lines if l.startswith("module ")), "")
                reqs = [l.strip().split()[0] for l in lines if l.strip().startswith("require ")]
                manifests.append({"ecosystem": "go", "file": rel, "module": mod, "requires": reqs})
            elif name == "requirements.txt":
                reqs = [
                    l.strip() for l in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                    if l.strip() and not l.strip().startswith("#")
                ]
                manifests.append({"ecosystem": "python", "file": rel, "dependencies": reqs[:50]})
            elif name == "pyproject.toml":
                text = path.read_text(encoding="utf-8", errors="ignore")
                deps = re.findall(r'^\s*"([A-Za-z0-9_.-]+[^"]*)"', text, flags=re.MULTILINE)
                manifests.append({"ecosystem": "python", "file": rel, "dependencies": deps[:50]})

        return {"count": len(manifests), "manifests": manifests}

    def env_check(args: dict[str, Any]) -> dict[str, Any]:
        example_rel = str(args.get("example_path") or ".env.example")
        env_rel = str(args.get("env_path") or ".env")
        example_file = resolve_within_root(root, example_rel)
        env_file = resolve_within_root(root, env_rel)

        def parse_keys(file_path: Path) -> set[str]:
            if not file_path.exists() or not file_path.is_file():
                return set()
            keys: set[str] = set()
            for line in file_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key = stripped.split("=", 1)[0].strip()
                if key:
                    keys.add(key)
            return keys

        if not example_file.exists():
            raise ToolError(f"Example env file not found: {example_rel}", hint="Specify example_path to your template env file.")
        expected = parse_keys(example_file)
        actual = parse_keys(env_file)
        return {
            "example_file": example_rel,
            "env_file_exists": env_file.exists(),
            "expected_count": len(expected),
            "missing_keys": sorted(expected - actual),
            "extra_keys": sorted(actual - expected),
            "note": "Values are never read or returned for security.",
        }

    registry.register(ToolSpec(
        name="local_docs_index",
        description="Offline Context7 alternative: search and retrieve relevant sections from local Markdown docs.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Topic or keyword to search in local .md files"},
                "limit": {"type": "integer", "description": "Max sections to return (default 5)"},
            },
            "required": ["query"],
        },
        handler=local_docs_index,
    ))
    registry.register(ToolSpec(
        name="symbol_refs",
        description="Serena-style symbol navigator: find definitions and references of a function/class/type across the repo.",
        parameters={
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Exact identifier name (e.g. 'ToolRegistry')"},
                "path": {"type": "string", "description": "Relative search directory (default '.')"},
                "limit": {"type": "integer", "description": "Max references to return (default 30)"},
            },
            "required": ["symbol"],
        },
        handler=symbol_refs,
    ))
    registry.register(ToolSpec(
        name="repo_pack",
        description="Repomix / Gitingest alternative: pack a directory into a bounded Markdown bundle for local model context.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative directory or file path (default '.')"},
                "glob": {"type": "string", "description": "Filename pattern like '*.py' (default '*')"},
                "max_chars": {"type": "integer", "description": "Max total bundle characters (default 8000)"},
            },
        },
        handler=repo_pack,
    ))
    registry.register(ToolSpec(
        name="deps_inspect",
        description="Scan package.json, go.mod, requirements.txt, and pyproject.toml to summarize project dependencies.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative root directory to scan (default '.')"},
            },
        },
        handler=deps_inspect,
    ))
    registry.register(ToolSpec(
        name="env_check",
        description="Compare .env.example keys against .env without ever exposing secret values.",
        parameters={
            "type": "object",
            "properties": {
                "example_path": {"type": "string", "description": "Template env file (default '.env.example')"},
                "env_path": {"type": "string", "description": "Actual env file (default '.env')"},
            },
        },
        handler=env_check,
    ))
