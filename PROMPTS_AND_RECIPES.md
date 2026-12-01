# Local Agent Recipes & Prompts Catalog · Yerel Ajan Tarifleri ve İstem Kataloğu

[English](#english) · [Türkçe](#türkçe)

---

## English

Ready-to-run workflows designed for **7B–32B local models**. Each recipe chains 2–4 bounded tools so smaller models stay accurate without overflowing their context window.

### 1. Local Code Reviewer (PR / Diff Audit)
**Tools used:** `git_status` → `git_diff` → `symbol_refs` → `todo_scan`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "Inspect git_status and git_diff, check references of modified symbols with symbol_refs, and write a concise Turkish/English review."
```

### 2. Offline Documentation Assistant (Context7-Style)
**Tools used:** `local_docs_index` → `markdown_toc` → `doc_read`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "Use local_docs_index to find how MCP and Ollama tools work in this repo, then summarize the quick start in 5 bullets."
```

### 3. Local Data & SQLite Analyst
**Tools used:** `csv_profile` → `json_query` → `sqlite_query` → `safe_calc`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "Profile examples/records.csv with csv_profile, check missing values, and compute completeness percentage using safe_calc."
```

### 4. Log Debugger & Health Inspector
**Tools used:** `port_check` → `log_tail` → `env_check` → `deps_inspect`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "Check local LLM ports with port_check, inspect project dependencies with deps_inspect, and report readiness."
```

### 5. Long-Running Memory & Task Planner
**Tools used:** `think_step` → `task_board` → `memory_save` → `memory_search`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "Record a 3-step plan using think_step, add the tasks to task_board, and save the main goal in memory_save."
```

---

## Türkçe

**7B–32B boyutundaki yerel modeller** için özel olarak tasarlanmış, bağlam penceresini taşırmadan 2–4 aracı zincirleyen hazır ajan tarifleri:

### 1. Yerel Kod İnceleme Ajanı (PR / Diff Denetimi)
**Kullanılan araçlar:** `git_status` → `git_diff` → `symbol_refs` → `todo_scan`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "git_status ve git_diff ile değişiklikleri incele, değişen sembollerin referanslarını symbol_refs ile kontrol et ve kısa bir inceleme özeti yaz."
```

### 2. Çevrimdışı Doküman Asistanı (Context7 Tarzı)
**Kullanılan araçlar:** `local_docs_index` → `markdown_toc` → `doc_read`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "local_docs_index ile bu repodaki MCP ve Ollama araçlarını bul ve hızlı başlangıç adımlarını 5 maddede özetle."
```

### 3. Yerel Veri & SQLite Analisti
**Kullanılan araçlar:** `csv_profile` → `json_query` → `sqlite_query` → `safe_calc`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "examples/records.csv dosyasını csv_profile ile incele, boş alanları bul ve doluluk oranını safe_calc ile hesapla."
```

### 4. Log Hata Ayıklayıcı & Sistem Sağlık Kontrolü
**Kullanılan araçlar:** `port_check` → `log_tail` → `env_check` → `deps_inspect`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "port_check ile açık yerel AI sunucularını kontrol et, deps_inspect ile bağımlılıkları özetle."
```

### 5. Kalıcı Hafıza ve Görev Planlayıcı
**Kullanılan araçlar:** `think_step` → `task_board` → `memory_save` → `memory_search`
```sh
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b \
  --prompt "think_step ile 3 adımlı plan çıkar, görevleri task_board'a ekle ve ana hedefi memory_save ile kaydet."
```
