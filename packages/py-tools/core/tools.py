"""Assembles the default local-model-friendly ToolRegistry (40 tools) with optional profiles."""

from __future__ import annotations

import os
from pathlib import Path

from core.registry import ToolRegistry
from core.tools_dev_intel import register_dev_intel_tools
from core.tools_extra import register_extra_tools
from core.tools_git import register_git_tools
from core.tools_productivity import register_productivity_tools
from core.tools_reasoning_net import register_reasoning_and_net_tools
from core.tools_remote_llm import register_remote_llm_tools
from core.tools_web_data import CleanHTMLParser, register_web_and_data_tools
from core.tools_workspace import register_workspace_tools

# Backward-compatible alias for existing tests/imports
_CleanHTMLParser = CleanHTMLParser

TOOL_PROFILES: dict[str, set[str]] = {
    "minimal": {
        "repo_tree",
        "code_search",
        "doc_read",
        "safe_calc",
        "memory_save",
        "memory_search",
    },
    "coding": {
        "repo_tree",
        "code_search",
        "doc_read",
        "file_outline",
        "file_patch",
        "todo_scan",
        "local_docs_index",
        "symbol_refs",
        "repo_pack",
        "deps_inspect",
        "env_check",
        "git_status",
        "git_diff",
        "git_log",
        "git_blame_line",
        "text_diff",
        "log_tail",
    },
    "data": {
        "doc_read",
        "web_read",
        "web_links",
        "http_inspect",
        "json_query",
        "json_schema_infer",
        "csv_profile",
        "sqlite_query",
        "safe_calc",
        "regex_test",
        "prompt_budget",
        "hash_file",
    },
    "remote": {
        "port_check",
        "llm_health",
        "llm_models",
        "llm_running",
        "llm_unload",
        "llm_chat",
        "time_now",
        "memory_save",
        "memory_search",
        "task_board",
    },
}


def build_default_registry(
    root_dir: Path | str = ".",
    memory_db: Path | str | None = None,
    profile: str = "all",
) -> ToolRegistry:
    """Create a ToolRegistry preloaded with all 40 tools or a focused profile for smaller local models."""

    root = Path(root_dir).resolve()
    normalized = (profile or "all").strip().lower()
    if normalized != "all" and normalized not in TOOL_PROFILES:
        valid = ", ".join(["all", *sorted(TOOL_PROFILES.keys())])
        raise ValueError(f"Unknown tool profile '{profile}'. Choose one of: {valid}")

    db_path = Path(memory_db) if memory_db else Path(os.environ.get("LAT_MEMORY_DB", str(root / ".local-ai-memory.sqlite")))
    registry = ToolRegistry(root_dir=root, profile=normalized)
    register_workspace_tools(registry, root)
    register_git_tools(registry, root)
    register_web_and_data_tools(registry, root)
    register_productivity_tools(registry, root, db_path)
    register_dev_intel_tools(registry, root)
    register_reasoning_and_net_tools(registry, db_path)
    register_extra_tools(registry, root)
    register_remote_llm_tools(registry)

    if normalized != "all":
        registry.keep_only(TOOL_PROFILES[normalized])
    return registry
