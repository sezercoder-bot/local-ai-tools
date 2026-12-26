"""Web reading, link extraction, JSON querying, CSV profiling, and read-only SQLite tools."""

from __future__ import annotations

import contextlib
import csv
import html
import json
import math
import re
import sqlite3
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlsplit
from urllib.request import Request, urlopen

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int, resolve_within_root

USER_AGENT = "local-ai-tools/0.3 (+https://github.com/sezercoder-bot/local-ai-tools)"


class CleanHTMLParser(HTMLParser):
    """Extracts clean readable text and links from HTML while skipping noisy tags."""

    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "iframe"}
    BLOCK_TAGS = {"p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "br"}

    def __init__(self, base_url: str = "") -> None:
        super().__init__()
        self.base_url = base_url
        self._skip_depth = 0
        self._in_title = False
        self._current_href: str | None = None
        self._link_text: list[str] = []
        self.title_parts: list[str] = []
        self.chunks: list[str] = []
        self.links: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in self.SKIP_TAGS:
            self._skip_depth += 1
        elif lower == "title":
            self._in_title = True
        elif lower == "a" and self._skip_depth == 0:
            href = (dict(attrs).get("href") or "").strip()
            href_lower = href.casefold()
            if href and not href_lower.startswith(("#", "javascript:", "mailto:", "data:")):
                self._current_href = urljoin(self.base_url, href) if self.base_url else href
                self._link_text = []
        elif lower in self.BLOCK_TAGS and self._skip_depth == 0:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower == "title":
            self._in_title = False
        elif lower == "a" and self._current_href is not None:
            label = re.sub(r"\s+", " ", html.unescape("".join(self._link_text))).strip()
            self.links.append({"text": label[:120], "url": self._current_href})
            self._current_href = None
            self._link_text = []
        elif lower in self.BLOCK_TAGS and self._skip_depth == 0:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self.chunks.append(data)
            if self._current_href is not None:
                self._link_text.append(data)

    def render(self) -> tuple[str, str]:
        title = re.sub(r"\s+", " ", html.unescape("".join(self.title_parts))).strip()
        raw = html.unescape("".join(self.chunks))
        lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
        clean = "\n".join(line for line in lines if line)
        return title, clean


def _fetch_html(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ToolError(f"Invalid URL: {url}", hint="Provide a full http:// or https:// URL.")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=15) as response:
            return response.read(512_000).decode("utf-8", errors="replace")
    except (HTTPError, URLError, OSError) as error:
        raise ToolError(f"Could not fetch URL: {error}", hint="Check connectivity or try another URL.") from error


_JSON_PATH_TOKEN_RE = re.compile(r"(?:\.(?P<dotkey>[^.\[\]]+))|(?:\[(?P<idx>\d+)\])|(?P<firstkey>[^.\[\]]+)")


def _walk_json_path(data: Any, expr: str) -> Any:
    if not expr or expr == ".":
        return data
    current = data
    pos = 0
    length = len(expr)
    while pos < length:
        match = _JSON_PATH_TOKEN_RE.match(expr, pos)
        if match is None:
            raise ToolError(
                f"Invalid JSON query syntax near position {pos}: {expr!r}",
                hint="Use dot/index paths like 'app.ports[0]' or '.'.",
            )
        if match.group("firstkey") is not None and pos > 0:
            raise ToolError(
                f"Invalid JSON query syntax near position {pos}: {expr!r}",
                hint="Separate keys with '.' (for example 'items[0].name').",
            )
        pos = match.end()
        if match.group("idx") is not None:
            idx = int(match.group("idx"))
            if not isinstance(current, list) or idx >= len(current):
                raise ToolError(f"Index out of range at [{idx}]", hint="Inspect list length with a shorter query path.")
            current = current[idx]
        else:
            key = match.group("dotkey") if match.group("dotkey") is not None else match.group("firstkey")
            if not isinstance(current, dict) or key not in current:
                available = list(current.keys())[:15] if isinstance(current, dict) else []
                raise ToolError(
                    f"Key not found: {key}",
                    hint=f"Available keys: {', '.join(map(str, available))}" if available else "Check JSON structure.",
                )
            current = current[key]
    return current


def register_web_and_data_tools(registry: ToolRegistry, root: Path) -> None:
    def web_read(args: dict[str, Any]) -> dict[str, Any]:
        url = str(args.get("url") or "").strip()
        page = clamp_int(args.get("page"), default=1, minimum=1, maximum=50)
        max_chars = clamp_int(args.get("max_chars"), default=3500, minimum=500, maximum=10000)
        raw = _fetch_html(url)
        parser = CleanHTMLParser(base_url=url)
        parser.feed(raw)
        title, clean = parser.render()
        total_pages = max(1, (len(clean) + max_chars - 1) // max_chars)
        current_page = min(page, total_pages)
        start = (current_page - 1) * max_chars
        return {
            "url": url,
            "title": title,
            "page": current_page,
            "total_pages": total_pages,
            "total_chars": len(clean),
            "content": clean[start : start + max_chars],
        }

    def web_links(args: dict[str, Any]) -> dict[str, Any]:
        url = str(args.get("url") or "").strip()
        limit = clamp_int(args.get("limit"), default=30, minimum=1, maximum=100)
        raw = _fetch_html(url)
        parser = CleanHTMLParser(base_url=url)
        parser.feed(raw)
        seen: set[str] = set()
        unique: list[dict[str, str]] = []
        for link in parser.links:
            if link["url"] not in seen:
                seen.add(link["url"])
                unique.append(link)
            if len(unique) >= limit:
                break
        return {"url": url, "count": len(unique), "links": unique}

    def json_query(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        expr = str(args.get("query") or ".").strip()
        if not raw_path:
            raise ToolError("path is required.", hint="Pass a relative JSON file path.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"JSON file not found: {raw_path}")
        try:
            data = json.loads(target.read_text(encoding="utf-8-sig"))
        except ValueError as error:
            raise ToolError(f"Invalid JSON file: {error}") from error
        result = _walk_json_path(data, expr)
        serialized = json.dumps(result, ensure_ascii=False, indent=2)
        truncated = len(serialized) > 4000
        return {
            "path": target.relative_to(root).as_posix(),
            "query": expr,
            "type": type(result).__name__,
            "truncated": truncated,
            "value": serialized[:4000],
        }

    def csv_profile(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        delimiter = str(args.get("delimiter") or ",")
        if not raw_path:
            raise ToolError("path is required.", hint="Pass a relative CSV file path.")
        if len(delimiter) != 1:
            raise ToolError("delimiter must be a single character.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"CSV file not found: {raw_path}")

        with target.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=delimiter)
            columns = reader.fieldnames or []
            if not columns:
                raise ToolError("CSV file has no header row.")
            stats: dict[str, dict[str, Any]] = {
                col: {"non_empty": 0, "empty": 0, "samples": [], "nums": []}
                for col in columns
            }
            row_count = 0
            for row in reader:
                row_count += 1
                for col in columns:
                    val = (row.get(col) or "").strip()
                    col_stat = stats[col]
                    if not val:
                        col_stat["empty"] += 1
                    else:
                        col_stat["non_empty"] += 1
                        if len(col_stat["samples"]) < 3 and val not in col_stat["samples"]:
                            col_stat["samples"].append(val[:60])
                        try:
                            num = float(val)
                            if math.isfinite(num):
                                col_stat["nums"].append(num)
                        except ValueError:
                            pass

        summary = []
        for col in columns:
            s = stats[col]
            entry: dict[str, Any] = {
                "column": col,
                "non_empty": s["non_empty"],
                "empty": s["empty"],
                "samples": s["samples"],
            }
            if s["nums"] and len(s["nums"]) == s["non_empty"]:
                nums = s["nums"]
                entry["numeric"] = {
                    "min": min(nums),
                    "max": max(nums),
                    "avg": round(sum(nums) / len(nums), 4),
                }
            summary.append(entry)
        return {"path": target.relative_to(root).as_posix(), "rows": row_count, "columns": summary}

    def sqlite_query(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("db_path") or "").strip()
        sql = str(args.get("sql") or "").strip()
        limit = clamp_int(args.get("limit"), default=25, minimum=1, maximum=100)
        if not raw_path:
            raise ToolError("db_path is required.", hint="Pass a relative .sqlite or .db file path.")
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"SQLite database not found: {raw_path}")

        if not sql:
            sql = "SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY name"
        first_word = sql.lstrip().split(None, 1)[0].upper() if sql.strip() else ""
        if first_word not in {"SELECT", "PRAGMA", "EXPLAIN", "WITH"}:
            raise ToolError(
                "Only read-only SQL queries (SELECT, WITH, PRAGMA, EXPLAIN) are allowed.",
                hint="Rewrite the query as a SELECT statement.",
            )

        encoded_path = quote(target.resolve().as_posix(), safe="/:")
        uri = f"file:{encoded_path}?mode=ro"
        try:
            with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
                conn.execute("PRAGMA query_only = ON")
                cursor = conn.execute(sql)
                cols = [desc[0] for desc in (cursor.description or [])]
                fetched = cursor.fetchmany(limit + 1)
        except sqlite3.Error as error:
            raise ToolError(f"SQLite query error: {error}", hint="Call sqlite_query with empty sql to list tables.") from error

        truncated = len(fetched) > limit
        rows = fetched[:limit]

        def _json_safe(val: Any) -> Any:
            if isinstance(val, (bytes, bytearray, memoryview)):
                raw = bytes(val)
                return f"<blob {len(raw)} bytes: {raw[:16].hex()}>"
            return val

        return {
            "db_path": target.relative_to(root).as_posix(),
            "columns": cols,
            "row_count": len(rows),
            "truncated": truncated,
            "rows": [{col: _json_safe(val) for col, val in zip(cols, row)} for row in rows],
        }

    registry.register(ToolSpec(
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
    ))
    registry.register(ToolSpec(
        name="web_links",
        description="Extract unique hyperlinks and anchor labels from an HTTP(S) web page.",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Full http:// or https:// URL"},
                "limit": {"type": "integer", "description": "Maximum links to return (default 30)"},
            },
            "required": ["url"],
        },
        handler=web_links,
    ))
    registry.register(ToolSpec(
        name="json_query",
        description="Query a local JSON file using dot/index paths (e.g. 'mcpServers.local-ai-tools.args[0]').",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative JSON file path"},
                "query": {"type": "string", "description": "Dot/index path expression (default '.')"},
            },
            "required": ["path"],
        },
        handler=json_query,
    ))
    registry.register(ToolSpec(
        name="csv_profile",
        description="Profile a local CSV file: row count, column completeness, sample values, and numeric min/max/avg.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative CSV file path"},
                "delimiter": {"type": "string", "description": "Single-char delimiter (default ',')"},
            },
            "required": ["path"],
        },
        handler=csv_profile,
    ))
    registry.register(ToolSpec(
        name="sqlite_query",
        description="Run read-only SQL (SELECT/PRAGMA) on a local SQLite database, or leave sql empty to list tables.",
        parameters={
            "type": "object",
            "properties": {
                "db_path": {"type": "string", "description": "Relative path to .sqlite or .db file"},
                "sql": {"type": "string", "description": "Read-only SQL query (empty lists tables)"},
                "limit": {"type": "integer", "description": "Max rows to return (default 25)"},
            },
            "required": ["db_path"],
        },
        handler=sqlite_query,
    ))
