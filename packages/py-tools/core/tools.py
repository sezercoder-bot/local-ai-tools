"""Assembles the full default local-model-friendly ToolRegistry (21 tools)."""

from __future__ import annotations

import os
from pathlib import Path

from core.registry import ToolRegistry
from core.tools_git import register_git_tools
from core.tools_productivity import register_productivity_tools
from core.tools_web_data import CleanHTMLParser, register_web_and_data_tools
from core.tools_workspace import register_workspace_tools

# Backward-compatible alias for existing tests/imports
_CleanHTMLParser = CleanHTMLParser


def build_default_registry(root_dir: Path | str = ".", memory_db: Path | str | None = None) -> ToolRegistry:
    """Create a ToolRegistry preloaded with all 21 local-model-friendly tools."""

    root = Path(root_dir).resolve()
    db_path = Path(memory_db) if memory_db else Path(os.environ.get("LAT_MEMORY_DB", str(root / ".local-ai-memory.sqlite")))
    registry = ToolRegistry()
    register_workspace_tools(registry, root)
    register_git_tools(registry, root)
    register_web_and_data_tools(registry, root)
    register_productivity_tools(registry, root, db_path)
    return registry
