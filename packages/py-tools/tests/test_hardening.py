"""Targeted edge-case and CLI/MCP validation tests for py-tools hardening."""

from __future__ import annotations

import io
import json
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

PY_TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(PY_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(PY_TOOLS_DIR))

import agent_runner
import mcp_server
from core.registry import ToolRegistry, ToolSpec
from core.tools import _CleanHTMLParser, build_default_registry
from remote_gateway import create_remote_gateway


def test_mcp_rpc_validation_and_stdio_recovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    # Non-dict params should return -32602 rather than raising AttributeError.
    bad_params = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": ["not-an-object"]},
        registry,
    )
    assert bad_params is not None and bad_params["error"]["code"] == -32602

    # Wrong jsonrpc version -> -32600.
    bad_ver = mcp_server.handle_rpc_message(
        {"jsonrpc": "1.0", "id": 2, "method": "ping"},
        registry,
    )
    assert bad_ver is not None and bad_ver["error"]["code"] == -32600

    # Notification without id -> None.
    assert mcp_server.handle_rpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}, registry) is None

    # Invalid arguments type in tools/call -> -32602.
    bad_args = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "safe_calc", "arguments": [1, 2]}},
        registry,
    )
    assert bad_args is not None and bad_args["error"]["code"] == -32602

    # Unknown method -> -32601.
    unknown = mcp_server.handle_rpc_message({"jsonrpc": "2.0", "id": 4, "method": "unknown/op"}, registry)
    assert unknown is not None and unknown["error"]["code"] == -32601

    # serve_stdio should recover from malformed JSON and non-object JSON and keep serving.
    stdin_lines = "\n".join([
        "{not json",
        "[1, 2, 3]",
        json.dumps({"jsonrpc": "2.0", "id": 10, "method": "ping"}),
    ]) + "\n"
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_lines))
    monkeypatch.setattr(sys, "stdout", out)
    assert mcp_server.serve_stdio(registry) == 0
    replies = [json.loads(line) for line in out.getvalue().strip().splitlines()]
    assert replies[0]["error"]["code"] == -32700
    assert replies[1]["error"]["code"] == -32600
    assert replies[2] == {"jsonrpc": "2.0", "id": 10, "result": {}}

    # CLI rejects missing --root directory with SystemExit(2).
    with pytest.raises(SystemExit) as exc_info:
        mcp_server.main(["--root", str(tmp_path / "does-not-exist")])
    assert exc_info.value.code == 2


def test_registry_handles_invalid_names_args_and_non_dict_handlers() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="broken_tool",
            description="Returns non-dict",
            parameters={"type": "object", "properties": {}},
            handler=lambda _args: "not-a-dict",  # type: ignore[arg-type,return-value]
        )
    )

    assert registry.call("", {})["ok"] is False
    assert registry.call(["bad"], {})["ok"] is False  # type: ignore[arg-type]
    assert registry.call("broken_tool", "{bad json")["ok"] is False
    assert registry.call("broken_tool", "[1, 2]")["ok"] is False
    assert registry.call("broken_tool", 123)["ok"] is False  # type: ignore[arg-type]
    res = registry.call("broken_tool", {})
    assert res["ok"] is False and "non-object" in res["error"]


