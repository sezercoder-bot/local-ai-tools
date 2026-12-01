"""Unit tests for py-tools core registry, local-friendly tools, and MCP stdio handler."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PY_TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(PY_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(PY_TOOLS_DIR))

from core.tools import _CleanHTMLParser, build_default_registry
from mcp_server import handle_rpc_message


def test_registry_exports_both_mcp_and_openai_schemas(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    mcp_tools = registry.list_mcp_tools()
    openai_tools = registry.list_openai_tools()
    assert len(mcp_tools) == len(openai_tools) == 6
    assert {t["name"] for t in mcp_tools} == {
        "repo_tree",
        "code_search",
        "doc_read",
        "web_read",
        "memory_save",
        "memory_search",
    }
    assert all(t["type"] == "function" and "parameters" in t["function"] for t in openai_tools)


def test_repo_tree_code_search_and_doc_read(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("line1\nlocal model target\nline3\n", encoding="utf-8")

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    tree = registry.call("repo_tree", {"max_depth": 2})
    assert tree["ok"] is True
    assert "notes.md" in tree["entries"]
    assert not any(".git" in entry for entry in tree["entries"])

    hits = registry.call("code_search", {"query": "TARGET"})
    assert hits["ok"] is True
    assert hits["count"] == 1
    assert hits["matches"][0]["file"] == "notes.md"
    assert hits["matches"][0]["line"] == 2

    page = registry.call("doc_read", {"path": "notes.md", "start_line": 1, "max_lines": 2})
    assert page["ok"] is True
    assert page["has_more"] is True
    assert page["next_start_line"] == 3
    assert "2: local model target" in page["content"]


def test_doc_read_blocks_root_escape(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    result = registry.call("doc_read", {"path": "../etc/passwd"})
    assert result["ok"] is False
    assert "hint" in result


def test_memory_save_and_search(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    saved = registry.call("memory_save", {"key": "ollama-tip", "content": "Use qwen2.5-coder:7b", "tags": "local,model"})
    assert saved["ok"] is True

    found = registry.call("memory_search", {"query": "qwen"})
    assert found["ok"] is True
    assert found["count"] == 1
    assert found["items"][0]["key"] == "ollama-tip"


def test_clean_html_parser_strips_noise() -> None:
    parser = _CleanHTMLParser()
    parser.feed("<html><head><title>Doc</title><style>a{}</style></head><body><script>x=1</script><p>Hello</p></body></html>")
    title, text = parser.render()
    assert title == "Doc"
    assert text == "Hello"


def test_mcp_rpc_lifecycle(tmp_path: Path) -> None:
    (tmp_path / "hello.txt").write_text("hi local ai\n", encoding="utf-8")
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    init = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, registry)
    assert init is not None and init["result"]["serverInfo"]["name"] == "local-ai-tools"

    listed = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, registry)
    assert listed is not None and len(listed["result"]["tools"]) == 6

    called = handle_rpc_message(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "doc_read", "arguments": {"path": "hello.txt"}}},
        registry,
    )
    assert called is not None and called["result"]["isError"] is False
    payload = json.loads(called["result"]["content"][0]["text"])
    assert payload["ok"] is True
    assert "hi local ai" in payload["content"]
