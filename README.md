# Local AI Tools

[English](#english) · [Türkçe](#türkçe)

## English

A hybrid (**Python + Go + TypeScript**) toolkit for local AI models — combining zero-dependency CLI utilities with **local-model-friendly agent tools** exposed over both **MCP (Model Context Protocol)** and **Ollama / OpenAI-compatible tool calling**.

[Tools and model catalog](CATALOG.md) lists upstream runtimes, licenses, and model recipes.

### Hybrid Architecture

```text
local-ai-tools/
├── local_ai_tools.py        # Classic standalone CLI (inventory, compare, run, ask, search, csv-check, eval)
├── packages/
│   ├── py-tools/            # Python: Local-friendly tool core + MCP stdio server + Ollama/OpenAI agent runner
│   ├── go-core/             # Go: Fast zero-dependency repo/filesystem CLI (`lat-core`)
│   └── ts-web/              # TypeScript/Node.js: Lightweight web text cleaner (base for browser automation & Web UI)
└── shared/
    ├── tool-contract.md     # Shared local-model tool design rules (bounded output, flat schemas, actionable hints)
    └── mcp-config.example.json
```

### Local-Model Agent Tools (`packages/py-tools`)

Designed specifically for 7B–32B local models with flat parameters, automatic context-safe pagination, and actionable error hints:

| Tool | Popular Alternative | Purpose |
| --- | --- | --- |
| `repo_tree` | Claude Code / Cursor explorer | Bounded project tree (ignores `.git`, `node_modules`, `__pycache__`) |
| `code_search` | IDE / ripgrep search | Case-insensitive text/symbol search with file paths and line numbers |
| `doc_read` | Context-safe file reader | Paginated, line-numbered UTF-8 file reading scoped to the workspace root |
| `web_read` | Jina Reader / Perplexity fetch | Fetches HTTP(S) pages, strips scripts/styles/nav, and returns paginated plain text |
| `memory_save` / `memory_search` | Local long-term memory | Zero-setup SQLite note storage and keyword recall |

#### Run as an MCP Server (LM Studio, Open WebUI, Cline, Claude Desktop, Antigravity)

```sh
python3 packages/py-tools/mcp_server.py --root .
```

See [shared/mcp-config.example.json](shared/mcp-config.example.json) for a ready-to-paste client configuration.

#### Run Directly with Ollama or llama.cpp Tool Calling

```sh
# Inspect available tools (no model required)
python3 packages/py-tools/agent_runner.py --list-tools

# Test a single tool directly
python3 packages/py-tools/agent_runner.py --call-tool repo_tree --args '{"max_depth": 2}'

# Run a multi-step tool-calling loop with Ollama
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b --prompt "Inspect this repo and summarize what it does."

# Or against an OpenAI-compatible server (llama.cpp / LM Studio / vLLM)
python3 packages/py-tools/agent_runner.py --backend openai --host http://127.0.0.1:8080 --model local-coder --prompt "Find where eval cases are loaded."
```

#### Go Fast Core & Node/TS Web Layer

```sh
# Go fast filesystem scanner
cd packages/go-core && go run ./cmd/lat-core tree --root ../.. --max-depth 2

# Node/TS web extractor tests
cd packages/ts-web && npm test
```

### Classic CLI Commands (`local_ai_tools.py`)

| Command | Result |
| --- | --- |
| `inventory` | Markdown table of installed model tags, sizes, and quantization levels |
| `compare` | Two answers to the same prompt, with first visible text and total time |
| `run` | A Markdown report from a file with one prompt per non-empty line |
| `ask` | One answer from Ollama or llama.cpp |
| `search` | Ranked passages with source files and line numbers, using built-in word matching or an embedding backend |
| `csv-check` | Offline CSV audit with source line numbers |
| `eval` | Run explicit exact or substring checks against one Ollama model |

#### Quick start

Use Python 3.10 or later. Start Ollama if it is stopped, then run `inventory` to see the tags available on your machine. Substitute two of those tags for `MODEL_A` and `MODEL_B` below.

```sh
python3 local_ai_tools.py inventory
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Explain a Python dictionary in one sentence."
python3 local_ai_tools.py run MODEL_A prompts.txt --output runs.md
python3 local_ai_tools.py ask MODEL_A --prompt "What is a Python dictionary?"
python3 local_ai_tools.py search README.md --query "local server" --limit 3
python3 local_ai_tools.py csv-check examples/records.csv --required email --key id --date joined_at
python3 local_ai_tools.py eval MODEL_A examples/eval.jsonl --output evaluation.md
```

For a different server, put `--host http://127.0.0.1:11435` before the command. Add `--output report.md` to any command to save the report. Both check commands exit with `0` if clean, `3` if the report contains findings or failed cases, `1` if processing fails, and `2` on invalid arguments.

---

## Türkçe

Yerel yapay zeka modelleri için **hibrit (Python + Go + TypeScript)** araç seti. Sıfır bağımlılıklı klasik CLI araçlarını, hem **MCP (Model Context Protocol)** hem de **Ollama / OpenAI-uyumlu tool calling** üzerinden çalışan **yerel modellere uyarlanmış ajan araçlarıyla** birleştirir.

[Araç ve model kataloğunda](CATALOG.md) özgün kaynaklar, lisanslar ve başlangıç komutları bulunur.

### Hibrit Mimari

```text
local-ai-tools/
├── local_ai_tools.py        # Klasik tekil CLI (inventory, compare, run, ask, search, csv-check, eval)
├── packages/
│   ├── py-tools/            # Python: Yerel model dostu araç çekirdeği + MCP sunucusu + Ollama/OpenAI runner
│   ├── go-core/             # Go: Hızlı, sıfır bağımlılıklı dosya/dizin tarayıcı CLI (`lat-core`)
│   └── ts-web/              # TypeScript/Node.js: Hafif web metin temizleyici (tarayıcı otomasyonu ve Web UI temeli)
└── shared/
    ├── tool-contract.md     # 3 dil için ortak yerel model araç sözleşmesi (sınırlı çıktı, düz şema, yönlendirici hata)
    └── mcp-config.example.json
```

### Yerel Modellere Uyarlanmış Ajan Araçları (`packages/py-tools`)

7B–32B boyutundaki yerel modellerin bağlam penceresini taşırmadan güvenilir şekilde çağırabilmesi için sade şemalar, otomatik sayfalama ve yol gösterici hata mesajlarıyla tasarlandı:

| Araç | Popüler Alternatifi | Ne Yapar? |
| --- | --- | --- |
| `repo_tree` | Claude Code / Cursor gezgini | Proje dosya ağacını çıkarır (`.git`, `node_modules`, `__pycache__` hariç) |
| `code_search` | IDE / ripgrep araması | Kod ve metin dosyalarında dosya yolu + satır numaralı hızlı arama |
| `doc_read` | Güvenli dosya okuyucu | Çalışma klasörü içinde satır numaralı ve sayfalamalı UTF-8 dosya okuma |
| `web_read` | Jina Reader / Perplexity okuyucu | HTTP(S) sayfalarından script/style/menü gürültüsünü temizleyip sayfalamalı metin döner |
| `memory_save` / `memory_search` | Yerel uzun süreli hafıza | Kurulumsuz SQLite not kaydetme ve anahtar kelimeyle geri çağırma |

#### MCP Sunucusu Olarak Çalıştır (LM Studio, Open WebUI, Cline, Claude Desktop, Antigravity)

```sh
python3 packages/py-tools/mcp_server.py --root .
```

Hazır istemci yapılandırması için [shared/mcp-config.example.json](shared/mcp-config.example.json) dosyasına bakabilirsin.

#### Doğrudan Ollama veya llama.cpp Tool Calling ile Çalıştır

```sh
# Kayıtlı araçları gör (model gerektirmez)
python3 packages/py-tools/agent_runner.py --list-tools

# Tek bir aracı doğrudan terminalden dene
python3 packages/py-tools/agent_runner.py --call-tool repo_tree --args '{"max_depth": 2}'

# Ollama ile çok adımlı tool-calling çalıştır
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b --prompt "Bu repoyu incele ve ne yaptığını özetle."

# Veya OpenAI-uyumlu yerel sunucu (llama.cpp / LM Studio / vLLM) ile
python3 packages/py-tools/agent_runner.py --backend openai --host http://127.0.0.1:8080 --model local-coder --prompt "Eval senaryolarının nerede yüklendiğini bul."
```

#### Go Hızlı Çekirdek & Node/TS Web Katmanı

```sh
# Go hızlı dizin tarayıcı
cd packages/go-core && go run ./cmd/lat-core tree --root ../.. --max-depth 2

# Node/TS web temizleyici testleri
cd packages/ts-web && npm test
```

### Klasik CLI Komutları (`local_ai_tools.py`)

| Komut | Çıktı |
| --- | --- |
| `inventory` | Kurulu model etiketlerini, boyutlarını ve nicemleme düzeylerini gösteren Markdown tablosu |
| `compare` | Aynı isteme verilen iki yanıt, ilk görünür metne kadar geçen süre ve toplam süre |
| `run` | Her dolu satırında bir istem bulunan dosyadan üretilen Markdown raporu |
| `ask` | Ollama veya llama.cpp üzerinden tek isteme bir yanıt |
| `search` | Kelime eşleşmesine veya anlam benzerliğine göre sıralanmış metin parçaları, kaynak dosya ve satır numaraları |
| `csv-check` | CSV dosyasını çevrimdışı denetler ve bulguları kaynak satırıyla verir |
| `eval` | Ollama modelinin yanıtını tam veya kısmi metin eşleşmesiyle kontrol eder |

#### Hızlı başlangıç

Python 3.10 veya üzeri gerekir.

```sh
python3 local_ai_tools.py inventory
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Python sözlüğünü bir cümleyle açıkla."
python3 local_ai_tools.py run MODEL_A prompts.txt --output yanitlar.md
python3 local_ai_tools.py ask MODEL_A --prompt "Python sözlüğü nedir?"
python3 local_ai_tools.py search README.md --query "yerel sunucu" --limit 3
python3 local_ai_tools.py csv-check examples/records.csv --required email --key id --date joined_at
python3 local_ai_tools.py eval MODEL_A examples/eval.jsonl --output degerlendirme.md
```

Başka bir sunucu için `--host http://127.0.0.1:11435` seçeneğini komuttan önce yaz. Her komutta `--output rapor.md` ile Markdown çıktısını dosyaya kaydedebilirsin. İki denetim komutunda da çıkış kodu temiz sonuç için `0`, bulgu veya başarısız senaryo için `3`, işleme hatası için `1` ve geçersiz argüman için `2` olur.
