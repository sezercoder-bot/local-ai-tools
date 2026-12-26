# Changelog

All notable changes to **local-ai-tools** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned / In Progress
- Edge-case test hardening and CLI/MCP validation polish across Python (`packages/py-tools`), Go (`packages/go-core`), and TypeScript/Node (`packages/ts-web`).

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
