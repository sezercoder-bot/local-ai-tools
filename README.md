# Local AI Tools

[![CI](https://github.com/sezercoder-bot/local-ai-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/sezercoder-bot/local-ai-tools/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[English](#english) · [Türkçe](#türkçe)

## English

A toolkit for local AI models built with **Python, Go, and TypeScript**. Run standalone CLI utilities, connect **40 Python agent tools** through **MCP** or **Ollama / OpenAI-compatible tool calling**, or try the interactive **English and Turkish Web Playground**.

[Tools & Agent Catalog](TOOLS_CATALOG.md) · [MCP Clients Catalog](MCP_CLIENTS_CATALOG.md) · [Prompts & Recipes](PROMPTS_AND_RECIPES.md) · [Upstream Models & Runtimes](CATALOG.md)

### Try it without a model

From the repository root, use Python 3.10 or newer to check tool registration and read a file through the same runner used for model tool calls.

```sh
python3 packages/py-tools/agent_runner.py --profile coding --list-tools
python3 packages/py-tools/agent_runner.py --root . --profile coding --call-tool doc_read --args '{"path":"README.md","max_lines":8}'
```

The first command lists the available tool schemas as JSON. The second returns `"ok": true` and the first eight lines of this README. If the runner cannot find the file, check that you are in the cloned repository and that `--root` points to it.

- To connect an MCP client, start with the [example configuration](shared/mcp-config.example.json).
- To compare models on prompt quality and latency, use `compare` and `eval` below with the [reproducible model comparison cases](https://github.com/sezercoder-bot/ollama-models).
- To compare tool-calling behavior, use the runner’s `--bench` option with the same profile and workspace for each model.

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

### Local-Model Agent Tools (`packages/py-tools` — 40 Built-in Tools)

Designed for 7B–32B local models with flat parameters, paginated output, and actionable error messages. The [Tools & Agent Catalog](TOOLS_CATALOG.md) also covers the Go and TypeScript tools.

| Category | Included Tools |
| --- | --- |
| **Workspace & Code** | `repo_tree`, `code_search`, `doc_read`, `file_outline`, `file_patch`, `todo_scan` |
| **Dev Intelligence** | `local_docs_index` *(Context7)*, `symbol_refs` *(Serena)*, `repo_pack` *(Repomix)*, `deps_inspect`, `env_check` |
| **Remote AI Control** | `llm_health`, `llm_models`, `llm_running`, `llm_unload`, `llm_chat` + Token-Protected Remote Gateway (`make remote`) |
| **Git & PR Review** | `git_status`, `git_diff`, `git_log`, `git_blame_line` |
| **Web, API & Data** | `web_read`, `web_links`, `http_inspect`, `json_query`, `csv_profile`, `sqlite_query`, `json_schema_infer` |
| **Memory & Utilities** | `think_step` *(Sequential Thinking)*, `memory_save`, `memory_search`, `task_board`, `safe_calc`, `regex_test`, `text_diff`, `prompt_budget`, `time_now`, `log_tail`, `markdown_toc`, `hash_file`, `port_check` |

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

#### Go Fast Core, Web Playground, Remote Control & Doctor (`Makefile`)

```sh
make doctor        # Inspect Python/Go/Node runtimes, open local AI ports, and ready commands
make test          # Run Python + Go + Node.js tests together
make build-go      # Compile Go lat-core binary (auto-accelerates repo_tree & code_search)
make playground    # Launch interactive EN/TR Web Playground on http://127.0.0.1:4173
make remote        # Launch token-protected Remote Control Gateway on http://127.0.0.1:4174
make go-stats      # Fast Go repository line/file statistics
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

Yerel yapay zeka modelleri için **hibrit (Python + Go + TypeScript)** araç seti. Sıfır bağımlılıklı klasik CLI araçlarını, hem **MCP (Model Context Protocol)** hem de **Ollama / OpenAI-uyumlu tool calling** üzerinden çalışan **yerel modellere uyarlanmış ajan araçlarıyla** birleştirir.

[Araç ve Ajan Kataloğu](TOOLS_CATALOG.md) · [MCP İstemcileri Kataloğu](MCP_CLIENTS_CATALOG.md) · [Ajan Tarifleri ve İstemler](PROMPTS_AND_RECIPES.md) · [Model ve Çalışma Zamanı Kataloğu](CATALOG.md)

### Model indirmeden dene

Depo kökünde Python 3.10 veya üzeriyle araç listesini gör ve bir dosyayı modelin de kullanacağı komut satırı aracı üzerinden oku.

```sh
python3 packages/py-tools/agent_runner.py --profile coding --list-tools
python3 packages/py-tools/agent_runner.py --root . --profile coding --call-tool doc_read --args '{"path":"README.md","max_lines":8}'
```

İlk komut kullanılabilir araç şemalarını JSON olarak listeler. İkinci komut `"ok": true` ile bu README’nin ilk sekiz satırını döndürür. Dosya bulunamazsa klonladığın depoda olduğunu ve `--root` seçeneğinin o dizini gösterdiğini kontrol et.

- Bir MCP istemcisini bağlamak için [örnek yapılandırmayla](shared/mcp-config.example.json) başla.
- Modelleri yanıt doğruluğu ve gecikme açısından karşılaştırmak için aşağıdaki `compare` ve `eval` komutlarını [model karşılaştırma senaryolarıyla](https://github.com/sezercoder-bot/ollama-models) kullan.
- Modelin araç çağırma başarısını ölçmek için her modelde aynı profil ve çalışma alanıyla `--bench` seçeneğini çalıştır.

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

### Yerel Modellere Uyarlanmış Ajan Araçları (`packages/py-tools` — 40 Hazır Araç)

7B–32B boyutundaki yerel modeller için sade parametreler, sayfalı çıktı ve yol gösterici hata mesajlarıyla tasarlandı. [Araç ve Ajan Kataloğu](TOOLS_CATALOG.md) Go ve TypeScript araçlarını da kapsar.

| Kategori | Dahil Edilen Araçlar |
| --- | --- |
| **Kod & Çalışma Alanı** | `repo_tree`, `code_search`, `doc_read`, `file_outline`, `file_patch`, `todo_scan` |
| **Geliştirici Zekâsı** | `local_docs_index` *(Context7)*, `symbol_refs` *(Serena)*, `repo_pack` *(Repomix)*, `deps_inspect`, `env_check` |
| **Uzaktan AI Kontrolü** | `llm_health`, `llm_models`, `llm_running`, `llm_unload`, `llm_chat` + Token Korumalı Uzaktan Kumanda (`make remote`) |
| **Git & İnceleme** | `git_status`, `git_diff`, `git_log`, `git_blame_line` |
| **Web, API & Veri** | `web_read`, `web_links`, `http_inspect`, `json_query`, `csv_profile`, `sqlite_query`, `json_schema_infer` |
| **Hafıza & Yardımcılar** | `think_step` *(Sequential Thinking)*, `memory_save`, `memory_search`, `task_board`, `safe_calc`, `regex_test`, `text_diff`, `prompt_budget`, `time_now`, `log_tail`, `markdown_toc`, `hash_file`, `port_check` |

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

#### Go Hızlı Çekirdek, Web Playground, Uzaktan Kontrol & Doktor (`Makefile`)

```sh
make doctor        # Python/Go/Node sürümleri, açık yerel AI portları ve hazır komutlar
make test          # Python + Go + Node.js testlerini tek komutla çalıştır
make build-go      # Go lat-core binary'sini derle (repo_tree ve code_search'ü otomatik hızlandırır)
make playground    # Etkileşimli TR/EN Web Playground başlat (http://127.0.0.1:4173)
make remote        # Token korumalı Uzaktan Kontrol Ağ Geçidi başlat (http://127.0.0.1:4174)
make go-stats      # Go ile hızlı repo satır/dosya istatistikleri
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
