# Local AI Tools

[![CI](https://github.com/sezercoder-bot/local-ai-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/sezercoder-bot/local-ai-tools/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[English](#english) · [Türkçe](#türkçe)

## English

A zero-dependency toolkit for local AI models built with **Python, Go, and TypeScript**. Run standalone CLI utilities and declarative **JSON DAG tool pipelines**, connect **40 Python agent tools** through **MCP v2** (`tools`, `resources`, `prompts`, live telemetry) or **Ollama / OpenAI-compatible tool calling**, accelerate scans/hashing/context packing with **Go `lat-core`**, or use the interactive **English and Turkish Web Playground v2** (with Pipeline Builder & Trace Viewer).

[Tools & Agent Catalog](TOOLS_CATALOG.md) · [MCP Clients Catalog](MCP_CLIENTS_CATALOG.md) · [Prompts & Recipes](PROMPTS_AND_RECIPES.md) · [Upstream Models & Runtimes](CATALOG.md)

### Try it without a model

From the repository root, use Python 3.10 or newer to check tool registration, read a file, or dry-run/execute a declarative multi-step DAG pipeline.

```sh
python3 packages/py-tools/agent_runner.py --profile coding --list-tools
python3 packages/py-tools/agent_runner.py --root . --profile coding --call-tool doc_read --args '{"path":"README.md","max_lines":8}'
python3 local_ai_tools.py pipeline examples/pipeline.json --dry-run
python3 local_ai_tools.py pipeline examples/pipeline.json
```

The first command lists the available tool schemas as JSON. The second returns `"ok": true` and the first eight lines of this README. The `pipeline` commands validate the DAG waves/conditions without side effects (`--dry-run`) and then execute the multi-step workflow with per-step latency traces. If the runner cannot find a file, check that you are in the cloned repository and that `--root` points to it.

- To connect an MCP client, start with the [example configuration](shared/mcp-config.example.json).
- To compare models on prompt quality and latency, use `compare` and `eval` below with the [reproducible model comparison cases](https://github.com/sezercoder-bot/ollama-models).
- To compare tool-calling behavior, use the runner’s `--bench` option with the same profile and workspace for each model.

### Hybrid Architecture

```text
local-ai-tools/
├── local_ai_tools.py        # Standalone CLI (inventory, compare, run, ask, search, csv-check, eval, pipeline)
├── examples/pipeline.json   # Declarative multi-step DAG pipeline example
├── packages/
│   ├── py-tools/            # Python: 40 local-friendly tools + DAG pipeline runner + MCP v2 server + telemetry
│   ├── go-core/             # Go: Fast zero-dependency CLI (`lat-core`: tree, grep, stats, hash-index, pack-context)
│   └── ts-web/              # TypeScript/Node.js: Web cleaner, RAG chunker, & EN/TR Playground v2 (Pipeline Builder + Trace Viewer)
└── shared/
    ├── tool-contract.md     # Shared local-model tool design rules (bounded output, flat schemas, actionable hints)
    └── mcp-config.example.json
```

### Local-Model Agent Tools (`packages/py-tools` — 40 Built-in Tools)

Designed for 7B–32B local models with flat parameters, paginated output, and actionable error messages. The [Tools & Agent Catalog](TOOLS_CATALOG.md) also covers the Pipeline Runner, MCP v2 resources/prompts/telemetry, Go, and TypeScript tools.

| Category | Included Tools |
| --- | --- |
| **Workspace & Code** | `repo_tree`, `code_search`, `doc_read`, `file_outline`, `file_patch`, `todo_scan` |
| **Dev Intelligence** | `local_docs_index` *(Context7)*, `symbol_refs` *(Serena)*, `repo_pack` *(Repomix)*, `deps_inspect`, `env_check` |
| **Remote AI Control** | `llm_health`, `llm_models`, `llm_running`, `llm_unload`, `llm_chat` + Token-Protected Remote Gateway (`make remote`) |
| **Git & PR Review** | `git_status`, `git_diff`, `git_log`, `git_blame_line` |
| **Web, API & Data** | `web_read`, `web_links`, `http_inspect`, `json_query`, `csv_profile`, `sqlite_query`, `json_schema_infer` |
| **Memory & Utilities** | `think_step` *(Sequential Thinking)*, `memory_save`, `memory_search`, `task_board`, `safe_calc`, `regex_test`, `text_diff`, `prompt_budget`, `time_now`, `log_tail`, `markdown_toc`, `hash_file`, `port_check` |

#### Declarative Multi-Step Tool Pipelines (DAG Runner)

Chain tools deterministically with JSON specs supporting `depends_on`, `{{steps.<id>.output.<field>}}` & `{{vars.<key>}}` interpolation, safe AST-evaluated `when` conditions, `--dry-run`, cycle/schema validation, and structured JSON execution traces with per-step latency:

```sh
python3 local_ai_tools.py pipeline examples/pipeline.json --dry-run
python3 local_ai_tools.py pipeline examples/pipeline.json --vars '{"target_doc": "README.md"}' --output trace.json
python3 packages/py-tools/agent_runner.py --root . --pipeline examples/pipeline.json
```

#### Run as an MCP v2 Server (LM Studio, Open WebUI, Cline, Claude Desktop, Antigravity)

Supports `tools/list`, `tools/call`, `resources/list`, `resources/read`, `resources/templates/list`, `prompts/list`, and `prompts/get`, plus live in-memory per-tool telemetry (`calls`, `avg_latency_ms`, `p95_latency_ms`, `error_rate`) exposed via the `lat://telemetry/metrics` MCP resource (and optional `--enable-telemetry-tool`):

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

#### Go Fast Core, Web Playground v2, Remote Control & Doctor (`Makefile`)

```sh
make doctor        # Inspect Python/Go/Node runtimes, open local AI ports, and ready commands
make test          # Run Python + Go (-race) + Node.js tests together
make build-go      # Compile Go lat-core binary (auto-accelerates repo_tree & code_search)
make playground    # Launch interactive EN/TR Web Playground v2 (Tools + Pipeline Builder + Trace Viewer) on http://127.0.0.1:4173
make remote        # Launch token-protected Remote Control Gateway on http://127.0.0.1:4174
make go-stats      # Fast Go repository line/file statistics
make pipeline      # Run the example declarative DAG pipeline (examples/pipeline.json)
```

New Go `lat-core` v2 subcommands:

```sh
cd packages/go-core && go run ./cmd/lat-core hash-index --root ../.. --workers 4 --algo sha256
cd packages/go-core && go run ./cmd/lat-core pack-context --root ../.. --budget 4096 --query "mcp telemetry"
```

Focused profiles (`--profile minimal|coding|data|remote|all`) keep tool schemas compact for 7B–8B local models, and `--bench` benchmarks any Ollama or OpenAI-compatible model on 5 standard tool-calling tasks:

```sh
python3 packages/py-tools/mcp_server.py --profile coding --root .
python3 packages/py-tools/agent_runner.py --bench --model qwen2.5-coder:7b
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
| `pipeline` | Validate (`--dry-run`) or execute a declarative JSON tool DAG pipeline and emit a structured latency trace |

#### Repeat a comparison

```sh
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Return only 6 times 7." --repeat 3 --warmup --max-tokens 64 --output timings.md
```

Replace the two tags with names from `inventory`. The command runs each model in its own block, discards one warm-up, and keeps three timed answers. The first-text median counts only runs with visible text. The fraction beside it shows how many runs qualified. Total time includes every measured run. Repeat counts range from 1 to 20.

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

Yerel yapay zeka modelleri için **sıfır bağımlılıklı, hibrit (Python + Go + TypeScript)** araç seti. Klasik CLI araçlarını ve bildirimsel **JSON DAG pipeline** çalıştırıcısını, hem **MCP v2** (`tools`, `resources`, `prompts`, canlı telemetri) hem de **Ollama / OpenAI-uyumlu tool calling** üzerinden çalışan **40 yerel model ajan aracıyla**, hızlı **Go `lat-core`** çekirdeğiyle ve **TR/EN Web Playground v2** (Pipeline Oluşturucu + İzleme Görüntüleyici) ile birleştirir.

[Araç ve Ajan Kataloğu](TOOLS_CATALOG.md) · [MCP İstemcileri Kataloğu](MCP_CLIENTS_CATALOG.md) · [Ajan Tarifleri ve İstemler](PROMPTS_AND_RECIPES.md) · [Model ve Çalışma Zamanı Kataloğu](CATALOG.md)

### Model indirmeden dene

Depo kökünde Python 3.10 veya üzeriyle araç listesini gör, bir dosyayı oku veya bildirimsel bir çok adımlı DAG pipeline'ı dry-run / gerçek çalıştırma ile dene.

```sh
python3 packages/py-tools/agent_runner.py --profile coding --list-tools
python3 packages/py-tools/agent_runner.py --root . --profile coding --call-tool doc_read --args '{"path":"README.md","max_lines":8}'
python3 local_ai_tools.py pipeline examples/pipeline.json --dry-run
python3 local_ai_tools.py pipeline examples/pipeline.json
```

İlk komut kullanılabilir araç şemalarını JSON olarak listeler. İkinci komut `"ok": true` ile bu README’nin ilk sekiz satırını döndürür. `pipeline` komutları ise önce yan etkisiz DAG dalga/şema doğrulaması (`--dry-run`) yapar, ardından adım bazlı gecikmeli yapısal izleme çıktısıyla iş akışını çalıştırır. Dosya bulunamazsa klonladığın depoda olduğunu ve `--root` seçeneğinin o dizini gösterdiğini kontrol et.

- Bir MCP istemcisini bağlamak için [örnek yapılandırmayla](shared/mcp-config.example.json) başla.
- Modelleri yanıt doğruluğu ve gecikme açısından karşılaştırmak için aşağıdaki `compare` ve `eval` komutlarını [model karşılaştırma senaryolarıyla](https://github.com/sezercoder-bot/ollama-models) kullan.
- Modelin araç çağırma başarısını ölçmek için her modelde aynı profil ve çalışma alanıyla `--bench` seçeneğini çalıştır.

### Hibrit Mimari

```text
local-ai-tools/
├── local_ai_tools.py        # Tekil CLI (inventory, compare, run, ask, search, csv-check, eval, pipeline)
├── examples/pipeline.json   # Bildirimsel çok adımlı DAG pipeline örneği
├── packages/
│   ├── py-tools/            # Python: 40 ajan aracı + DAG pipeline çalıştırıcı + MCP v2 sunucusu + telemetri
│   ├── go-core/             # Go: Hızlı, sıfır bağımlılıklı CLI (`lat-core`: tree, grep, stats, hash-index, pack-context)
│   └── ts-web/              # TypeScript/Node.js: Web temizleyici, RAG parçalayıcı & TR/EN Playground v2 (Pipeline + Trace)
└── shared/
    ├── tool-contract.md     # 3 dil için ortak yerel model araç sözleşmesi (sınırlı çıktı, düz şema, yönlendirici hata)
    └── mcp-config.example.json
```

### Yerel Modellere Uyarlanmış Ajan Araçları (`packages/py-tools` — 40 Hazır Araç)

7B–32B boyutundaki yerel modeller için sade parametreler, sayfalı çıktı ve yol gösterici hata mesajlarıyla tasarlandı. [Araç ve Ajan Kataloğu](TOOLS_CATALOG.md) Pipeline Çalıştırıcı, MCP v2 kaynak/istem/telemetri, Go ve TypeScript araçlarını da kapsar.

| Kategori | Dahil Edilen Araçlar |
| --- | --- |
| **Kod & Çalışma Alanı** | `repo_tree`, `code_search`, `doc_read`, `file_outline`, `file_patch`, `todo_scan` |
| **Geliştirici Zekâsı** | `local_docs_index` *(Context7)*, `symbol_refs` *(Serena)*, `repo_pack` *(Repomix)*, `deps_inspect`, `env_check` |
| **Uzaktan AI Kontrolü** | `llm_health`, `llm_models`, `llm_running`, `llm_unload`, `llm_chat` + Token Korumalı Uzaktan Kumanda (`make remote`) |
| **Git & İnceleme** | `git_status`, `git_diff`, `git_log`, `git_blame_line` |
| **Web, API & Veri** | `web_read`, `web_links`, `http_inspect`, `json_query`, `csv_profile`, `sqlite_query`, `json_schema_infer` |
| **Hafıza & Yardımcılar** | `think_step` *(Sequential Thinking)*, `memory_save`, `memory_search`, `task_board`, `safe_calc`, `regex_test`, `text_diff`, `prompt_budget`, `time_now`, `log_tail`, `markdown_toc`, `hash_file`, `port_check` |

#### Bildirimsel Çok Adımlı Araç Pipeline'ları (DAG Çalıştırıcı)

`depends_on`, `{{steps.<id>.output.<alan>}}` & `{{vars.<anahtar>}}` değişken yerleştirme, güvenli AST tabanlı `when` koşulları, `--dry-run`, döngü/şema doğrulaması ve adım bazlı gecikmeli yapısal JSON izleme raporlarıyla araçları zincirle:

```sh
python3 local_ai_tools.py pipeline examples/pipeline.json --dry-run
python3 local_ai_tools.py pipeline examples/pipeline.json --vars '{"target_doc": "README.md"}' --output trace.json
python3 packages/py-tools/agent_runner.py --root . --pipeline examples/pipeline.json
```

#### MCP v2 Sunucusu Olarak Çalıştır (LM Studio, Open WebUI, Cline, Claude Desktop, Antigravity)

`tools/list`, `tools/call` yanında `resources/list`, `resources/read`, `resources/templates/list`, `prompts/list` ve `prompts/get` yöntemlerini ve `lat://telemetry/metrics` MCP kaynağı (ve isteğe bağlı `--enable-telemetry-tool`) üzerinden araç başına canlı bellek içi telemetriyi (çağrı sayısı, ortalama/p95 gecikme, hata oranı) destekler:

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

#### Go Hızlı Çekirdek, Web Playground v2, Uzaktan Kontrol & Doktor (`Makefile`)

```sh
make doctor        # Python/Go/Node sürümleri, açık yerel AI portları ve hazır komutlar
make test          # Python + Go (-race) + Node.js testlerini tek komutla çalıştır
make build-go      # Go lat-core binary'sini derle (repo_tree ve code_search'ü otomatik hızlandırır)
make playground    # Etkileşimli TR/EN Web Playground v2 başlat (Araçlar + Pipeline Oluşturucu + İzleme) — http://127.0.0.1:4173
make remote        # Token korumalı Uzaktan Kontrol Ağ Geçidi başlat (http://127.0.0.1:4174)
make go-stats      # Go ile hızlı repo satır/dosya istatistikleri
make pipeline      # Örnek bildirimsel DAG pipeline'ı çalıştır (examples/pipeline.json)
```

Yeni Go `lat-core` v2 alt komutları:

```sh
cd packages/go-core && go run ./cmd/lat-core hash-index --root ../.. --workers 4 --algo sha256
cd packages/go-core && go run ./cmd/lat-core pack-context --root ../.. --budget 4096 --query "mcp telemetry"
```

7B–8B küçük modeller için odaklı araç profilleri (`--profile minimal|coding|data|remote|all`) ve 5 görevlik yerel model tool-calling benchmark'ı (`--bench`):

```sh
python3 packages/py-tools/mcp_server.py --profile coding --root .
python3 packages/py-tools/agent_runner.py --bench --model qwen2.5-coder:7b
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
| `pipeline` | Bildirimsel JSON araç DAG pipeline'ını doğrular (`--dry-run`) veya çalıştırıp adım bazlı gecikmeli izleme JSON'u üretir |

#### Karşılaştırmayı tekrarla

```sh
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "6 çarpı 7 kaçtır? Yalnızca sonucu yaz." --repeat 3 --warmup --max-tokens 64 --output sureler.md
```

Etiketleri `inventory` çıktısından seç. Komut, her modeli sırayla çalıştırır. İlk ısınma yanıtını atar ve ardından üç yanıtı süreleriyle kaydeder. İlk metin süresinin medyanı yalnızca görünür yanıt içeren ölçümlerden hesaplanır. Yanındaki kesir kaç ölçümün kullanıldığını gösterir. Toplam süre medyanı tüm ölçümleri kapsar. Tekrar sayısı 1 ile 20 arasında olabilir.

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

## Kayıtlı yanıtları karşılaştır / Replay an evaluation

~~~sh
python3 scripts/replay_eval.py examples/eval.jsonl examples/baseline.jsonl examples/candidate.jsonl
python3 -m unittest discover -s scripts -p test_replay_eval.py
~~~

Her yanıt satırına sorunun `id` ve metin olarak `answer` değerini yaz. İki koşu aynı puanı alsa bile değişen soruları görebilirsin. Örnek adayın tanım yanıtı iyileşir.

Offline comparison uses the same exact and contains rules as eval. Reports include case IDs and counts without answer text. Exit 3 flags missing coverage or a regression. An unchanged failure is listed separately. Malformed or unknown IDs fail with exit 2.
