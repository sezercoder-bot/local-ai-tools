"""Comprehensive unit & CLI tests for v2 Pipeline DAG runner, ToolTelemetry, and MCP Server v2."""

from __future__ import annotations

import io
import json
import sys
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PY_TOOLS_DIR = Path(__file__).resolve().parents[1]
for p in (str(REPO_ROOT), str(PY_TOOLS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import agent_runner
import local_ai_tools
import mcp_server
from core.pipeline import (
    PipelineValidationError,
    evaluate_when,
    interpolate_value,
    run_pipeline,
    validate_pipeline,
)
from core.registry import ToolRegistry, ToolSpec
from core.telemetry import ToolTelemetry
from core.tools import build_default_registry


def test_telemetry_metrics_percentiles_error_rate_and_thread_safety() -> None:
    telemetry = ToolTelemetry(max_samples_per_tool=50)
    for i in range(1, 21):
        telemetry.record("safe_calc", ok=(i % 5 != 0), latency_ms=float(i))

    snap = telemetry.snapshot()
    assert snap["summary"]["total_calls"] == 20
    assert snap["summary"]["error_count"] == 4
    assert snap["summary"]["error_rate"] == 0.2
    assert snap["summary"]["avg_latency_ms"] == 10.5
    assert snap["summary"]["p95_latency_ms"] == 19.0
    assert snap["summary"]["tools_invoked"] == 1

    calc = snap["tools"]["safe_calc"]
    assert calc["calls"] == 20
    assert calc["ok_count"] == 16
    assert calc["error_count"] == 4
    assert calc["min_latency_ms"] == 1.0
    assert calc["max_latency_ms"] == 20.0
    assert calc["p95_latency_ms"] == 19.0
    assert calc["last_status"] == "error"

    # Concurrent recording must remain exact.
    telemetry.reset()
    assert telemetry.snapshot()["summary"]["total_calls"] == 0

    def worker(idx: int) -> None:
        for _ in range(25):
            telemetry.record(f"tool_{idx % 3}", ok=True, latency_ms=2.5)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    after = telemetry.snapshot()
    assert after["summary"]["total_calls"] == 150
    assert after["summary"]["error_count"] == 0
    assert after["summary"]["tools_invoked"] == 3


def test_pipeline_dag_execution_interpolation_and_conditions(tmp_path: Path) -> None:
    (tmp_path / "notes.md").write_text("# Demo\nLine 2\nLine 3\nLine 4\n", encoding="utf-8")
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    # Note: 'calc' is placed BEFORE 'read' in JSON to verify topological reordering via implicit dependency.
    spec = {
        "name": "dag-demo",
        "description": "Implicit & explicit DAG edges with conditions",
        "vars": {"doc": "notes.md", "limit": 2},
        "steps": [
            {
                "id": "calc",
                "tool": "safe_calc",
                "when": "{{steps.read.output.total_lines}} >= 4 and {{steps.read.ok}} == true",
                "args": {"expression": "{{steps.read.output.total_lines}} * 10 + {{vars.limit}}"},
            },
            {
                "id": "skipped_branch",
                "tool": "safe_calc",
                "depends_on": ["calc"],
                "when": "{{steps.calc.output.result}} > 9999",
                "args": {"expression": "1 + 1"},
            },
            {
                "id": "skipped_child",
                "tool": "safe_calc",
                "depends_on": ["skipped_branch"],
                "args": {"expression": "2 + 2"},
            },
            {
                "id": "read",
                "tool": "doc_read",
                "args": {"path": "{{vars.doc}}", "max_lines": "{{vars.limit}}"},
            },
        ],
    }

    trace = run_pipeline(spec, registry)
    assert trace["ok"] is True
    assert trace["dry_run"] is False
    assert trace["execution_order"] == ["read", "calc", "skipped_branch", "skipped_child"]
    assert trace["levels"] == [["read"], ["calc"], ["skipped_branch"], ["skipped_child"]]
    assert trace["summary"] == {"total": 4, "succeeded": 2, "failed": 0, "skipped": 2}
    assert trace["total_latency_ms"] >= 0.0

    by_id = {s["id"]: s for s in trace["steps"]}
    assert by_id["read"]["status"] == "ok"
    assert by_id["read"]["resolved_args"] == {"path": "notes.md", "max_lines": 2}
    assert by_id["read"]["latency_ms"] >= 0.0
    assert by_id["calc"]["status"] == "ok"
    assert by_id["calc"]["output"]["result"] == 42
    assert by_id["skipped_branch"]["status"] == "skipped"
    assert by_id["skipped_branch"]["condition_result"] is False
    assert by_id["skipped_child"]["status"] == "skipped"
    assert "skipped" in by_id["skipped_child"]["skip_reason"]


def test_pipeline_dry_run_does_not_execute_tools(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("hello\n", encoding="utf-8")
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    spec = {
        "name": "plan-only",
        "steps": [
            {"id": "s1", "tool": "repo_tree", "args": {"max_depth": 1}},
            {"id": "s2", "tool": "doc_read", "depends_on": ["s1"], "args": {"path": "a.txt"}},
        ],
    }
    plan = run_pipeline(spec, registry, dry_run=True)
    assert plan["ok"] is True
    assert plan["valid"] is True
    assert plan["dry_run"] is True
    assert plan["execution_order"] == ["s1", "s2"]
    assert plan["levels"] == [["s1"], ["s2"]]
    assert all(s["status"] == "planned" for s in plan["steps"])
    assert registry.telemetry.snapshot()["summary"]["total_calls"] == 0


def test_pipeline_error_halting_and_continue_on_error_fallback(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    halting_spec = {
        "name": "halt-test",
        "steps": [
            {"id": "boom", "tool": "safe_calc", "args": {"expression": "1 / 0"}},
            {"id": "after", "tool": "safe_calc", "depends_on": ["boom"], "args": {"expression": "1 + 1"}},
        ],
    }
    halted = run_pipeline(halting_spec, registry)
    assert halted["ok"] is False
    assert halted["summary"] == {"total": 2, "succeeded": 0, "failed": 1, "skipped": 1}
    assert halted["steps"][1]["status"] == "skipped"

    fallback_spec = {
        "name": "fallback-test",
        "steps": [
            {"id": "boom", "tool": "safe_calc", "continue_on_error": True, "args": {"expression": "1 / 0"}},
            {
                "id": "recover",
                "tool": "safe_calc",
                "depends_on": ["boom"],
                "when": "{{steps.boom.status}} == 'error'",
                "args": {"expression": "40 + 2"},
            },
        ],
    }
    recovered = run_pipeline(fallback_spec, registry)
    assert recovered["ok"] is False  # failed count == 1
    assert recovered["summary"] == {"total": 2, "succeeded": 1, "failed": 1, "skipped": 0}
    assert recovered["steps"][1]["status"] == "ok"
    assert recovered["steps"][1]["output"]["result"] == 42


def test_pipeline_validation_cycles_schema_and_security(tmp_path: Path) -> None:
    registry = build_default_registry(root_dir=tmp_path, memory_db=tmp_path / "mem.sqlite")

    # Direct 2-node cycle
    with pytest.raises(PipelineValidationError) as cyc_err:
        validate_pipeline(
            {
                "name": "cyclic",
                "steps": [
                    {"id": "a", "tool": "safe_calc", "depends_on": ["b"], "args": {"expression": "1"}},
                    {"id": "b", "tool": "safe_calc", "depends_on": ["a"], "args": {"expression": "2"}},
                ],
            },
            registry=registry,
        )
    assert cyc_err.value.cycle is not None
    assert len(cyc_err.value.cycle) >= 3
    assert cyc_err.value.cycle[0] == cyc_err.value.cycle[-1]

    # Implicit cycle via variable interpolation
    with pytest.raises(PipelineValidationError) as imp_cyc:
        validate_pipeline(
            {
                "steps": [
                    {"id": "a", "tool": "safe_calc", "args": {"expression": "{{steps.b.output.result}} + 1"}},
                    {"id": "b", "tool": "safe_calc", "args": {"expression": "{{steps.a.output.result}} + 1"}},
                ],
            },
            registry=registry,
        )
    assert "Cycle detected" in str(imp_cyc.value)

    # Unknown tool, duplicate ID, self-dependency, unsafe 'when'
    for bad_spec in (
        {"steps": []},
        {"steps": [{"id": "s1", "tool": "nonexistent_tool"}]},
        {"steps": [{"id": "s1", "tool": "safe_calc"}, {"id": "s1", "tool": "safe_calc"}]},
        {"steps": [{"id": "s1", "tool": "safe_calc", "depends_on": ["s1"]}]},
        {"steps": [{"id": "s1", "tool": "safe_calc", "when": "__import__('os').system('echo x')"}]},
        {"steps": [{"id": "s1", "tool": "safe_calc", "args": {"expression": "{{steps.ghost.output.result}}"}}]},
    ):
        with pytest.raises(PipelineValidationError):
            validate_pipeline(bad_spec, registry=registry)

    # Safe expression helpers directly
    ctx = {"vars": {"env": "prod"}, "steps": {"s1": {"ok": True, "output": {"items": [{"name": "x"}]}}}}
    assert interpolate_value("{{steps.s1.output.items[0].name}}", ctx) == "x"
    assert evaluate_when("len({{steps.s1.output.items}}) == 1 and {{vars.env}} in ['dev', 'prod']", ctx) is True


def test_pipeline_cli_in_local_ai_tools_and_agent_runner(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "README.md").write_text("# Hello\nLine two\n", encoding="utf-8")
    spec_file = tmp_path / "pipe.json"
    spec_file.write_text(
        json.dumps(
            {
                "name": "cli-test",
                "vars": {"doc": "README.md"},
                "steps": [
                    {"id": "read", "tool": "doc_read", "args": {"path": "{{vars.doc}}", "max_lines": 5}},
                    {"id": "calc", "tool": "safe_calc", "args": {"expression": "{{steps.read.output.total_lines}} * 3"}},
                ],
            }
        ),
        encoding="utf-8",
    )

    # local_ai_tools.py pipeline --dry-run
    code = local_ai_tools.main(["pipeline", str(spec_file), "--root", str(tmp_path), "--dry-run"])
    assert code == 0
    dry_out = json.loads(capsys.readouterr().out)
    assert dry_out["dry_run"] is True and dry_out["execution_order"] == ["read", "calc"]

    # local_ai_tools.py pipeline run + --output
    out_file = tmp_path / "trace.json"
    code = local_ai_tools.main(["pipeline", str(spec_file), "--root", str(tmp_path), "--output", str(out_file)])
    assert code == 0
    saved = json.loads(out_file.read_text(encoding="utf-8"))
    assert saved["ok"] is True and saved["steps"][1]["output"]["result"] == 6

    # Cyclic pipeline returns exit 2 with structured JSON error
    cyclic_file = tmp_path / "cyclic.json"
    cyclic_file.write_text(
        json.dumps(
            {
                "steps": [
                    {"id": "x", "tool": "safe_calc", "depends_on": ["y"], "args": {"expression": "1"}},
                    {"id": "y", "tool": "safe_calc", "depends_on": ["x"], "args": {"expression": "2"}},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert local_ai_tools.main(["pipeline", str(cyclic_file), "--root", str(tmp_path)]) == 2
    cyc_json = json.loads(capsys.readouterr().out)
    assert cyc_json["valid"] is False and cyc_json["cycle"]

    # agent_runner.py --pipeline - (stdin) + --vars override
    monkeypatch.setattr(sys, "stdin", io.StringIO(spec_file.read_text(encoding="utf-8")))
    rc = agent_runner.main(["--root", str(tmp_path), "--pipeline", "-", "--vars", '{"doc": "README.md"}'])
    assert rc == 0
    runner_out = json.loads(capsys.readouterr().out)
    assert runner_out["ok"] is True and runner_out["steps"][1]["output"]["result"] == 6


def test_mcp_server_v2_resources_prompts_and_telemetry(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    workspace = tmp_path / "ws"
    outside.mkdir()
    workspace.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("SECRET_DO_NOT_READ", encoding="utf-8")
    (workspace / "README.md").write_text("# Workspace README\nBody text.\n", encoding="utf-8")
    (workspace / "escape.md").symlink_to(secret)

    registry = build_default_registry(root_dir=workspace, memory_db=workspace / "mem.sqlite")

    # initialize advertises v2 capabilities
    init = mcp_server.handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, registry)
    assert init is not None
    assert init["result"]["serverInfo"] == {"name": "local-ai-tools", "version": "2.0.0"}
    caps = init["result"]["capabilities"]
    assert "tools" in caps and "resources" in caps and "prompts" in caps

    # Default tools/list stays at 40 tools for full backward compatibility
    tools_res = mcp_server.handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, registry)
    assert tools_res is not None and len(tools_res["result"]["tools"]) == 40

    # Invoke tools (2 ok + 1 error) and inspect live telemetry via MCP resource
    mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "safe_calc", "arguments": {"expression": "2 + 2"}}},
        registry,
    )
    mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "safe_calc", "arguments": {"expression": "1 / 0"}}},
        registry,
    )
    mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "doc_read", "arguments": {"path": "README.md"}}},
        registry,
    )

    res_list = mcp_server.handle_rpc_message({"jsonrpc": "2.0", "id": 6, "method": "resources/list"}, registry)
    assert res_list is not None
    uris = [r["uri"] for r in res_list["result"]["resources"]]
    assert mcp_server.TELEMETRY_RESOURCE_URI in uris
    assert mcp_server.WORKSPACE_INFO_URI in uris
    assert mcp_server.PROFILES_RESOURCE_URI in uris
    assert "lat://workspace/file/README.md" in uris

    tpl_list = mcp_server.handle_rpc_message({"jsonrpc": "2.0", "id": 7, "method": "resources/templates/list"}, registry)
    assert tpl_list is not None and len(tpl_list["result"]["resourceTemplates"]) == 1

    # Read telemetry metrics resource
    tel_read = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 8, "method": "resources/read", "params": {"uri": mcp_server.TELEMETRY_RESOURCE_URI}},
        registry,
    )
    assert tel_read is not None
    metrics = json.loads(tel_read["result"]["contents"][0]["text"])
    assert metrics["summary"]["total_calls"] == 3
    assert metrics["summary"]["error_count"] == 1
    assert metrics["tools"]["safe_calc"]["calls"] == 2
    assert metrics["tools"]["safe_calc"]["error_rate"] == 0.5
    assert metrics["tools"]["safe_calc"]["avg_latency_ms"] >= 0.0
    assert metrics["tools"]["safe_calc"]["p95_latency_ms"] >= 0.0
    assert metrics["tools"]["doc_read"]["calls"] == 1

    # Read workspace file resource & verify traversal/symlink blocking
    readme_read = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 9, "method": "resources/read", "params": {"uri": "lat://workspace/file/README.md"}},
        registry,
    )
    assert readme_read is not None and "Workspace README" in readme_read["result"]["contents"][0]["text"]

    traversal = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 10, "method": "resources/read", "params": {"uri": "lat://workspace/file/../outside/secret.txt"}},
        registry,
    )
    assert traversal is not None and traversal["error"]["code"] == -32602

    symlink_escape = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 11, "method": "resources/read", "params": {"uri": "lat://workspace/file/escape.md"}},
        registry,
    )
    assert symlink_escape is not None and symlink_escape["error"]["code"] == -32602

    missing_res = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 12, "method": "resources/read", "params": {"uri": "lat://unknown/item"}},
        registry,
    )
    assert missing_res is not None and missing_res["error"]["code"] == -32002

    # prompts/list and prompts/get (EN & TR + validation)
    prompts_res = mcp_server.handle_rpc_message({"jsonrpc": "2.0", "id": 13, "method": "prompts/list"}, registry)
    assert prompts_res is not None
    prompt_names = {p["name"] for p in prompts_res["result"]["prompts"]}
    assert {"code_review", "repo_onboarding", "debug_logs", "data_profile", "pipeline_design"} <= prompt_names

    review_tr = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 14, "method": "prompts/get", "params": {"name": "code_review", "arguments": {"lang": "tr", "focus": "güvenlik"}}},
        registry,
    )
    assert review_tr is not None
    assert "güvenlik" in review_tr["result"]["messages"][0]["content"]["text"]

    missing_arg = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 15, "method": "prompts/get", "params": {"name": "debug_logs", "arguments": {}}},
        registry,
    )
    assert missing_arg is not None and missing_arg["error"]["code"] == -32602

    unknown_prompt = mcp_server.handle_rpc_message(
        {"jsonrpc": "2.0", "id": 16, "method": "prompts/get", "params": {"name": "does_not_exist"}},
        registry,
    )
    assert unknown_prompt is not None and unknown_prompt["error"]["code"] == -32602

    # Optional telemetry tool helper
    mcp_server.register_telemetry_tool(registry)
    tool_snap = registry.call("telemetry_metrics", {})
    assert tool_snap["ok"] is True and tool_snap["summary"]["total_calls"] >= 3
