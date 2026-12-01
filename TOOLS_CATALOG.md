# Local AI Tools Catalog · Yerel AI Araç Kataloğu

[English](#english) · [Türkçe](#türkçe)

---

## English

A curated catalog of **30+ zero-dependency, local-model-friendly AI tools** across **Python**, **Go**, and **TypeScript/Node.js**. Every MCP/agent tool follows [shared/tool-contract.md](shared/tool-contract.md): flat parameters, bounded outputs safe for 7B–32B context windows, and actionable error hints.

### 1. Workspace & Code Tools (Claude Code / Cursor / Aider Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `repo_tree` | Cursor / IDE file explorer | Bounded directory tree skipping `.git`, `node_modules`, `__pycache__` | `--call-tool repo_tree --args '{"max_depth": 2}'` |
| `code_search` | ripgrep / IDE search | Case-insensitive text/symbol search with file paths and line numbers | `--call-tool code_search --args '{"query": "ToolRegistry"}'` |
| `doc_read` | Context-safe file reader | Line-numbered, paginated UTF-8 file reader locked to workspace root | `--call-tool doc_read --args '{"path": "README.md", "max_lines": 40}'` |
| `file_outline` | LSP Symbol Outline | Extracts classes, functions, types, and Markdown headings without reading full files | `--call-tool file_outline --args '{"path": "local_ai_tools.py"}'` |
| `file_patch` | Aider / Claude Code edit | Exact unique text replacement inside workspace root with `dry_run` preview | `--call-tool file_patch --args '{"path": "a.txt", "find": "old", "replace": "new", "dry_run": true}'` |
| `todo_scan` | Code health scanner | Collects `TODO`, `FIXME`, `HACK`, `BUG`, `NOTE` tags with line numbers | `--call-tool todo_scan --args '{}'` |

### 2. Git & Version Control Tools (PR Reviewer / Copilot Git Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `git_status` | Git status inspector | Current branch and compact modified/untracked file list | `--call-tool git_status --args '{}'` |
| `git_diff` | PR diff viewer | Context-capped working tree or staged diff (supports `stat_only`) | `--call-tool git_diff --args '{"stat_only": true}'` |
| `git_log` | Commit history reader | Recent commits with short hash, date, author, and subject | `--call-tool git_log --args '{"limit": 5}'` |
| `git_blame_line` | GitLens blame | Shows who last edited a bounded line range of a tracked file | `--call-tool git_blame_line --args '{"path": "README.md", "start_line": 1, "end_line": 10}'` |

### 3. Web, Data & Database Tools (Jina / Firecrawl / Data Analyst / Text-to-SQL Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `web_read` | Jina Reader / Perplexity fetch | Fetches HTTP(S) pages, strips scripts/styles/nav, returns paginated clean text | `--call-tool web_read --args '{"url": "https://example.com"}'` |
| `web_links` | Firecrawl link extractor | Extracts deduplicated hyperlinks and anchor labels from a web page | `--call-tool web_links --args '{"url": "https://example.com"}'` |
| `json_query` | `jq` / JSON Explorer | Queries local JSON files with dot/index paths like `a.b[0].c` | `--call-tool json_query --args '{"path": "shared/mcp-config.example.json", "query": "mcpServers"}'` |
| `csv_profile` | ChatGPT Data Analyst | Profiles CSV rows, empty counts, samples, and numeric min/max/avg | `--call-tool csv_profile --args '{"path": "examples/records.csv"}'` |
| `sqlite_query` | Text-to-SQL Explorer | Read-only (`SELECT`/`PRAGMA`) SQL runner and table lister for local `.sqlite` files | `--call-tool sqlite_query --args '{"db_path": ".local-ai-memory.sqlite"}'` |

### 4. Memory, Planning & Utility Tools (Mem0 / Devin Planner / Wolfram / Tiktoken Alternatives)

| Tool | Popular Alternative | What It Does | Example |
| --- | --- | --- | --- |
| `memory_save` | Mem0 / local notes | Saves or updates tagged notes in zero-setup SQLite storage | `--call-tool memory_save --args '{"key": "stack", "content": "Hybrid Python+Go+TS"}'` |
| `memory_search` | Local memory recall | Searches saved notes by keyword or lists latest entries | `--call-tool memory_search --args '{"query": "Hybrid"}'` |
| `task_board` | Devin Planner / Todoist | Persistent SQLite task checklist (`list`, `add`, `done`, `clear_done`) for multi-step agents | `--call-tool task_board --args '{"action": "list"}'` |
| `safe_calc` | Wolfram / Calculator | Safe AST math evaluator (`sqrt`, `log`, `sin`, `sum`, etc. — no `eval`) | `--call-tool safe_calc --args '{"expression": "(125 * 1.18) + sqrt(144)"}'` |
| `text_diff` | Diffchecker | Compact unified diff between two text snippets | `--call-tool text_diff --args '{"left": "v1", "right": "v2"}'` |
| `prompt_budget` | Tiktoken / Context Estimator | Estimates token count and checks fit against 4K / 8K / 32K local context windows | `--call-tool prompt_budget --args '{"path": "README.md", "context_window": 8192}'` |

### 5. Hybrid Go & TypeScript Modules + Classic CLI

- **Go Fast Core (`packages/go-core`):** `lat-core tree`, `lat-core grep`, `lat-core stats` (fast `cloc`/`tokei` alternative).
- **TypeScript / Node.js Web Layer (`packages/ts-web`):** `htmlToCleanText`, `extractLinks`, `chunkTextForContext` (overlapping RAG chunker).
- **Classic CLI (`local_ai_tools.py`):** `inventory`, `compare`, `run`, `ask`, `search`, `csv-check`, `eval`.

---

## Türkçe

**Python**, **Go** ve **TypeScript/Node.js** üzerinde çalışan, sıfır harici bağımlılıklı **30+ yerel model dostu AI aracı** kataloğu. Tüm MCP/ajan araçları [shared/tool-contract.md](shared/tool-contract.md) kurallarına uyar: düz parametreler, 7B–32B bağlam penceresini taşırmayan sınırlı çıktılar ve yol gösterici hata mesajları.

### 1. Kod & Çalışma Alanı Araçları (Claude Code / Cursor / Aider Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `repo_tree` | Cursor / IDE gezgini | `.git`, `node_modules`, `__pycache__` hariç sınırlı proje ağacı |
| `code_search` | ripgrep / IDE araması | Büyük/küçük harf duyarsız, dosya yolu + satır numaralı metin/sembol araması |
| `doc_read` | Güvenli dosya okuyucu | Kök klasör içinde satır numaralı ve sayfalamalı UTF-8 dosya okuma |
| `file_outline` | LSP Sembol Özeti | Tüm dosyayı okumadan sınıf, fonksiyon, tip ve Markdown başlıklarını satır numaralarıyla çıkarır |
| `file_patch` | Aider / Claude Code düzenleyici | Kök klasör içinde benzersiz metin değiştirme (`dry_run` önizleme destekli) |
| `todo_scan` | Kod sağlığı tarayıcı | `TODO`, `FIXME`, `HACK`, `BUG`, `NOTE` etiketlerini satır numaralarıyla toplar |

### 2. Git & Sürüm Kontrolü Araçları (PR Reviewer / Copilot Git Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `git_status` | Git durum özeti | Aktif dal ve değişen/izlenmeyen dosyaların kısa JSON listesi |
| `git_diff` | PR fark görüntüleyici | Bağlamı taşırmadan çalışma alanı veya staged diff'i (`stat_only` destekli) |
| `git_log` | Commit geçmişi | Kısa hash, tarih, yazar ve mesaj ile son commit'ler |
| `git_blame_line` | GitLens blame | Bir dosyanın belirli satır aralığını kimin ne zaman değiştirdiğini gösterir |

### 3. Web, Veri & Veritabanı Araçları (Jina / Firecrawl / Data Analyst / Text-to-SQL Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `web_read` | Jina Reader / Perplexity | HTTP(S) sayfasından script/style/menüyü temizleyip sayfalamalı metin döner |
| `web_links` | Firecrawl link çıkarıcı | Web sayfasındaki benzersiz bağlantıları başlıklarıyla çıkarır |
| `json_query` | `jq` / JSON gezgini | Yerel JSON dosyalarında `a.b[0].c` yol ifadesiyle sorgulama |
| `csv_profile` | ChatGPT Data Analyst | CSV satır sayısı, boş alanlar, örnek değerler ve sayısal min/max/ortalama profili |
| `sqlite_query` | Text-to-SQL gezgini | Yerel `.sqlite` dosyalarında salt-okunur (`SELECT`/`PRAGMA`) sorgu ve tablo listeleme |

### 4. Hafıza, Planlama & Yardımcı Araçlar (Mem0 / Devin Planner / Wolfram / Tiktoken Alternatifleri)

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `memory_save` | Mem0 / yerel notlar | Kurulumsuz SQLite veritabanına etiketli not kaydeder/günceller |
| `memory_search` | Yerel hafıza arama | Kayıtlı notlarda anahtar kelimeyle arama yapar veya son notları listeler |
| `task_board` | Devin Planner / Todoist | Çok adımlı yerel ajanlar için kalıcı SQLite görev listesi (`list`, `add`, `done`, `clear_done`) |
| `safe_calc` | Wolfram / Hesap makinesi | `eval()` kullanmayan güvenli AST matematik hesaplayıcı (`sqrt`, `log`, `sin`, `sum` vb.) |
| `text_diff` | Diffchecker | İki metin arasındaki farkı kısa unified diff olarak verir |
| `prompt_budget` | Tiktoken / Bağlam Ölçer | Metin veya dosyanın tahmini token sayısını 4K / 8K / 32K bağlam penceresine göre ölçer |

### 5. Hibrit Go & TypeScript Modülleri + Klasik CLI

- **Go Hızlı Çekirdek (`packages/go-core`):** `lat-core tree`, `lat-core grep`, `lat-core stats` (hızlı `cloc`/`tokei` alternatifi).
- **TypeScript / Node.js Web Katmanı (`packages/ts-web`):** `htmlToCleanText`, `extractLinks`, `chunkTextForContext` (örtüşmeli RAG parçalayıcı).
- **Klasik CLI (`local_ai_tools.py`):** `inventory`, `compare`, `run`, `ask`, `search`, `csv-check`, `eval`.
