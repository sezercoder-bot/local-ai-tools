"""Workspace, code exploration, symbol outline, safe patching, and TODO scanning tools."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from core.registry import ToolError, ToolRegistry, ToolSpec

GO_CORE_BIN = Path(__file__).resolve().parents[2] / "go-core" / "bin" / "lat-core"


def _try_go_core(args: list[str]) -> dict[str, Any] | None:
    """Use compiled Go lat-core binary when present for faster scans; silently fall back to Python."""
    if not GO_CORE_BIN.is_file() or not os.access(GO_CORE_BIN, os.X_OK):
        return None
    try:
        proc = subprocess.run([str(GO_CORE_BIN), *args], capture_output=True, text=True, timeout=10, check=False)
        if proc.returncode == 0 and proc.stdout.strip().startswith("{"):
            return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return None

IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".pytest_cache",
}

TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".go", ".rs",
    ".md", ".txt", ".json", ".jsonl", ".yaml", ".yml", ".toml", ".ini",
    ".sh", ".sql", ".html", ".css", ".csv", ".xml", ".env",
}

OUTLINE_PATTERNS: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    ".py": [
        ("class", re.compile(r"^\s*class\s+([A-Za-z_]\w*)")),
        ("def", re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)")),
    ],
    ".go": [
        ("type", re.compile(r"^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)")),
        ("func", re.compile(r"^\s*func\s+(?:\([^)]+\)\s+)?([A-Za-z_]\w*)")),
    ],
    ".js": [
        ("class", re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)")),
        ("const", re.compile(r"^\s*(?:export\s+)?const\s+([A-Za-z_]\w*)\s*=\s*(?:async\s+)?\(")),
    ],
    ".ts": [
        ("interface", re.compile(r"^\s*(?:export\s+)?(?:interface|type)\s+([A-Za-z_]\w*)")),
        ("class", re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_]\w*)")),
        ("function", re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)")),
    ],
    ".md": [
        ("heading", re.compile(r"^(#{1,4})\s+(.+?)\s*$")),
    ],
}
OUTLINE_PATTERNS[".mjs"] = OUTLINE_PATTERNS[".js"]
OUTLINE_PATTERNS[".tsx"] = OUTLINE_PATTERNS[".ts"]
OUTLINE_PATTERNS[".jsx"] = OUTLINE_PATTERNS[".js"]

TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|BUG|NOTE)\b[:\s-]*(.*)", re.IGNORECASE)


def resolve_within_root(root_dir: Path, raw_path: str) -> Path:
    base = root_dir.resolve()
    candidate = (base / raw_path).resolve() if not Path(raw_path).is_absolute() else Path(raw_path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as error:
        raise ToolError(
            f"Path escapes workspace root: {raw_path}",
            hint="Use a relative path inside the configured project root.",
        ) from error
    return candidate


def clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        raise ToolError(f"Expected an integer, got boolean: {value!r}")
    if isinstance(value, float) and not value.is_integer():
        raise ToolError(f"Expected an integer, got float: {value!r}")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise ToolError(f"Expected an integer, got: {value!r}") from error
    return max(minimum, min(maximum, parsed))


def parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off", ""}:
            return False
        raise ToolError(f"Expected a boolean, got string: {value!r}")
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ToolError(f"Expected a boolean, got: {value!r}")


def _is_within(path: Path, base: Path) -> bool:
    try:
        path.resolve().relative_to(base)
        return True
    except (OSError, ValueError):
        return False


def iter_text_files(target: Path, file_glob: str = "*", root: Path | None = None) -> list[Path]:
    boundary = (root or target).resolve()
    if target.is_file():
        if not _is_within(target, boundary):
            return []
        if file_glob != "*" and not fnmatch.fnmatch(target.name, file_glob):
            return []
        return [target]
    files: list[Path] = []
    for current, dirs, names in os.walk(target):
        dirs[:] = sorted(
            d for d in dirs
            if d not in IGNORED_DIRS and not (Path(current) / d).is_symlink()
        )
        for name in sorted(names):
            if fnmatch.fnmatch(name, file_glob):
                candidate = Path(current) / name
                if candidate.is_symlink() and not _is_within(candidate, boundary):
                    continue
                if candidate.suffix.lower() in TEXT_EXTENSIONS or candidate.name in {"Makefile", "Dockerfile", "go.mod"}:
                    files.append(candidate)
    return files


def register_workspace_tools(registry: ToolRegistry, root: Path) -> None:
    def repo_tree(args: dict[str, Any]) -> dict[str, Any]:
        subpath = str(args.get("path") or ".")
        max_depth = clamp_int(args.get("max_depth"), default=3, minimum=1, maximum=6)
        limit = clamp_int(args.get("limit"), default=80, minimum=1, maximum=300)
        target = resolve_within_root(root, subpath)
        if not target.exists() or not target.is_dir():
            raise ToolError(f"Directory not found: {subpath}", hint="Call repo_tree with path='.' first.")

        go_out = _try_go_core(["tree", "--root", str(target), "--max-depth", str(max_depth), "--limit", str(limit)])
        if go_out is not None and isinstance(go_out.get("entries"), list):
            return {
                "root": str(target.relative_to(root)) if target != root else ".",
                "engine": "go-core",
                "count": go_out.get("count", len(go_out["entries"])),
                "truncated": bool(go_out.get("truncated", False)),
                "entries": go_out["entries"],
            }

        entries: list[str] = []
        truncated = False
        for current, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
            rel_dir = Path(current).relative_to(target)
            depth = 0 if rel_dir == Path(".") else len(rel_dir.parts)
            child_depth = depth + 1
            if child_depth > max_depth:
                dirs.clear()
                continue
            for name in dirs:
                if len(entries) >= limit:
                    truncated = True
                    break
                entry = (rel_dir / name).as_posix() + "/"
                entries.append(entry.removeprefix("./"))
            if truncated:
                break
            for name in sorted(files):
                if len(entries) >= limit:
                    truncated = True
                    break
                entry = (rel_dir / name).as_posix()
                entries.append(entry.removeprefix("./"))
            if truncated:
                break
            if child_depth >= max_depth:
                dirs.clear()

        return {
            "root": str(target.relative_to(root)) if target != root else ".",
            "engine": "python",
            "count": len(entries),
            "truncated": truncated,
            "entries": entries,
        }

    def code_search(args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query") or "").strip()
        if not query:
            raise ToolError("query is required.", hint="Provide a short keyword or symbol name.")
        subpath = str(args.get("path") or ".")
        file_glob = str(args.get("glob") or "*")
        limit = clamp_int(args.get("limit"), default=20, minimum=1, maximum=100)
        target = resolve_within_root(root, subpath)
        if not target.exists():
            raise ToolError(f"Search path not found: {subpath}", hint="Use repo_tree to inspect valid paths.")

        if file_glob == "*" and target.is_dir():
            go_out = _try_go_core(["grep", "--root", str(target), "--query", query, "--limit", str(limit)])
            if go_out is not None and isinstance(go_out.get("matches"), list):
                rel_prefix = "" if target == root else target.relative_to(root).as_posix() + "/"
                matches = [
                    {"file": f"{rel_prefix}{m['file']}", "line": m["line"], "snippet": m["snippet"]}
                    for m in go_out["matches"]
                ]
                return {
                    "query": query,
                    "engine": "go-core",
                    "count": len(matches),
                    "truncated": bool(go_out.get("truncated", False)),
                    "matches": matches,
                }

        needle = query.casefold()
        matches: list[dict[str, Any]] = []
        truncated = False
        for file_path in iter_text_files(target, file_glob, root=root):
            try:
                text = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                if needle in line.casefold():
                    matches.append({
                        "file": file_path.relative_to(root).as_posix(),
                        "line": line_no,
                        "snippet": line.strip()[:180],
                    })
                    if len(matches) >= limit:
                        truncated = True
                        break
            if truncated:
                break
        return {"query": query, "count": len(matches), "truncated": truncated, "matches": matches}

    def doc_read(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            raise ToolError("path is required.", hint="Use repo_tree or code_search to find a file path.")
        start_line = clamp_int(args.get("start_line"), default=1, minimum=1, maximum=1_000_000)
        max_lines = clamp_int(args.get("max_lines"), default=80, minimum=1, maximum=300)
        max_chars = clamp_int(args.get("max_chars"), default=4000, minimum=200, maximum=12000)

        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"File not found: {raw_path}", hint="Verify the relative path using repo_tree.")

        try:
            all_lines = target.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeError as error:
            raise ToolError(
                f"File is not UTF-8 text: {raw_path}",
                hint="doc_read supports UTF-8 text, Markdown, JSON, CSV, and source files.",
            ) from error

        total_lines = len(all_lines)
        slice_lines = all_lines[start_line - 1 : start_line - 1 + max_lines]
        rendered: list[str] = []
        used_chars = 0
        truncated = False
        last_line = start_line - 1

        for offset, content in enumerate(slice_lines):
            line_no = start_line + offset
            formatted = f"{line_no}: {content}"
            if used_chars + len(formatted) + 1 > max_chars:
                if not rendered:
                    rendered.append(formatted[:max_chars])
                    last_line = line_no
                truncated = True
                break
            rendered.append(formatted)
            used_chars += len(formatted) + 1
            last_line = line_no

        end_line = min(last_line, total_lines)
        has_more = end_line < total_lines and (rendered != [] or start_line <= total_lines)
        return {
            "path": target.relative_to(root).as_posix(),
            "start_line": start_line,
            "end_line": end_line,
            "total_lines": total_lines,
            "has_more": has_more,
            "next_start_line": end_line + 1 if has_more else None,
            "truncated": truncated,
            "content": "\n".join(rendered),
        }

    def file_outline(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            raise ToolError("path is required.", hint="Pass a relative Python, JS/TS, Go, or Markdown file path.")
        limit = clamp_int(args.get("limit"), default=60, minimum=1, maximum=200)
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"File not found: {raw_path}", hint="Use repo_tree to locate the file.")
        patterns = OUTLINE_PATTERNS.get(target.suffix.lower())
        if not patterns:
            raise ToolError(
                f"Unsupported outline extension: {target.suffix or '(none)'}",
                hint="Supported extensions: .py, .go, .js, .mjs, .ts, .tsx, .jsx, .md",
            )
        lines = target.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
        symbols: list[dict[str, Any]] = []
        for line_no, line in enumerate(lines, 1):
            for kind, regex in patterns:
                match = regex.match(line)
                if match:
                    name = match.group(2) if kind == "heading" else match.group(1)
                    symbols.append({"kind": kind, "name": name.strip(), "line": line_no})
                    break
            if len(symbols) >= limit:
                break
        return {
            "path": target.relative_to(root).as_posix(),
            "total_lines": len(lines),
            "count": len(symbols),
            "symbols": symbols,
        }

    def file_patch(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        find_text = args.get("find")
        replace_text = args.get("replace")
        dry_run = parse_bool(args.get("dry_run"), default=False)
        if not raw_path or not isinstance(find_text, str) or not find_text or not isinstance(replace_text, str):
            raise ToolError("path, non-empty find, and replace strings are required.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"File not found: {raw_path}", hint="Check the file path with repo_tree.")
        original = target.read_text(encoding="utf-8")
        occurrences = original.count(find_text)
        if occurrences == 0:
            raise ToolError("Target text not found in file.", hint="Read the exact lines with doc_read before patching.")
        if occurrences > 1:
            raise ToolError(
                f"Target text matched {occurrences} times; patch must be unambiguous.",
                hint="Include 1-2 surrounding lines in 'find' so it matches exactly once.",
            )
        updated = original.replace(find_text, replace_text, 1)
        if not dry_run:
            target.write_text(updated, encoding="utf-8")
        return {
            "path": target.relative_to(root).as_posix(),
            "dry_run": dry_run,
            "replaced": 1,
            "delta_chars": len(updated) - len(original),
        }

    def todo_scan(args: dict[str, Any]) -> dict[str, Any]:
        subpath = str(args.get("path") or ".")
        limit = clamp_int(args.get("limit"), default=30, minimum=1, maximum=100)
        target = resolve_within_root(root, subpath)
        if not target.exists():
            raise ToolError(f"Path not found: {subpath}")
        items: list[dict[str, Any]] = []
        for file_path in iter_text_files(target, root=root):
            try:
                lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for line_no, line in enumerate(lines, 1):
                match = TODO_RE.search(line)
                if match:
                    items.append({
                        "file": file_path.relative_to(root).as_posix(),
                        "line": line_no,
                        "tag": match.group(1).upper(),
                        "text": match.group(2).strip()[:160],
                    })
                    if len(items) >= limit:
                        return {"count": len(items), "truncated": True, "items": items}
        return {"count": len(items), "truncated": False, "items": items}

    registry.register(ToolSpec(
        name="repo_tree",
        description="List files and folders inside the project root (ignores .git, node_modules, __pycache__).",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative directory path (default '.')"},
                "max_depth": {"type": "integer", "description": "Folder depth limit 1-6 (default 3)"},
                "limit": {"type": "integer", "description": "Max entries to return (default 80)"},
            },
        },
        handler=repo_tree,
    ))
    registry.register(ToolSpec(
        name="code_search",
        description="Search for text or symbol names across text/code files and return file + line snippets.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Case-insensitive search text"},
                "path": {"type": "string", "description": "Relative directory or file path (default '.')"},
                "glob": {"type": "string", "description": "Filename pattern like '*.py' (default '*')"},
                "limit": {"type": "integer", "description": "Max matches to return (default 20)"},
            },
            "required": ["query"],
        },
        handler=code_search,
    ))
    registry.register(ToolSpec(
        name="doc_read",
        description="Read a UTF-8 file in bounded, line-numbered pages safe for small local model contexts.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path to read"},
                "start_line": {"type": "integer", "description": "1-based start line (default 1)"},
                "max_lines": {"type": "integer", "description": "Maximum lines to read (default 80)"},
                "max_chars": {"type": "integer", "description": "Maximum characters to return (default 4000)"},
            },
            "required": ["path"],
        },
        handler=doc_read,
    ))
    registry.register(ToolSpec(
        name="file_outline",
        description="Extract functions, classes, types, or Markdown headings with line numbers without reading the whole file.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path to a .py, .go, .js, .ts, or .md file"},
                "limit": {"type": "integer", "description": "Maximum symbols to return (default 60)"},
            },
            "required": ["path"],
        },
        handler=file_outline,
    ))
    registry.register(ToolSpec(
        name="file_patch",
        description="Safely replace an exact unique text snippet inside a workspace file (supports dry_run).",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path inside workspace root"},
                "find": {"type": "string", "description": "Exact unique text to find"},
                "replace": {"type": "string", "description": "Replacement text"},
                "dry_run": {"type": "boolean", "description": "If true, validate patch without writing"},
            },
            "required": ["path", "find", "replace"],
        },
        handler=file_patch,
    ))
    registry.register(ToolSpec(
        name="todo_scan",
        description="Scan workspace files for TODO, FIXME, HACK, BUG, and NOTE annotations with line numbers.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative path to scan (default '.')"},
                "limit": {"type": "integer", "description": "Maximum findings to return (default 30)"},
            },
        },
        handler=todo_scan,
    ))
