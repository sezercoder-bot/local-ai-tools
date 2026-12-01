"""Comprehensive unit tests for all 21 py-tools and MCP stdio handler."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

PY_TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(PY_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(PY_TOOLS_DIR))

from core.tools import _CleanHTMLParser, build_default_registry
from mcp_server import handle_rpc_message


def test_registry_exports_all_40_tools_in_mcp_and_openai_formats(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    mcp_tools = registry.list_mcp_tools()
    openai_tools = registry.list_openai_tools()
    assert len(mcp_tools) == len(openai_tools) == 40
    assert all(t["type"] == "function" and "parameters" in t["function"] for t in openai_tools)


def test_workspace_tools_tree_search_read_outline_patch_todo(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (tmp_path / "sample.py").write_text(
        "class Worker:\n    # TODO: add retries\n    def run(self):\n        return 1\n",
        encoding="utf-8",
    )

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    tree = registry.call("repo_tree", {"max_depth": 2})
    assert tree["ok"] is True and "sample.py" in tree["entries"]

    hits = registry.call("code_search", {"query": "worker"})
    assert hits["ok"] is True and hits["count"] == 1

    outline = registry.call("file_outline", {"path": "sample.py"})
    assert outline["ok"] is True
    assert [(s["kind"], s["name"]) for s in outline["symbols"]] == [("class", "Worker"), ("def", "run")]

    todos = registry.call("todo_scan", {})
    assert todos["ok"] is True and todos["count"] == 1 and todos["items"][0]["tag"] == "TODO"

    dry = registry.call("file_patch", {"path": "sample.py", "find": "return 1", "replace": "return 2", "dry_run": True})
    assert dry["ok"] is True and dry["dry_run"] is True
    assert "return 1" in (tmp_path / "sample.py").read_text(encoding="utf-8")

    patched = registry.call("file_patch", {"path": "sample.py", "find": "return 1", "replace": "return 2"})
    assert patched["ok"] is True
    assert "return 2" in (tmp_path / "sample.py").read_text(encoding="utf-8")

    escape = registry.call("doc_read", {"path": "../etc/passwd"})
    assert escape["ok"] is False and "hint" in escape


def test_data_tools_json_csv_and_readonly_sqlite(tmp_path: Path) -> None:
    (tmp_path / "cfg.json").write_text(json.dumps({"app": {"ports": [8080, 11434]}}), encoding="utf-8")
    (tmp_path / "data.csv").write_text("id,score,note\n1,10,ok\n2,20,\n", encoding="utf-8")
    db_file = tmp_path / "demo.sqlite"
    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE items (id INTEGER, name TEXT)")
        conn.execute("INSERT INTO items VALUES (1, 'alpha')")
        conn.commit()

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    jq = registry.call("json_query", {"path": "cfg.json", "query": "app.ports[1]"})
    assert jq["ok"] is True and jq["value"] == "11434"

    prof = registry.call("csv_profile", {"path": "data.csv"})
    assert prof["ok"] is True and prof["rows"] == 2
    score_col = next(c for c in prof["columns"] if c["column"] == "score")
    assert score_col["numeric"]["avg"] == 15.0

    tables = registry.call("sqlite_query", {"db_path": "demo.sqlite"})
    assert tables["ok"] is True and tables["rows"][0]["name"] == "items"

    blocked = registry.call("sqlite_query", {"db_path": "demo.sqlite", "sql": "DROP TABLE items"})
    assert blocked["ok"] is False


def test_productivity_tools_memory_tasks_calc_diff_budget(tmp_path: Path) -> None:
    (tmp_path / "doc.txt").write_text("hello local world " * 50, encoding="utf-8")
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    assert registry.call("memory_save", {"key": "k1", "content": "Qwen 7B works well", "tags": "llm"})["ok"] is True
    assert registry.call("memory_search", {"query": "Qwen"})["count"] == 1

    added = registry.call("task_board", {"action": "add", "title": "Test MCP"})
    assert added["ok"] is True and added["id"] == 1
    assert registry.call("task_board", {"action": "done", "id": 1})["ok"] is True
    assert registry.call("task_board", {"action": "clear_done"})["removed"] == 1

    calc = registry.call("safe_calc", {"expression": "(10 + 5) * 2 + sqrt(16)"})
    assert calc["ok"] is True and calc["result"] == 34.0
    assert registry.call("safe_calc", {"expression": "__import__('os').system('echo x')"})["ok"] is False

    diff = registry.call("text_diff", {"left": "a\nb\n", "right": "a\nc\n"})
    assert diff["ok"] is True and diff["identical"] is False and "+c" in diff["diff"]

    budget = registry.call("prompt_budget", {"path": "doc.txt", "context_window": 4096})
    assert budget["ok"] is True and budget["fits_comfortably"] is True


def test_git_tools_on_temp_repo(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "add", "a.txt"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    status = registry.call("git_status", {})
    assert status["ok"] is True and status["clean"] is True
    log = registry.call("git_log", {"limit": 5})
    assert log["ok"] is True and log["commits"][0]["subject"] == "init"
    blame = registry.call("git_blame_line", {"path": "a.txt", "start_line": 1, "end_line": 1})
    assert blame["ok"] is True and "Tester" in blame["blame"]


def test_clean_html_parser_and_mcp_rpc_lifecycle(tmp_path: Path) -> None:
    parser = _CleanHTMLParser(base_url="https://example.com")
    parser.feed("<html><head><title>Doc</title></head><body><script>x=1</script><a href='/x'>Go</a></body></html>")
    title, text = parser.render()
    assert title == "Doc" and text == "Go"
    assert parser.links[0]["url"] == "https://example.com/x"

    (tmp_path / "hello.txt").write_text("hi local ai\n", encoding="utf-8")
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    init = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, registry)
    assert init is not None and init["result"]["serverInfo"]["name"] == "local-ai-tools"
    listed = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, registry)
    assert listed is not None and len(listed["result"]["tools"]) == 40
    called = handle_rpc_message(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "doc_read", "arguments": {"path": "hello.txt"}}},
        registry,
    )
    assert called is not None and called["result"]["isError"] is False


def test_dev_intel_and_reasoning_tools(tmp_path: Path) -> None:
    (tmp_path / "guide.md").write_text("# Setup\nRun Ollama locally.\n## MCP\nConnect stdio.\n", encoding="utf-8")
    (tmp_path / "mod.py").write_text("def greet():\n    return 'hi'\n\nmsg = greet()\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("pytest>=8.0\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("API_KEY=\nPORT=8080\n", encoding="utf-8")
    (tmp_path / ".env").write_text("PORT=9000\nSECRET_VALUE=should_never_leak\n", encoding="utf-8")

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    docs = registry.call("local_docs_index", {"query": "Ollama stdio"})
    assert docs["ok"] is True and docs["count"] >= 1

    refs = registry.call("symbol_refs", {"symbol": "greet"})
    assert refs["ok"] is True and refs["definition_count"] == 1 and refs["reference_count"] == 1

    packed = registry.call("repo_pack", {"glob": "*.py"})
    assert packed["ok"] is True and packed["files_included"] == 1 and "def greet" in packed["bundle"]

    deps = registry.call("deps_inspect", {})
    assert deps["ok"] is True and deps["count"] == 1

    env = registry.call("env_check", {})
    assert env["ok"] is True and env["missing_keys"] == ["API_KEY"]
    assert "should_never_leak" not in json.dumps(env)

    assert registry.call("think_step", {"action": "add", "thought": "Check schema first"})["step_number"] == 1
    assert registry.call("think_step", {"action": "list"})["count"] == 1
    assert registry.call("think_step", {"action": "clear"})["cleared"] == 1

    rx = registry.call("regex_test", {"pattern": r"v(\d+)\.(\d+)", "text": "release v1.2 and v3.4"})
    assert rx["ok"] is True and rx["count"] == 2 and rx["matches"][0]["groups"] == ["1", "2"]

    now = registry.call("time_now", {"utc_offset_hours": 3})
    assert now["ok"] is True and now["utc_offset_hours"] == 3.0


def test_extra_tools_log_toc_schema_hash_port(tmp_path: Path) -> None:
    (tmp_path / "app.log").write_text("INFO ok\nWARN slow\nERROR crash\n", encoding="utf-8")
    (tmp_path / "doc.md").write_text("# Title\n## Setup\n", encoding="utf-8")
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    tail = registry.call("log_tail", {"path": "app.log", "level": "ERROR"})
    assert tail["ok"] is True and tail["returned_lines"] == 1 and "crash" in tail["content"]

    toc = registry.call("markdown_toc", {"path": "doc.md"})
    assert toc["ok"] is True and toc["count"] == 2 and "- [Title](#title)" in toc["toc_markdown"]

    schema = registry.call("json_schema_infer", {"json_text": '{"name": "local", "count": 3}'})
    assert schema["ok"] is True and schema["schema"]["properties"]["count"]["type"] == "integer"

    hashed = registry.call("hash_file", {"path": "doc.md", "algorithm": "sha256"})
    assert hashed["ok"] is True and len(hashed["digest"]) == 64

    ports = registry.call("port_check", {"port": 65530})
    assert ports["ok"] is True and ports["checked"] == 1


def test_remote_llm_tools_and_token_protected_gateway(tmp_path: Path) -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    from remote_gateway import create_remote_gateway

    class MockOllama(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _json(self, obj: dict) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/api/version":
                self._json({"version": "0.6.0-mock"})
            elif self.path == "/api/tags":
                self._json({"models": [{"name": "qwen2.5-coder:7b", "size": 4_500_000_000, "details": {"quantization_level": "Q4_K_M"}}]})
            elif self.path == "/api/ps":
                self._json({"models": [{"name": "qwen2.5-coder:7b", "size_vram": 4_200_000_000, "expires_at": "2026-12-01T22:00:00Z"}]})

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            if self.path == "/api/generate":
                self._json({"done": True, "done_reason": "unload"})
            elif self.path == "/api/chat":
                self._json({"message": {"role": "assistant", "content": "pong from local model"}})

    mock_llm = HTTPServer(("127.0.0.1", 0), MockOllama)
    mock_port = mock_llm.server_address[1]
    t_llm = threading.Thread(target=mock_llm.serve_forever, daemon=True)
    t_llm.start()

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
    gw = create_remote_gateway("127.0.0.1", 0, "secret-test-token", registry)
    gw_port = gw.server_address[1]
    t_gw = threading.Thread(target=gw.serve_forever, daemon=True)
    t_gw.start()

    try:
        llm_url = f"http://127.0.0.1:{mock_port}"
        assert registry.call("llm_health", {"host": llm_url})["version"] == "0.6.0-mock"
        assert registry.call("llm_models", {"host": llm_url})["count"] == 1
        assert registry.call("llm_running", {"host": llm_url})["count"] == 1
        assert registry.call("llm_unload", {"host": llm_url, "model": "qwen2.5-coder:7b"})["unloaded"] is True
        assert registry.call("llm_chat", {"host": llm_url, "model": "qwen2.5-coder:7b", "prompt": "ping"})["reply"] == "pong from local model"

        # Unauthorized request must fail with 401
        try:
            urlopen(f"http://127.0.0.1:{gw_port}/api/health", timeout=5)
            raise AssertionError("Expected 401 Unauthorized")
        except HTTPError as err:
            assert err.code == 401

        # Authorized request succeeds
        req = Request(
            f"http://127.0.0.1:{gw_port}/api/call",
            data=json.dumps({"name": "llm_health", "arguments": {"host": llm_url}}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer secret-test-token"},
        )
        with urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            assert data["ok"] is True and data["version"] == "0.6.0-mock"
    finally:
        gw.shutdown()
        gw.server_close()
        mock_llm.shutdown()
        mock_llm.server_close()


def test_tool_profiles_and_benchmark_runner(tmp_path: Path) -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import pytest
    from agent_runner import run_benchmark

    minimal = build_default_registry(root_dir=tmp_path, profile="minimal")
    coding = build_default_registry(root_dir=tmp_path, profile="coding")
    remote = build_default_registry(root_dir=tmp_path, profile="remote")
    assert len(minimal.names()) == 6
    assert "git_diff" in coding.names() and "git_diff" not in minimal.names()
    assert "llm_unload" in remote.names()
    with pytest.raises(ValueError):
        build_default_registry(root_dir=tmp_path, profile="nonexistent")

    # Prepare repo files for benchmark cases
    (tmp_path / "README.md").write_text("# Local AI Tools\nDemo\n", encoding="utf-8")
    (tmp_path / "registry.py").write_text("class ToolRegistry:\n    pass\n", encoding="utf-8")
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "mcp-config.example.json").write_text(
        json.dumps({"mcpServers": {"local-ai-tools": {"command": "python3"}}}),
        encoding="utf-8",
    )

    class MockBenchOllama(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            msgs = body["messages"]
            last = msgs[-1]
            if last["role"] == "tool":
                reply = f"Result: {last['content']}"
                payload = {"message": {"role": "assistant", "content": reply}}
            else:
                text = last["content"]
                if "safe_calc" in text:
                    call = {"function": {"name": "safe_calc", "arguments": {"expression": "(125 * 4) + sqrt(144)"}}}
                elif "repo_tree" in text:
                    call = {"function": {"name": "repo_tree", "arguments": {"max_depth": 2}}}
                elif "doc_read" in text:
                    call = {"function": {"name": "doc_read", "arguments": {"path": "README.md", "max_lines": 5}}}
                elif "code_search" in text:
                    call = {"function": {"name": "code_search", "arguments": {"query": "ToolRegistry"}}}
                else:
                    call = {"function": {"name": "json_query", "arguments": {"path": "shared/mcp-config.example.json", "query": "mcpServers.local-ai-tools.command"}}}
                payload = {"message": {"role": "assistant", "content": "", "tool_calls": [call]}}
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), MockBenchOllama)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")
        report = run_benchmark(registry, "ollama", f"http://127.0.0.1:{port}", "mock-7b", timeout=10.0)
        assert "5/5" in report and "100%" in report
    finally:
        srv.shutdown()
        srv.server_close()



