# Local AI Tools Catalog · Yerel AI Araç Kataloğu

[English](#english) · [Türkçe](#türkçe)

---

## English

A curated catalog of **40+ zero-dependency, local-model-friendly AI tools** across **Python**, **Go**, and **TypeScript/Node.js**. Every MCP/agent tool follows [shared/tool-contract.md](shared/tool-contract.md): flat parameters, bounded outputs safe for 7B–32B context windows, and actionable error hints.

### 1. Workspace & Code Tools (Claude Code / Cursor / Aider Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `repo_tree` | Cursor / IDE file explorer | Bounded directory tree skipping `.git`, `node_modules`, `__pycache__` | `--call-tool repo_tree --args '{"max_depth": 2}'` |
| `code_search` | ripgrep / IDE search | Case-insensitive text/symbol search with file paths and line numbers | `--call-tool code_search --args '{"query": "ToolRegistry"}'` |
| `doc_read` | Context-safe file reader | Line-numbered, paginated UTF-8 file reader locked to workspace root | `--call-tool doc_read --args '{"path": "README.md", "max_lines": 40}'` |
| `file_outline` | LSP Symbol Outline | Extracts classes, functions, types, and Markdown headings without reading full files | `--call-tool file_outline --args '{"path": "local_ai_tools.py"}'` |
| `file_patch` | Aider / Claude Code edit | Exact unique text replacement inside workspace root with `dry_run` preview | `--call-tool file_patch --args '{"path": "a.txt", "find": "old", "replace": "new", "dry_run": true}'` |
| `todo_scan` | Code health scanner | Collects `TODO`, `FIXME`, `HACK`, `BUG`, `NOTE` tags with line numbers | `--call-tool todo_scan --args '{}'` |

### 2. Developer Intelligence Tools (Context7 / Serena / Repomix Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `local_docs_index` | Context7 (offline) | Searches local Markdown docs by topic and returns ranked sections | `--call-tool local_docs_index --args '{"query": "MCP stdio"}'` |
| `symbol_refs` | Serena AST navigator | Finds definitions and all references of a symbol across the repo | `--call-tool symbol_refs --args '{"symbol": "ToolRegistry"}'` |
| `repo_pack` | Repomix / Gitingest | Packs a folder into a single bounded Markdown bundle for local contexts | `--call-tool repo_pack --args '{"path": "shared"}'` |
| `deps_inspect` | Dependency auditor | Summarizes `package.json`, `go.mod`, `requirements.txt`, and `pyproject.toml` | `--call-tool deps_inspect --args '{}'` |
| `env_check` | Config / `.env` linter | Compares `.env.example` vs `.env` keys without ever reading secret values | `--call-tool env_check --args '{}'` |

### 3. Git & Version Control Tools (PR Reviewer / Copilot Git Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `git_status` | Git status inspector | Current branch and compact modified/untracked file list | `--call-tool git_status --args '{}'` |
| `git_diff` | PR diff viewer | Context-capped working tree or staged diff (supports `stat_only`) | `--call-tool git_diff --args '{"stat_only": true}'` |
| `git_log` | Commit history reader | Recent commits with short hash, date, author, and subject | `--call-tool git_log --args '{"limit": 5}'` |
| `git_blame_line` | GitLens blame | Shows who last edited a bounded line range of a tracked file | `--call-tool git_blame_line --args '{"path": "README.md", "start_line": 1, "end_line": 10}'` |

### 4. Web, API, Data & Database Tools (Jina / Firecrawl / Postman / Data Analyst / Text-to-SQL Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `web_read` | Jina Reader / Perplexity fetch | Fetches HTTP(S) pages, strips scripts/styles/nav, returns paginated clean text | `--call-tool web_read --args '{"url": "https://example.com"}'` |
| `web_links` | Firecrawl link extractor | Extracts deduplicated hyperlinks and anchor labels from a web page | `--call-tool web_links --args '{"url": "https://example.com"}'` |
| `http_inspect` | HTTPie / Postman (read-only) | Sends `GET`/`HEAD` requests and reports status, latency, headers, and preview | `--call-tool http_inspect --args '{"url": "https://example.com", "method": "HEAD"}'` |
| `json_query` | `jq` / JSON Explorer | Queries local JSON files with dot/index paths like `a.b[0].c` | `--call-tool json_query --args '{"path": "shared/mcp-config.example.json", "query": "mcpServers"}'` |
| `csv_profile` | ChatGPT Data Analyst | Profiles CSV rows, empty counts, samples, and numeric min/max/avg | `--call-tool csv_profile --args '{"path": "examples/records.csv"}'` |
| `sqlite_query` | Text-to-SQL Explorer | Read-only (`SELECT`/`PRAGMA`) SQL runner and table lister for local `.sqlite` files | `--call-tool sqlite_query --args '{"db_path": ".local-ai-memory.sqlite"}'` |

### 5. Memory, Reasoning, Planning & Utility Tools (Sequential Thinking / Mem0 / Wolfram / Regex101 / Tiktoken)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `think_step` | Sequential Thinking MCP | Stores, lists, or clears structured step-by-step reasoning notes in SQLite | `--call-tool think_step --args '{"action": "add", "thought": "Step 1"}'` |
| `memory_save` | Mem0 / local notes | Saves or updates tagged notes in zero-setup SQLite storage | `--call-tool memory_save --args '{"key": "stack", "content": "Hybrid Python+Go+TS"}'` |
| `memory_search` | Local memory recall | Searches saved notes by keyword or lists latest entries | `--call-tool memory_search --args '{"query": "Hybrid"}'` |
| `task_board` | Devin Planner / Todoist | Persistent SQLite task checklist (`list`, `add`, `done`, `clear_done`) for multi-step agents | `--call-tool task_board --args '{"action": "list"}'` |
| `safe_calc` | Wolfram / Calculator | Safe AST math evaluator (`sqrt`, `log`, `sin`, `sum`, etc. — no `eval`) | `--call-tool safe_calc --args '{"expression": "(125 * 1.18) + sqrt(144)"}'` |
| `regex_test` | Regex101 | Tests regular expressions against sample text and returns match spans/groups | `--call-tool regex_test --args '{"pattern": "v(\\d+)", "text": "v1 v2"}'` |
| `text_diff` | Diffchecker | Compact unified diff between two text snippets | `--call-tool text_diff --args '{"left": "v1", "right": "v2"}'` |
| `prompt_budget` | Tiktoken / Context Estimator | Estimates token count and checks fit against 4K / 8K / 32K local context windows | `--call-tool prompt_budget --args '{"path": "README.md", "context_window": 8192}'` |
| `time_now` | MCP Time Server | Returns current date, time, weekday, ISO-8601, and Unix timestamp for any UTC offset | `--call-tool time_now --args '{"utc_offset_hours": 3}'` |
| `log_tail` | Log Viewer / Datadog tail | Reads last N lines of a log file with optional `ERROR`/`WARN` filter | `--call-tool log_tail --args '{"path": "app.log", "level": "ERROR"}'` |
| `markdown_toc` | Markdown TOC Generator | Extracts headings and generates a clickable Markdown table of contents | `--call-tool markdown_toc --args '{"path": "README.md"}'` |
| `json_schema_infer` | Quicktype / Schema Gen | Infers a compact JSON Schema from any local JSON file or snippet | `--call-tool json_schema_infer --args '{"path": "shared/mcp-config.example.json"}'` |
| `hash_file` | Checksum / Integrity Tool | Computes SHA-256, SHA-1, or MD5 checksum and byte size of a file | `--call-tool hash_file --args '{"path": "README.md"}'` |
| `port_check` | Local LLM Health Checker | Checks if Ollama (`11434`), llama.cpp (`8080`), LM Studio (`1234`), or vLLM (`8000`) are listening on `127.0.0.1` | `--call-tool port_check --args '{}'` |

### 6. Remote Local AI Control Tools (Ollama / llama.cpp / LM Studio / vLLM Remote Management)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `llm_health` | Server health probe | Checks latency, status, and version of a local or LAN/Tailscale LLM server | `--call-tool llm_health --args '{"backend": "ollama"}'` |
| `llm_models` | Model inventory API | Lists installed/served models on Ollama or OpenAI-compatible servers | `--call-tool llm_models --args '{"backend": "ollama"}'` |
| `llm_running` | Ollama `ps` / VRAM monitor | Shows models currently loaded in RAM/VRAM with memory size and expiry | `--call-tool llm_running --args '{}'` |
| `llm_unload` | Remote VRAM freer | Safely unloads a running Ollama model (`keep_alive=0`) to free memory remotely | `--call-tool llm_unload --args '{"model": "qwen2.5-coder:7b"}'` |
| `llm_chat` | Remote prompt runner | Sends a prompt to a local/LAN Ollama or OpenAI-compatible model and returns reply + latency | `--call-tool llm_chat --args '{"model": "qwen2.5-coder:7b", "prompt": "Hello"}'` |

> **Token-Protected Remote Control Gateway:** Run `make remote` (`packages/py-tools/remote_gateway.py`) to control your local AI models from your phone or another laptop over Tailscale / SSH / LAN with a mobile-friendly EN/TR UI and Bearer Token authentication.

### 7. Orchestration, MCP v2, Hybrid Go & TypeScript Modules + Classic CLI

- **Declarative Tool Pipeline / DAG Runner (`packages/py-tools/core/pipeline.py`, `local_ai_tools.py pipeline`, `agent_runner.py --pipeline`):**
  - Runs JSON DAG specs (`examples/pipeline.json`) with explicit `depends_on` and implicit `{{steps.<id>.output.<field>}}` / `{{vars.<key>}}` interpolation.
  - Safe AST-based conditional execution (`when`), `--dry-run` DAG wave planner, strict schema & cycle detection (`a -> b -> a`), and structured JSON execution traces with per-step latency.
- **MCP Server v2 (`packages/py-tools/mcp_server.py`):**
  - Exposes `tools/list` & `tools/call` alongside `resources/list`, `resources/read`, `resources/templates/list`, `prompts/list`, and `prompts/get` (5 bilingual EN/TR workflow prompts: `code_review`, `repo_onboarding`, `debug_logs`, `data_profile`, `pipeline_design`).
  - Live thread-safe in-memory per-tool telemetry (`calls`, `ok_count`, `error_count`, `error_rate`, `avg_latency_ms`, `p95_latency_ms`) exposed via the `lat://telemetry/metrics` MCP resource (plus optional `--enable-telemetry-tool`).
- **Go Fast Core (`packages/go-core`):**
  - `lat-core tree` — fast bounded directory tree
  - `lat-core grep` — fast case-insensitive text search
  - `lat-core stats` — fast `cloc`/`tokei` alternative
  - `lat-core hash-index` — parallel goroutine directory SHA-256/SHA-1/MD5 indexer with deterministic aggregate `tree_hash`
  - `lat-core pack-context` — token-budgeted, query-prioritized Markdown context packer strictly enforcing `--budget`
- **TypeScript / Node.js Web Layer (`packages/ts-web`):**
  - `htmlToCleanText`, `extractLinks`, `chunkTextForContext`, `validatePipelineDraft`, `buildTraceSummary`.
  - Interactive EN/TR **Local Tool Playground v2** (`make playground` → `http://127.0.0.1:4173`) with Tool Explorer, Visual + JSON **Pipeline Builder**, and **Execution Trace Viewer** with per-step latency waterfalls.
- **Classic CLI (`local_ai_tools.py`):** `inventory`, `compare`, `run`, `ask`, `search`, `csv-check`, `eval`, `pipeline`.

---

## Türkçe

**Python**, **Go** ve **TypeScript/Node.js** üzerinde çalışan, sıfır harici bağımlılıklı **40+ yerel model dostu AI aracı** kataloğu. Tüm MCP/ajan araçları [shared/tool-contract.md](shared/tool-contract.md) kurallarına uyar: düz parametreler, 7B–32B bağlam penceresini taşırmayan sınırlı çıktılar ve yol gösterici hata mesajları.

### 1. Kod & Çalışma Alanı Araçları (Claude Code / Cursor / Aider Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `repo_tree` | Cursor / IDE gezgini | `.git`, `node_modules`, `__pycache__` hariç sınırlı proje ağacı |
| `code_search` | ripgrep / IDE araması | Büyük/küçük harf duyarsız, dosya yolu + satır numaralı metin/sembol araması |
| `doc_read` | Güvenli dosya okuyucu | Kök klasör içinde satır numaralı ve sayfalamalı UTF-8 dosya okuma |
| `file_outline` | LSP Sembol Özeti | Tüm dosyayı okumadan sınıf, fonksiyon, tip ve Markdown başlıklarını satır numaralarıyla çıkarır |
| `file_patch` | Aider / Claude Code düzenleyici | Kök klasör içinde benzersiz metin değiştirme (`dry_run` önizleme destekli) |
| `todo_scan` | Kod sağlığı tarayıcı | `TODO`, `FIXME`, `HACK`, `BUG`, `NOTE` etiketlerini satır numaralarıyla toplar |

### 2. Geliştirici Zekâsı Araçları (Context7 / Serena / Repomix Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `local_docs_index` | Context7 (çevrimdışı) | Yerel Markdown dokümanlarında konu bazlı arama yapıp en ilgili bölümleri getirir |
| `symbol_refs` | Serena sembol gezgini | Bir fonksiyon/sınıf/tipin tanımını ve projedeki tüm referanslarını bulur |
| `repo_pack` | Repomix / Gitingest | Bir klasörü yerel model bağlamına sığacak tek bir Markdown paketine dönüştürür |
| `deps_inspect` | Bağımlılık denetçisi | `package.json`, `go.mod`, `requirements.txt` ve `pyproject.toml` bağımlılıklarını özetler |
| `env_check` | `.env` yapılandırma denetçisi | Gizli değerleri asla okumadan `.env.example` ile `.env` arasındaki eksik anahtarları bulur |

### 3. Git & Sürüm Kontrolü Araçları (PR Reviewer / Copilot Git Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `git_status` | Git durum özeti | Aktif dal ve değişen/izlenmeyen dosyaların kısa JSON listesi |
| `git_diff` | PR fark görüntüleyici | Bağlamı taşırmadan çalışma alanı veya staged diff'i (`stat_only` destekli) |
| `git_log` | Commit geçmişi | Kısa hash, tarih, yazar ve mesaj ile son commit'ler |
| `git_blame_line` | GitLens blame | Bir dosyanın belirli satır aralığını kimin ne zaman değiştirdiğini gösterir |

### 4. Web, API, Veri & Veritabanı Araçları (Jina / Firecrawl / Postman / Data Analyst / Text-to-SQL)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `web_read` | Jina Reader / Perplexity | HTTP(S) sayfasından script/style/menüyü temizleyip sayfalamalı metin döner |
| `web_links` | Firecrawl link çıkarıcı | Web sayfasındaki benzersiz bağlantıları başlıklarıyla çıkarır |
| `http_inspect` | HTTPie / Postman (salt-okunur) | `GET`/`HEAD` isteğiyle durum kodu, gecikme süresi, başlık ve önizleme döner |
| `json_query` | `jq` / JSON gezgini | Yerel JSON dosyalarında `a.b[0].c` yol ifadesiyle sorgulama |
| `csv_profile` | ChatGPT Data Analyst | CSV satır sayısı, boş alanlar, örnek değerler ve sayısal min/max/ortalama profili |
| `sqlite_query` | Text-to-SQL gezgini | Yerel `.sqlite` dosyalarında salt-okunur (`SELECT`/`PRAGMA`) sorgu ve tablo listeleme |

### 5. Hafıza, Akıl Yürütme, Planlama & Yardımcılar (Sequential Thinking / Mem0 / Wolfram / Regex101 / Tiktoken)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `think_step` | Sequential Thinking MCP | Küçük yerel modellerin adım adım düşünmesi için SQLite tabanlı düşünce defteri |
| `memory_save` | Mem0 / yerel notlar | Kurulumsuz SQLite veritabanına etiketli not kaydeder/günceller |
| `memory_search` | Yerel hafıza arama | Kayıtlı notlarda anahtar kelimeyle arama yapar veya son notları listeler |
| `task_board` | Devin Planner / Todoist | Çok adımlı yerel ajanlar için kalıcı SQLite görev listesi (`list`, `add`, `done`, `clear_done`) |
| `safe_calc` | Wolfram / Hesap makinesi | `eval()` kullanmayan güvenli AST matematik hesaplayıcı (`sqrt`, `log`, `sin`, `sum` vb.) |
| `regex_test` | Regex101 | Düzenli ifadeleri örnek metin üzerinde canlı test edip eşleşme ve grupları gösterir |
| `text_diff` | Diffchecker | İki metin arasındaki farkı kısa unified diff olarak verir |
| `prompt_budget` | Tiktoken / Bağlam Ölçer | Metin veya dosyanın tahmini token sayısını 4K / 8K / 32K bağlam penceresine göre ölçer |
| `time_now` | MCP Zaman Sunucusu | İstenen UTC ofsetine göre güncel tarih, saat, gün, ISO-8601 ve Unix zaman damgası verir |
| `log_tail` | Log Görüntüleyici | Log dosyasının son N satırını `ERROR`/`WARN` filtresiyle okur |
| `markdown_toc` | Markdown İçindekiler | Markdown dosyasının başlıklarından tıklanabilir içindekiler (TOC) üretir |
| `json_schema_infer` | Quicktype / Şema Üretici | Örnek JSON dosyasından veya metninden otomatik JSON Schema çıkarır |
| `hash_file` | Bütünlük / Checksum | Dosyanın SHA-256, SHA-1 veya MD5 özetini ve boyutunu hesaplar |
| `port_check` | Yerel LLM Sağlık Kontrolü | `127.0.0.1` üzerinde Ollama (`11434`), llama.cpp (`8080`), LM Studio (`1234`), vLLM (`8000`) portlarını kontrol eder |

### 6. Yerel AI Uzaktan Kontrol Araçları (Ollama / llama.cpp / LM Studio / vLLM)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `llm_health` | Sunucu sağlık kontrolü | Yerel veya LAN/Tailscale üzerindeki AI sunucusunun sürüm ve gecikmesini ölçer |
| `llm_models` | Model envanteri | Ollama veya OpenAI-uyumlu sunucudaki kurulu modelleri listeler |
| `llm_running` | Ollama `ps` / VRAM izleyici | Şu an RAM/VRAM'de yüklü aktif modelleri ve bellek kullanımını gösterir |
| `llm_unload` | Uzaktan VRAM boşaltıcı | Çalışan Ollama modelini (`keep_alive=0`) uzaktan güvenle kapatıp belleği boşaltır |
| `llm_chat` | Uzaktan istem çalıştırıcı | Yerel/uzak Ollama veya OpenAI-uyumlu modele istem gönderip yanıt ve süre alır |

> **Token Korumalı Uzaktan Kontrol Ağ Geçidi:** `make remote` (`packages/py-tools/remote_gateway.py`) ile telefonundan veya başka bilgisayardan (Tailscale / SSH / LAN üzerinden) mobil uyumlu EN/TR arayüz ve Bearer Token güvenliğiyle yerel AI modellerini uzaktan yönetebilirsin.

### 7. Orkestrasyon, MCP v2, Hibrit Go & TypeScript Modülleri + Klasik CLI

- **Bildirimsel Araç Pipeline / DAG Çalıştırıcı (`packages/py-tools/core/pipeline.py`, `local_ai_tools.py pipeline`, `agent_runner.py --pipeline`):**
  - JSON DAG tanımlarıyla (`examples/pipeline.json`) çok adımlı iş akışları çalıştırır; `{{steps.<id>.output.<alan>}}` ve `{{vars.<anahtar>}}` değişken yerleştirmeyi destekler.
  - Güvenli AST tabanlı koşullu çalıştırma (`when`), `--dry-run` dalga planlayıcı, şema & döngü (`cycle`) doğrulaması ve adım bazlı gecikmeli yapısal JSON izleme raporu üretir.
- **MCP Sunucusu v2 (`packages/py-tools/mcp_server.py`):**
  - `tools/*` yanında `resources/list`, `resources/read`, `resources/templates/list`, `prompts/list` ve `prompts/get` (EN/TR destekli 5 hazır istem: `code_review`, `repo_onboarding`, `debug_logs`, `data_profile`, `pipeline_design`) yöntemlerini destekler.
  - Bellek içi araç başına canlı telemetri metriklerini (çağrı sayısı, ortalama/p95 gecikme, hata oranı) `lat://telemetry/metrics` MCP kaynağı (ve isteğe bağlı `--enable-telemetry-tool` aracı) üzerinden sunar.
- **Go Hızlı Çekirdek (`packages/go-core`):**
  - `lat-core tree`, `lat-core grep`, `lat-core stats` (hızlı `cloc`/`tokei` alternatifi)
  - `lat-core hash-index` — paralel goroutine dizin SHA-256/SHA-1/MD5 indeksleyici ve deterministik `tree_hash`
  - `lat-core pack-context` — token bütçesine sıkı uyan, sorgu öncelikli Markdown bağlam paketleyici
- **TypeScript / Node.js Web Katmanı (`packages/ts-web`):**
  - `htmlToCleanText`, `extractLinks`, `chunkTextForContext`, `validatePipelineDraft`, `buildTraceSummary`.
  - Etkileşimli TR/EN **Local Tool Playground v2** (`make playground` → `http://127.0.0.1:4173`): Araç Gezgini, Görsel + JSON **Pipeline Oluşturucu** ve adım bazlı gecikmeli **İzleme Görüntüleyici**.
- **Klasik CLI (`local_ai_tools.py`):** `inventory`, `compare`, `run`, `ask`, `search`, `csv-check`, `eval`, `pipeline`.
