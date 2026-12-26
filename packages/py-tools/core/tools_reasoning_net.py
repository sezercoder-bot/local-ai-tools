"""Reasoning scratchpad (Sequential Thinking), regex tester, HTTP inspector, and time tools."""

from __future__ import annotations

import contextlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int, parse_bool


def _init_thoughts_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS thoughts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session TEXT NOT NULL,
            step_number INTEGER NOT NULL,
            thought TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def register_reasoning_and_net_tools(registry: ToolRegistry, db_path: Path) -> None:
    def think_step(args: dict[str, Any]) -> dict[str, Any]:
        action = str(args.get("action") or "add").strip().lower()
        session = str(args.get("session") or "default").strip() or "default"
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with contextlib.closing(_init_thoughts_db(db_path)) as conn:
            if action == "add":
                thought = str(args.get("thought") or "").strip()
                if not thought:
                    raise ToolError("thought is required for action='add'.")
                next_step = (
                    conn.execute("SELECT COALESCE(MAX(step_number), 0) + 1 FROM thoughts WHERE session = ?", (session,))
                    .fetchone()[0]
                )
                conn.execute(
                    "INSERT INTO thoughts (session, step_number, thought, created_at) VALUES (?, ?, ?, ?)",
                    (session, next_step, thought[:1200], now),
                )
                conn.commit()
                return {"session": session, "step_number": next_step, "saved": True}
            if action == "list":
                rows = conn.execute(
                    "SELECT step_number, thought, created_at FROM thoughts WHERE session = ? ORDER BY step_number ASC LIMIT 30",
                    (session,),
                ).fetchall()
                return {
                    "session": session,
                    "count": len(rows),
                    "steps": [{"step": r[0], "thought": r[1], "created_at": r[2]} for r in rows],
                }
            if action == "clear":
                cur = conn.execute("DELETE FROM thoughts WHERE session = ?", (session,))
                conn.commit()
                return {"session": session, "cleared": cur.rowcount}
        raise ToolError(f"Unsupported action: {action}", hint="Use one of: add, list, clear.")

    def regex_test(args: dict[str, Any]) -> dict[str, Any]:
        pattern = args.get("pattern")
        text = args.get("text")
        ignore_case = parse_bool(args.get("ignore_case"), default=False)
        limit = clamp_int(args.get("limit"), default=25, minimum=1, maximum=100)
        if not isinstance(pattern, str) or not pattern or not isinstance(text, str):
            raise ToolError("Both non-empty pattern and text strings are required.")
        flags = re.MULTILINE | (re.IGNORECASE if ignore_case else 0)
        try:
            compiled = re.compile(pattern, flags)
        except re.error as error:
            raise ToolError(f"Invalid regular expression: {error}", hint="Escape special characters or simplify groups.") from error

        matches = []
        for match in compiled.finditer(text):
            matches.append({
                "match": match.group(0),
                "start": match.start(),
                "end": match.end(),
                "groups": list(match.groups()),
            })
            if len(matches) >= limit:
                break
        return {"pattern": pattern, "count": len(matches), "matches": matches}

    def http_inspect(args: dict[str, Any]) -> dict[str, Any]:
        url = str(args.get("url") or "").strip()
        method = str(args.get("method") or "GET").strip().upper()
        if method not in {"GET", "HEAD"}:
            raise ToolError("Only read-only GET and HEAD methods are allowed.")
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ToolError(f"Invalid URL: {url}", hint="Pass a full http:// or https:// URL.")

        req = Request(url, method=method, headers={"User-Agent": "local-ai-tools/0.3"})
        started = perf_counter()
        try:
            with urlopen(req, timeout=10) as resp:
                elapsed_ms = round((perf_counter() - started) * 1000, 1)
                headers = {k: v for k, v in list(resp.headers.items())[:20]}
                preview = resp.read(1500).decode("utf-8", errors="replace") if method == "GET" else ""
                return {
                    "url": url,
                    "method": method,
                    "status": resp.status,
                    "elapsed_ms": elapsed_ms,
                    "content_type": resp.headers.get("Content-Type", ""),
                    "headers": headers,
                    "body_preview": preview,
                }
        except HTTPError as error:
            elapsed_ms = round((perf_counter() - started) * 1000, 1)
            return {
                "url": url,
                "method": method,
                "status": error.code,
                "elapsed_ms": elapsed_ms,
                "error": error.reason,
            }
        except (URLError, OSError) as error:
            raise ToolError(f"HTTP request failed: {error}") from error

    def time_now(args: dict[str, Any]) -> dict[str, Any]:
        offset_hours = args.get("utc_offset_hours", 0)
        try:
            offset = float(offset_hours)
        except (TypeError, ValueError) as error:
            raise ToolError("utc_offset_hours must be a number like 0, 3, or -5.") from error
        if not (-14 <= offset <= 14):
            raise ToolError("utc_offset_hours must be between -14 and 14.")
        tz = timezone(timedelta(hours=offset))
        now = datetime.now(tz)
        return {
            "iso": now.isoformat(timespec="seconds"),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "weekday": now.strftime("%A"),
            "utc_offset_hours": offset,
            "unix": int(now.timestamp()),
        }

    registry.register(ToolSpec(
        name="think_step",
        description="Sequential Thinking MCP alternative: store, review, or clear step-by-step reasoning notes.",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "One of: add, list, clear (default 'add')"},
                "session": {"type": "string", "description": "Reasoning session name (default 'default')"},
                "thought": {"type": "string", "description": "Reasoning step text (required for add)"},
            },
        },
        handler=think_step,
    ))
    registry.register(ToolSpec(
        name="regex_test",
        description="Regex101 alternative: test a regular expression against sample text and inspect matches/groups.",
        parameters={
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression pattern"},
                "text": {"type": "string", "description": "Sample text to test against"},
                "ignore_case": {"type": "boolean", "description": "Case-insensitive matching"},
                "limit": {"type": "integer", "description": "Max matches (default 25)"},
            },
            "required": ["pattern", "text"],
        },
        handler=regex_test,
    ))
    registry.register(ToolSpec(
        name="http_inspect",
        description="Read-only API inspector (GET/HEAD): check status code, latency, headers, and body preview.",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Full http:// or https:// endpoint"},
                "method": {"type": "string", "description": "GET or HEAD (default GET)"},
            },
            "required": ["url"],
        },
        handler=http_inspect,
    ))
    registry.register(ToolSpec(
        name="time_now",
        description="MCP Time server alternative: return current date, time, weekday, ISO-8601, and Unix timestamp.",
        parameters={
            "type": "object",
            "properties": {
                "utc_offset_hours": {"type": "number", "description": "Timezone offset from UTC, e.g. 3 for Istanbul (default 0)"},
            },
        },
        handler=time_now,
    ))
