"""Local memory, task board, safe AST calculator, text diff, and token budget estimator."""

from __future__ import annotations

import ast
import contextlib
import difflib
import math
import operator
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int, resolve_within_root

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "floor": math.floor,
    "ceil": math.ceil,
}
_SAFE_CONSTS = {"pi": math.pi, "e": math.e}


def _safe_eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return _SAFE_CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_safe_eval_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _safe_eval_node(node.left)
        right = _safe_eval_node(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > 1000 or abs(left) > 1_000_000:
                raise ToolError("Power operands too large (max base 1e6, max abs exponent 1000).")
        try:
            result = _BIN_OPS[type(node.op)](left, right)
        except ZeroDivisionError as error:
            raise ToolError("Division by zero in safe_calc.") from error
        except OverflowError as error:
            raise ToolError("Arithmetic overflow in safe_calc.") from error
        if isinstance(result, float) and not math.isfinite(result):
            raise ToolError("Calculation produced a non-finite result.")
        return result
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        fn = _SAFE_FUNCS[node.func.id]
        try:
            if node.func.id == "sum":
                if len(node.args) != 1 or not isinstance(node.args[0], (ast.List, ast.Tuple)):
                    raise ToolError("sum() expects a list like sum([1, 2, 3]).")
                result = fn([_safe_eval_node(el) for el in node.args[0].elts])
            else:
                evaluated = [_safe_eval_node(arg) for arg in node.args]
                result = fn(*evaluated)
        except (ValueError, TypeError, OverflowError) as error:
            raise ToolError(f"Math error in {node.func.id}(): {error}") from error
        if isinstance(result, float) and not math.isfinite(result):
            raise ToolError("Calculation produced a non-finite result.")
        return result
    raise ToolError(
        "Unsupported expression in safe_calc.",
        hint="Use arithmetic (+, -, *, /, **, %), constants (pi, e), and functions (sqrt, log, round, min, max, sum).",
    )


def _init_db(db_path: Path) -> sqlite3.Connection:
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
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'todo',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def register_productivity_tools(registry: ToolRegistry, root: Path, db_path: Path) -> None:
    def memory_save(args: dict[str, Any]) -> dict[str, Any]:
        key = str(args.get("key") or "").strip()
        content = str(args.get("content") or "").strip()
        tags = str(args.get("tags") or "").strip()
        if not key or not content:
            raise ToolError("Both key and content are required.", hint="Provide a short unique key and note text.")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with contextlib.closing(_init_db(db_path)) as conn:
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
        limit = clamp_int(args.get("limit"), default=5, minimum=1, maximum=30)
        with contextlib.closing(_init_db(db_path)) as conn:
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
                    "SELECT key, content, tags, updated_at FROM memories ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        items = [{"key": r[0], "content": r[1][:600], "tags": r[2], "updated_at": r[3]} for r in rows]
        return {"query": query, "count": len(items), "items": items}

    def task_board(args: dict[str, Any]) -> dict[str, Any]:
        action = str(args.get("action") or "list").strip().lower()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with contextlib.closing(_init_db(db_path)) as conn:
            if action == "add":
                title = str(args.get("title") or "").strip()
                if not title:
                    raise ToolError("title is required for action='add'.")
                cur = conn.execute("INSERT INTO tasks (title, status, created_at) VALUES (?, 'todo', ?)", (title, now))
                conn.commit()
                return {"action": "add", "id": cur.lastrowid, "title": title, "status": "todo"}
            if action == "done":
                task_id = clamp_int(args.get("id"), default=0, minimum=1, maximum=1_000_000)
                cur = conn.execute("UPDATE tasks SET status = 'done' WHERE id = ?", (task_id,))
                conn.commit()
                if cur.rowcount == 0:
                    raise ToolError(f"Task id {task_id} not found.", hint="Call task_board with action='list' first.")
                return {"action": "done", "id": task_id, "status": "done"}
            if action == "clear_done":
                cur = conn.execute("DELETE FROM tasks WHERE status = 'done'")
                conn.commit()
                return {"action": "clear_done", "removed": cur.rowcount}
            if action == "list":
                rows = conn.execute("SELECT id, title, status, created_at FROM tasks ORDER BY id ASC LIMIT 50").fetchall()
                return {
                    "action": "list",
                    "count": len(rows),
                    "tasks": [{"id": r[0], "title": r[1], "status": r[2], "created_at": r[3]} for r in rows],
                }
        raise ToolError(f"Unsupported action: {action}", hint="Use one of: list, add, done, clear_done.")

    def safe_calc(args: dict[str, Any]) -> dict[str, Any]:
        expression = str(args.get("expression") or "").strip()
        if not expression:
            raise ToolError("expression is required.", hint="Example: '(1250 * 0.18) + sqrt(144)'")
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError as error:
            raise ToolError(f"Invalid math syntax: {error.msg}") from error
        result = _safe_eval_node(tree.body)
        return {"expression": expression, "result": result}

    def text_diff(args: dict[str, Any]) -> dict[str, Any]:
        left = args.get("left")
        right = args.get("right")
        if not isinstance(left, str) or not isinstance(right, str):
            raise ToolError("Both left and right strings are required.")
        diff_lines = list(difflib.unified_diff(
            left.splitlines(),
            right.splitlines(),
            fromfile=str(args.get("left_label") or "left"),
            tofile=str(args.get("right_label") or "right"),
            lineterm="",
        ))
        rendered = "\n".join(diff_lines)
        return {
            "identical": len(diff_lines) == 0,
            "truncated": len(rendered) > 4000,
            "diff": rendered[:4000],
        }

    def prompt_budget(args: dict[str, Any]) -> dict[str, Any]:
        text = args.get("text")
        raw_path = str(args.get("path") or "").strip()
        context_window = clamp_int(args.get("context_window"), default=8192, minimum=512, maximum=1_000_000)
        if raw_path:
            target = resolve_within_root(root, raw_path)
            if not target.exists() or not target.is_file():
                raise ToolError(f"File not found: {raw_path}")
            content = target.read_text(encoding="utf-8-sig", errors="ignore")
        elif isinstance(text, str):
            content = text
        else:
            raise ToolError("Provide either 'text' or 'path'.")
        chars = len(content)
        words = len(content.split())
        # Practical local-LLM heuristic (~4 chars/token for English/code, ~3.5 for agglutinative languages)
        est_tokens = max(1, round(chars / 3.8)) if chars else 0
        utilization_pct = round((est_tokens / context_window) * 100, 2)
        return {
            "chars": chars,
            "words": words,
            "estimated_tokens": est_tokens,
            "context_window": context_window,
            "utilization_pct": utilization_pct,
            "fits_comfortably": utilization_pct <= 75.0,
        }

    registry.register(ToolSpec(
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
    ))
    registry.register(ToolSpec(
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
    ))
    registry.register(ToolSpec(
        name="task_board",
        description="Manage a persistent local SQLite task list (list, add, done, clear_done) so small models stay on track.",
        parameters={
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "One of: list, add, done, clear_done"},
                "title": {"type": "string", "description": "Task title (required for add)"},
                "id": {"type": "integer", "description": "Task ID (required for done)"},
            },
        },
        handler=task_board,
    ))
    registry.register(ToolSpec(
        name="safe_calc",
        description="Evaluate math expressions accurately via a safe AST evaluator (no eval/exec).",
        parameters={
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Math expression like '(120 * 1.2) + sqrt(81)'"},
            },
            "required": ["expression"],
        },
        handler=safe_calc,
    ))
    registry.register(ToolSpec(
        name="text_diff",
        description="Compute a compact unified diff between two text snippets.",
        parameters={
            "type": "object",
            "properties": {
                "left": {"type": "string", "description": "Original text"},
                "right": {"type": "string", "description": "Modified text"},
                "left_label": {"type": "string", "description": "Optional label for left"},
                "right_label": {"type": "string", "description": "Optional label for right"},
            },
            "required": ["left", "right"],
        },
        handler=text_diff,
    ))
    registry.register(ToolSpec(
        name="prompt_budget",
        description="Estimate token usage for a text or file against a local model's context window (e.g. 4096, 8192, 32768).",
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Raw text to measure"},
                "path": {"type": "string", "description": "Or relative file path to measure"},
                "context_window": {"type": "integer", "description": "Target model context size in tokens (default 8192)"},
            },
        },
        handler=prompt_budget,
    ))
