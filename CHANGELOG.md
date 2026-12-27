# Changelog

All notable changes to **local-ai-tools** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.0.0] - 2026-12-27

Major cross-language level-up across Python, Go, and TypeScript/Node while preserving zero external runtime dependencies and 100% backward compatibility with all existing CLI commands, 40 tools, and tests.

### Added
- **Python Declarative Tool Pipeline / DAG Runner (`packages/py-tools/core/pipeline.py`, `local_ai_tools.py pipeline`, `agent_runner.py --pipeline`)**:
  - Executes JSON DAG specs (`examples/pipeline.json`) with wave-ordered topological sorting, explicit `depends_on` plus implicit `{{steps.<id>.output.<field>}}` / `{{vars.<key>}}` dependency resolution and type-preserving interpolation.
  - Safe AST-based conditional execution (`when`), `--dry-run` DAG planner, schema & exact cycle detection (`a -> b -> a`), `--continue-on-error` fallback workflows, and structured JSON execution traces with per-step latency (`latency_ms`).
- **MCP Server v2 & Live Per-Tool Telemetry (`packages/py-tools/mcp_server.py`, `packages/py-tools/core/telemetry.py`)**:
  - Added `resources/list`, `resources/read`, `resources/templates/list`, `prompts/list`, and `prompts/get` (5 bilingual EN/TR workflow prompts: `code_review`, `repo_onboarding`, `debug_logs`, `data_profile`, `pipeline_design`) alongside the 40 built-in tools.
  - Added thread-safe in-memory per-tool telemetry tracking (`calls`, `ok_count`, `error_count`, `error_rate`, `avg_latency_ms`, `p95_latency_ms`, `min_latency_ms`, `max_latency_ms`) exposed via the `lat://telemetry/metrics` MCP resource and optional `--enable-telemetry-tool`.
  - Root-confined workspace document resources (`lat://workspace/file/<path>`) blocking path traversal and symlink escapes.
- **Go Fast Core v2 (`packages/go-core`)**:
  - `lat-core hash-index`: fast parallel goroutine directory hasher (`sha256`, `sha1`, `md5`) with extension/size filters, symlink safety, and deterministic aggregate `tree_hash`.
  - `lat-core pack-context`: token-budgeted, query-prioritized Markdown context packer strictly enforcing `--budget`, skipping binaries/symlinks, and applying rune-safe UTF-8 truncation.
  - Full Go unit and race-detector test suite (`go test -race -v ./...`).
- **TypeScript / Node Web Playground v2 (`packages/ts-web`)**:
  - Added visual + JSON **Pipeline Builder** (preset templates, step editor, live DAG wave preview, server dry-run validation & execution) and **Execution Trace Viewer** (per-step latency waterfall bars, status pills, expandable args/output inspector) with complete EN/TR bilingual toggle (`src/pipeline-ui.mjs`, `src/playground.mjs`).
  - Added REST endpoints: `GET /api/pipelines/samples`, `POST /api/pipeline/validate`, `POST /api/pipeline/run`, `GET /api/traces`, `DELETE /api/traces`, and comprehensive `node --test` coverage (`test/pipeline-ui.test.mjs`).
- **Tests, Docs & CI**:
  - Added `packages/py-tools/tests/test_v2_pipeline_mcp.py`, `packages/go-core/cmd/lat-core/v2_test.go`, `packages/ts-web/test/pipeline-ui.test.mjs`, and `examples/pipeline.json`.
  - Updated `README.md` (EN/TR), `TOOLS_CATALOG.md` (EN/TR), `Makefile`, and `.github/workflows/ci.yml`.

### Fixed
- Drained oversized HTTP request bodies cleanly before responding with `413 Payload Too Large` in `packages/ts-web/src/playground.mjs`, eliminating keep-alive socket cancellation errors on Node.js 22.

## [1.0.0] - 2026-12-26