def test_workspace_symlink_escape_bool_parsing_and_bounds(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    workspace = tmp_path / "workspace"
    outside.mkdir()
    workspace.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("TOP_SECRET_MARKER\n# TODO: leak\n", encoding="utf-8")

    (workspace / "escape.txt").symlink_to(secret)
    (workspace / "escape.md").symlink_to(secret)
    (workspace / "nested").mkdir()
    (workspace / "nested" / "deep.py").write_text("x = 1\n", encoding="utf-8")
    (workspace / "top.py").write_text("a = 1\nb = 2\n" + "z" * 400 + "\n", encoding="utf-8")

    registry = build_default_registry(root_dir=workspace, memory_db=workspace / "mem.sqlite")

    # Symlink escaping root must not be read or indexed.
    assert registry.call("doc_read", {"path": "escape.txt"})["ok"] is False
    assert registry.call("code_search", {"query": "TOP_SECRET_MARKER"})["count"] == 0
    assert registry.call("todo_scan", {})["count"] == 0
    assert registry.call("local_docs_index", {"query": "TOP_SECRET_MARKER"})["count"] == 0
    pack = registry.call("repo_pack", {"glob": "*.txt"})
    assert pack["ok"] is True and "TOP_SECRET_MARKER" not in pack["bundle"]

    # repo_tree with max_depth=1 must not include depth-2 files.
    tree = registry.call("repo_tree", {"max_depth": 1})
    assert tree["ok"] is True
    assert "nested/" in tree["entries"]
    assert "nested/deep.py" not in tree["entries"]

    # doc_read beyond EOF and single-line max_chars truncation.
    eof = registry.call("doc_read", {"path": "top.py", "start_line": 999})
    assert eof["ok"] is True and eof["has_more"] is False and eof["end_line"] <= eof["total_lines"]
    long_line = registry.call("doc_read", {"path": "top.py", "start_line": 3, "max_chars": 200})
    assert long_line["ok"] is True and long_line["truncated"] is True and len(long_line["content"]) <= 200

    # parse_bool: "false" must NOT behave as truthy dry_run.
    patched = registry.call(
        "file_patch",
        {"path": "top.py", "find": "a = 1", "replace": "a = 42", "dry_run": "false"},
    )
    assert patched["ok"] is True and patched["dry_run"] is False
    assert "a = 42" in (workspace / "top.py").read_text(encoding="utf-8")

    # clamp_int rejects booleans and fractional floats.
    assert registry.call("repo_tree", {"max_depth": True})["ok"] is False
    assert registry.call("repo_tree", {"max_depth": 1.5})["ok"] is False


def test_web_data_sqlite_csv_json_and_extra_hardening(tmp_path: Path) -> None:
    # CleanHTMLParser filters uppercase/padded javascript: and data: URLs.
    parser = _CleanHTMLParser(base_url="https://example.com")
    parser.feed(
        '<a href="  JavaScript:alert(1)">Bad1</a>'
        '<a href="data:text/html,hi">Bad2</a>'
        '<a href="/safe">Good</a>'
    )
    assert [link["url"] for link in parser.links] == ["https://example.com/safe"]

    (tmp_path / "cfg.json").write_text(json.dumps({"a": {"b": [10, 20]}}), encoding="utf-8")
    (tmp_path / "nums.csv").write_text("id,val\n1,10\n2,NaN\n3,inf\n", encoding="utf-8")
    (tmp_path / "fenced.md").write_text("# Real\n```md\n# Fake Inside Fence\n```\n## Next\n", encoding="utf-8")

    # SQLite DB whose filename contains '?' and '#' and stores a BLOB column.
    db_file = tmp_path / "edge?name#1.sqlite"
    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE items (id INTEGER, raw BLOB)")
        conn.execute("INSERT INTO items VALUES (1, ?)", (b"\xde\xad\xbe\xef",))
        conn.execute("INSERT INTO items VALUES (2, ?)", (b"\x01\x02",))
        conn.commit()

    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    # Malformed json_query paths fail cleanly.
    for bad_expr in ("a[", "a..b", "a.b[0]c"):
        assert registry.call("json_query", {"path": "cfg.json", "query": bad_expr})["ok"] is False

    # csv_profile must not emit NaN/Infinity in JSON output.
    prof = registry.call("csv_profile", {"path": "nums.csv"})
    assert prof["ok"] is True
    json.dumps(prof, allow_nan=False)

    # sqlite_query safely opens special filename, formats BLOBs, reports truncation, and blocks writes.
    sq = registry.call("sqlite_query", {"db_path": db_file.name, "sql": "SELECT id, raw FROM items ORDER BY id", "limit": 1})
    assert sq["ok"] is True and sq["truncated"] is True and sq["row_count"] == 1
    assert "deadbeef" in sq["rows"][0]["raw"]
    json.dumps(sq)

    cte_write = registry.call(
        "sqlite_query",
        {"db_path": db_file.name, "sql": "WITH x AS (SELECT 1) DELETE FROM items"},
    )
    assert cte_write["ok"] is False

    # markdown_toc ignores headings inside fenced code blocks.
    toc = registry.call("markdown_toc", {"path": "fenced.md"})
    assert toc["ok"] is True and [h["title"] for h in toc["headings"]] == ["Real", "Next"]

    # port_check rejects out-of-range and boolean ports instead of clamping.
    for bad_port in (0, -5, 65536, True, "abc"):
        assert registry.call("port_check", {"port": bad_port})["ok"] is False

    # safe_calc handles division by zero, domain errors, and huge exponents cleanly.
    for bad_expr in ("1 / 0", "sqrt(-1)", "log(0)", "9999999 ** 10"):
        assert registry.call("safe_calc", {"expression": bad_expr})["ok"] is False


def test_agent_runner_and_gateway_validation(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    # Empty token must be rejected by create_remote_gateway.
    with pytest.raises(ValueError):
        create_remote_gateway("127.0.0.1", 0, "   ", registry)

    # CLI validation for agent_runner.
    with pytest.raises(SystemExit) as bad_steps:
        agent_runner.main(["--root", str(tmp_path), "--max-steps", "0", "--list-tools"])
    assert bad_steps.value.code == 2

    with pytest.raises(SystemExit) as bad_timeout:
        agent_runner.main(["--root", str(tmp_path), "--timeout", "0", "--list-tools"])
    assert bad_timeout.value.code == 2

    with pytest.raises(SystemExit) as bad_root:
        agent_runner.main(["--root", str(tmp_path / "missing"), "--list-tools"])
    assert bad_root.value.code == 2

    # Invalid backend raises ValueError.
    with pytest.raises(ValueError):
        agent_runner.run_tool_loop_trace(registry, "bogus", "http://127.0.0.1:11434", "m", "hi")

    # Malformed response from mock LLM raises RuntimeError cleanly.
    class BadServer(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            raw = b'{"message": "not-a-dict"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), BadServer)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(RuntimeError, match="malformed"):
            agent_runner.run_tool_loop_trace(registry, "ollama", f"http://127.0.0.1:{port}", "m", "hi", timeout=5.0)
    finally:
        srv.shutdown()
        srv.server_close()

    # Gateway returns 400 on malformed JSON body.
    gw = create_remote_gateway("127.0.0.1", 0, "valid-token", registry)
    gw_port = gw.server_address[1]
    gw_thread = threading.Thread(target=gw.serve_forever, daemon=True)
    gw_thread.start()
    try:
        req = Request(
            f"http://127.0.0.1:{gw_port}/api/call",
            data=b"{bad json",
            headers={"Content-Type": "application/json", "Authorization": "Bearer valid-token"},
        )
        with pytest.raises(HTTPError) as err_info:
            urlopen(req, timeout=5)
        assert err_info.value.code == 400
    finally:
        gw.shutdown()
        gw.server_close()
