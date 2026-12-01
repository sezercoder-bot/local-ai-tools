"""Local-model adapted alternatives to popular AI tools (zero external dependencies)."""

from __future__ import annotations

import fnmatch
import html
import os
import re
import sqlite3
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from core.registry import ToolError, ToolRegistry, ToolSpec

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


class _CleanHTMLParser(HTMLParser):
    """Extracts clean readable text from HTML while skipping noisy tags."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "iframe"}
    BLOCK_TAGS = {"p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in self.SKIP_TAGS:
            self._skip_depth += 1
        elif lower == "title":
            self._in_title = True
        elif lower in self.BLOCK_TAGS and self._skip_depth == 0:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower == "title":
            self._in_title = False
        elif lower in self.BLOCK_TAGS and self._skip_depth == 0:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.chunks.append(data)

    def render(self) -> tuple[str, str]:
        title = re.sub(r"\s+", " ", html.unescape("".join(self.title_parts))).strip()
        raw = html.unescape("".join(self.chunks))
        lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
        clean = "\n".join(line for line in lines if line)
        return title, clean


def _resolve_within_root(root_dir: Path, raw_path: str) -> Path:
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


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if value is None:
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise ToolError(f"Expected an integer, got: {value!r}") from error
    return max(minimum, min(maximum, parsed))


def _init_memory_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE NOT NULL,
            content TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def build_default_registry(root_dir: Path | str = ".", memory_db: Path | str | None = None) -> ToolRegistry:
    """Create a ToolRegistry preloaded with local-model-friendly tools."""

    root = Path(root_dir).resolve()
    db_path = Path(memory_db) if memory_db else Path(os.environ.get("LAT_MEMORY_DB", str(root / ".local-ai-memory.sqlite")))
    registry = ToolRegistry()

    def repo_tree(args: dict[str, Any]) -> dict[str, Any]:
        subpath = str(args.get("path") or ".")
        max_depth = _clamp_int(args.get("max_depth"), default=3, minimum=1, maximum=6)
        limit = _clamp_int(args.get("limit"), default=80, minimum=1, maximum=300)
        target = _resolve_within_root(root, subpath)
        if not target.exists() or not target.is_dir():
            raise ToolError(f"Directory not found: {subpath}", hint="Call repo_tree with path='.' first.")

        entries: list[str] = []
        truncated = False
        for current, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
            rel_dir = Path(current).relative_to(target)
            depth = 0 if rel_dir == Path(".") else len(rel_dir.parts)
            if depth >= max_depth:
                dirs.clear()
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

        return {
            "root": str(target.relative_to(root)) if target != root else ".",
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
        limit = _clamp_int(args.get("limit"), default=20, minimum=1, maximum=100)
        target = _resolve_within_root(root, subpath)
        if not target.exists():
            raise ToolError(f"Search path not found: {subpath}", hint="Use repo_tree to inspect valid paths.")

        needle = query.casefold()
        matches: list[dict[str, Any]] = []
        truncated = False

        files = [target] if target.is_file() else []
        if target.is_dir():
            for current, dirs, names in os.walk(target):
                dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS)
                for name in sorted(names):
                    if fnmatch.fnmatch(name, file_glob):
                        candidate = Path(current) / name
                        if candidate.suffix.lower() in TEXT_EXTENSIONS or candidate.name in {"Makefile", "Dockerfile"}:
                            files.append(candidate)

        for file_path in files:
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
        start_line = _clamp_int(args.get("start_line"), default=1, minimum=1, maximum=1_000_000)
        max_lines = _clamp_int(args.get("max_lines"), default=80, minimum=1, maximum=300)
        max_chars = _clamp_int(args.get("max_chars"), default=4000, minimum=200, maximum=12000)

        target = _resolve_within_root(root, raw_path)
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
            if used_chars + len(formatted) + 1 > max_chars and rendered:
                truncated = True
                break
            rendered.append(formatted)
            used_chars += len(formatted) + 1
            last_line = line_no

        has_more = last_line < total_lines
        return {
            "path": target.relative_to(root).as_posix(),
            "start_line": start_line,
            "end_line": last_line,
            "total_lines": total_lines,
            "has_more": has_more,
            "next_start_line": last_line + 1 if has_more else None,
            "truncated": truncated,
            "content": "\n".join(rendered),
        }

    def web_read(args: dict[str, Any]) -> dict[str, Any]:
        url = str(args.get("url") or "").strip()
        page = _clamp_int(args.get("page"), default=1, minimum=1, maximum=50)
        max_chars = _clamp_int(args.get("max_chars"), default=3500, minimum=500, maximum=10000)
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ToolError(f"Invalid URL: {url}", hint="Provide a full http:// or https:// URL.")

        request = Request(url, headers={"User-Agent": "local-ai-tools/0.2 (+https://github.com/sezercoder-bot/local-ai-tools)"})
        try:
            with urlopen(request, timeout=15) as response:
                raw = response.read(512_000).decode("utf-8", errors="replace")
        except (HTTPError, URLError, OSError) as error:
            raise ToolError(f"Could not fetch URL: {error}", hint="Check connectivity or try another URL.") from error

        parser = _CleanHTMLParser()
        parser.feed(raw)
        title, clean = parser.render()
        total_pages = max(1, (len(clean) + max_chars - 1) // max_chars)
        current_page = min(page, total_pages)
        start = (current_page - 1) * max_chars
        chunk = clean[start : start + max_chars]
        return {
            "url": url,
            "title": title,
            "page": current_page,
            "total_pages": total_pages,
            "total_chars": len(clean),
            "content": chunk,
        }

    def memory_save(args: dict[str, Any]) -> dict[str, Any]:
        key = str(args.get("key") or "").strip()
        content = str(args.get("content") or "").strip()
        tags = str(args.get("tags") or "").strip()
        if not key or not content:
            raise ToolError("Both key and content are required.", hint="Provide a short unique key and the note text.")

        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with _init_memory_db(db_path) as conn:
            conn.execute(
                """
                INSERT INTO memories (key, content, tags, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    content = excluded.content,
                    tags = excluded.tags,
                    updated_at = excluded.updated_at
                """,
                (key, content, tags, now),
            )
            conn.commit()
        return {"key": key, "tags": tags, "updated_at": now}

    def memory_search(args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query") or "").strip()
        limit = _clamp_int(args.get("limit"), default=5, minimum=1, maximum=30)
        with _init_memory_db(db_path) as conn:
            if query:
                pattern = f"%{query}%"
                rows = conn.execute(
                    """
                    SELECT key, content, tags, updated_at
                    FROM memories
                    WHERE key LIKE ? OR content LIKE ? OR tags LIKE ?
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (pattern, pattern, pattern, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT key, content, tags, updated_at
                    FROM memories
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

        items = [
            {"key": row[0], "content": row[1][:600], "tags": row[2], "updated_at": row[3]}
            for row in rows
        ]
        return {"query": query, "count": len(items), "items": items}

    registry.register(
        ToolSpec(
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
        )
    )
    registry.register(
        ToolSpec(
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
        )
    )
    registry.register(
        ToolSpec(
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
        )
    )
    registry.register(
        ToolSpec(
            name="web_read",
            description="Fetch a web page and return clean, paginated plain text (scripts/styles/nav removed).",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full http:// or https:// URL"},
                    "page": {"type": "integer", "description": "1-based page number (default 1)"},
                    "max_chars": {"type": "integer", "description": "Characters per page (default 3500)"},
                },
                "required": ["url"],
            },
            handler=web_read,
        )
    )
    registry.register(
        ToolSpec(
            name="memory_save",
            description="Save or update a note in the local SQLite memory store for later recall.",
            parameters={
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Short unique identifier for the memory"},
                    "content": {"type": "string", "description": "Text content to remember"},
                    "tags": {"type": "string", "description": "Optional comma-separated tags"},
                },
                "required": ["key", "content"],
            },
            handler=memory_save,
        )
    )
    registry.register(
        ToolSpec(
            name="memory_search",
            description="Search saved local notes by keyword, or pass empty query to list recent memories.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search keyword (empty returns latest notes)"},
                    "limit": {"type": "integer", "description": "Maximum items to return (default 5)"},
                },
            },
            handler=memory_search,
        )
    )
    return registry