First stable release candidate readiness milestone uniting the zero-dependency classic CLI, 40 local-model MCP/agent tools, Go fast filesystem core, TypeScript/Node Web Playground, and evaluation tooling.

### Added
- **Offline Evaluation Replay (`scripts/replay_eval.py`)**: Compare two saved JSONL evaluation runs (`examples/baseline.jsonl` vs `examples/candidate.jsonl`) with regression, unchanged-failure, and missing-case reports plus unit tests (`scripts/test_replay_eval.py`).
- **Repeated Model Comparisons & Warm-up Runs (`local_ai_tools.py compare`)**: `--repeat` (1–20) and `--warmup` options with median first-visible-text latency (counting only visible runs) and median total latency reports (`packages/py-tools/tests/test_compare_cli.py`).
- **Focused Tool Profiles, Benchmark & Environment Doctor**:
  - `--profile minimal|coding|data|remote|all` across `mcp_server.py` and `agent_runner.py` to keep schemas compact for 7B–8B local models.
  - `--bench` 5-task local tool-calling benchmark in `agent_runner.py`.
  - Hybrid Go acceleration (`packages/go-core/bin/lat-core`) for `repo_tree` and `code_search`.
  - `scripts/doctor.py` (`make doctor`) inspecting Python/Go/Node/Git runtimes, `lat-core` build status, and local AI server ports.
  - Remote Gateway Tools tab in `remote_gateway.py`.
- **40 Built-in Local-Model Agent Tools & MCP Stdio Server (`packages/py-tools`)**:
  - Workspace & Code: `repo_tree`, `code_search`, `doc_read`, `file_outline`, `file_patch`, `todo_scan`.
  - Dev Intelligence: `local_docs_index`, `symbol_refs`, `repo_pack`, `deps_inspect`, `env_check`.
  - Remote AI Control: `llm_health`, `llm_models`, `llm_running`, `llm_unload`, `llm_chat` plus token-protected Remote Control Gateway (`remote_gateway.py`, `make remote`).
  - Git & PR Review: `git_status`, `git_diff`, `git_log`, `git_blame_line`.
  - Web, API & Data: `web_read`, `web_links`, `http_inspect`, `json_query`, `csv_profile`, `sqlite_query`, `json_schema_infer`.
  - Memory, Reasoning & Utilities: `think_step`, `memory_save`, `memory_search`, `task_board`, `safe_calc`, `regex_test`, `text_diff`, `prompt_budget`, `time_now`, `log_tail`, `markdown_toc`, `hash_file`, `port_check`.
- **Go Zero-Dependency Core (`packages/go-core`)**: Fast `lat-core` CLI (`tree`, `grep`, `stats`) with unit tests.
- **TypeScript/Node.js Web Package (`packages/ts-web`)**: HTML-to-clean-text extraction, link extraction, RAG context chunking (`src/extract.mjs`), interactive EN/TR Web Playground (`src/playground.mjs`), and `node --test` suite.
- **Classic Standalone CLI (`local_ai_tools.py`)**: `inventory`, `compare`, `run`, `ask`, offline lexical/embedding `search`, offline `csv-check`, and `eval`.
- **Documentation & CI**: Bilingual `README.md`, `TOOLS_CATALOG.md`, `MCP_CLIENTS_CATALOG.md`, `PROMPTS_AND_RECIPES.md`, `CATALOG.md`, `shared/tool-contract.md`, `shared/mcp-config.example.json`, `Makefile`, `LICENSE` (MIT), and GitHub Actions CI (`.github/workflows/ci.yml`).

### Fixed
- Handled `BrokenPipeError` cleanly in `mcp_server.py`.
- Fixed operator precedence bug in Web Playground (`packages/ts-web/src/playground.mjs`).
- Increased Go `bufio.Scanner` buffer size in `packages/go-core/cmd/lat-core/main.go` for long lines.
- Tightened `port_check` input validation in `packages/py-tools/core/tools_extra.py`.
