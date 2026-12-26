"""Read-only Git inspection tools tailored for small local models."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from core.registry import ToolError, ToolRegistry, ToolSpec
from core.tools_workspace import clamp_int, parse_bool, resolve_within_root


def _run_git(root: Path, git_args: list[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *git_args],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except FileNotFoundError as error:
        raise ToolError("git executable is not installed.", hint="Install git to use git_* tools.") from error
    except subprocess.TimeoutExpired as error:
        raise ToolError("git command timed out.") from error
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit code {proc.returncode}"
        raise ToolError(f"git {' '.join(git_args[:2])} failed: {detail}", hint="Ensure --root points to a Git repo.")
    return proc.stdout


def register_git_tools(registry: ToolRegistry, root: Path) -> None:
    def git_status(_args: dict[str, Any]) -> dict[str, Any]:
        branch = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()
        raw = _run_git(root, ["status", "--porcelain=v1"])
        changes = []
        for line in raw.splitlines():
            if len(line) >= 4:
                changes.append({"code": line[:2].strip(), "path": line[3:]})
        return {"branch": branch, "clean": len(changes) == 0, "count": len(changes), "changes": changes[:100]}

    def git_diff(args: dict[str, Any]) -> dict[str, Any]:
        staged = parse_bool(args.get("staged"), default=False)
        stat_only = parse_bool(args.get("stat_only"), default=False)
        raw_path = str(args.get("path") or "").strip()
        max_chars = clamp_int(args.get("max_chars"), default=4000, minimum=200, maximum=12000)
        cmd = ["diff", "--stat" if stat_only else "--unified=3"]
        if staged:
            cmd.append("--cached")
        if raw_path:
            target = resolve_within_root(root, raw_path)
            cmd.extend(["--", str(target.relative_to(root))])
        out = _run_git(root, cmd)
        truncated = len(out) > max_chars
        return {
            "staged": staged,
            "path": raw_path or ".",
            "truncated": truncated,
            "total_chars": len(out),
            "diff": out[:max_chars],
        }

    def git_log(args: dict[str, Any]) -> dict[str, Any]:
        limit = clamp_int(args.get("limit"), default=10, minimum=1, maximum=50)
        raw_path = str(args.get("path") or "").strip()
        cmd = ["log", f"-n{limit}", "--pretty=format:%h|%ad|%an|%s", "--date=short"]
        if raw_path:
            target = resolve_within_root(root, raw_path)
            cmd.extend(["--", str(target.relative_to(root))])
        out = _run_git(root, cmd)
        commits = []
        for line in out.splitlines():
            parts = line.split("|", 3)
            if len(parts) == 4:
                commits.append({"hash": parts[0], "date": parts[1], "author": parts[2], "subject": parts[3]})
        return {"count": len(commits), "commits": commits}

    def git_blame_line(args: dict[str, Any]) -> dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            raise ToolError("path is required.", hint="Provide a relative tracked file path.")
        start_line = clamp_int(args.get("start_line"), default=1, minimum=1, maximum=1_000_000)
        end_line = clamp_int(args.get("end_line"), default=start_line + 15, minimum=start_line, maximum=start_line + 50)
        target = resolve_within_root(root, raw_path)
        if not target.exists() or not target.is_file():
            raise ToolError(f"File not found: {raw_path}")
        out = _run_git(root, ["blame", "-L", f"{start_line},{end_line}", "--date=short", "--", str(target.relative_to(root))])
        return {
            "path": target.relative_to(root).as_posix(),
            "start_line": start_line,
            "end_line": end_line,
            "blame": out[:4000],
        }

    registry.register(ToolSpec(
        name="git_status",
        description="Return current Git branch and short list of modified/untracked files.",
        parameters={"type": "object", "properties": {}},
        handler=git_status,
    ))
    registry.register(ToolSpec(
        name="git_diff",
        description="Inspect bounded Git diff (working tree or staged) without overflowing model context.",
        parameters={
            "type": "object",
            "properties": {
                "staged": {"type": "boolean", "description": "Inspect staged changes if true"},
                "path": {"type": "string", "description": "Optional relative file or folder path"},
                "stat_only": {"type": "boolean", "description": "Return compact diff --stat summary only"},
                "max_chars": {"type": "integer", "description": "Character cap (default 4000)"},
            },
        },
        handler=git_diff,
    ))
    registry.register(ToolSpec(
        name="git_log",
        description="List recent Git commits with short hash, date, author, and subject.",
        parameters={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Number of commits 1-50 (default 10)"},
                "path": {"type": "string", "description": "Optional relative path filter"},
            },
        },
        handler=git_log,
    ))
    registry.register(ToolSpec(
        name="git_blame_line",
        description="Show who last modified a specific line range in a tracked file.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative tracked file path"},
                "start_line": {"type": "integer", "description": "1-based start line"},
                "end_line": {"type": "integer", "description": "1-based end line (max 50 lines per call)"},
            },
            "required": ["path"],
        },
        handler=git_blame_line,
    ))
