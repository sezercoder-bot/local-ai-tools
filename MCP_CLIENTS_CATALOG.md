# MCP Clients & Local Runners Catalog · MCP İstemcileri ve Yerel Çalıştırıcılar Kataloğu

[English](#english) · [Türkçe](#türkçe)

---

## English

Connect all **35 MCP tools** in `packages/py-tools/mcp_server.py` to your favorite local or desktop AI client — **zero pip installs required**.

| Client / Harness | Transport | Best Paired With | Setup Difficulty |
| --- | --- | --- | --- |
| **LM Studio** | MCP stdio | Qwen2.5-Coder, Llama 3.1/3.3, Gemma | 1 minute |
| **Claude Desktop** | MCP stdio | Claude + local workspace tools | 1 minute |
| **Cursor / Windsurf** | Project `.cursor/mcp.json` | IDE coding loop | 1 minute |
| **Cline / Roo Code** | VS Code MCP config | Ollama / LM Studio / OpenRouter | 1 minute |
| **Antigravity / Codex** | MCP stdio config | Multi-step local agent workflows | 1 minute |
| **Ollama (Direct CLI)** | Built-in `agent_runner.py` | Any tool-capable Ollama model | Instant |
| **llama.cpp / vLLM** | Built-in `agent_runner.py --backend openai` | Local GGUF / GPU serving | Instant |

### Copy-Paste MCP Configuration (`mcp.json`)

Works in **LM Studio**, **Cursor** (`.cursor/mcp.json`), **Claude Desktop**, **Cline**, and **Antigravity**:

```json
{
  "mcpServers": {
    "local-ai-tools": {
      "command": "python3",
      "args": [
        "/ABSOLUTE/PATH/TO/local-ai-tools/packages/py-tools/mcp_server.py",
        "--root",
        "/ABSOLUTE/PATH/TO/YOUR/PROJECT"
      ],
      "env": {
        "LAT_MEMORY_DB": ".local-ai-memory.sqlite"
      }
    }
  }
}
```

### Direct Local Model Commands (No MCP Client Needed)

```sh
# 1. Check which local AI servers are running on your machine (Ollama 11434, llama.cpp 8080, LM Studio 1234, vLLM 8000)
python3 packages/py-tools/agent_runner.py --call-tool port_check --args '{}'

# 2. Run with Ollama
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b --prompt "Map this repository and list any TODOs."

# 3. Run with LM Studio (default port 1234)
python3 packages/py-tools/agent_runner.py --backend openai --host http://127.0.0.1:1234 --model local-model --prompt "Profile examples/records.csv."

# 4. Run with llama-server (default port 8080)
python3 packages/py-tools/agent_runner.py --backend openai --host http://127.0.0.1:8080 --model local-coder --prompt "Check git_log and summarize recent changes."
```

---

## Türkçe

`packages/py-tools/mcp_server.py` içindeki **35 MCP aracının tamamını** hiçbir ek paket kurmadan (`pip install` yok) sevdiğin yerel veya masaüstü AI istemcisine bağlayabilirsin.

| İstemci / Ortam | Bağlantı | Önerilen Kullanım | Kurulum |
| --- | --- | --- | --- |
| **LM Studio** | MCP stdio | Qwen2.5-Coder, Llama 3.1/3.3, Gemma | 1 dakika |
| **Claude Desktop** | MCP stdio | Yerel proje araçlarıyla hibrit kullanım | 1 dakika |
| **Cursor / Windsurf** | Proje `.cursor/mcp.json` | IDE içinde yerel araçlar | 1 dakika |
| **Cline / Roo Code** | VS Code MCP ayarı | Ollama / LM Studio ile kodlama | 1 dakika |
| **Antigravity / Codex** | MCP stdio yapılandırması | Çok adımlı yerel ajan iş akışları | 1 dakika |
| **Ollama (Doğrudan CLI)** | Yerleşik `agent_runner.py` | Tool calling destekleyen her Ollama modeli | Anında |
| **llama.cpp / vLLM** | `agent_runner.py --backend openai` | Yerel GGUF / GPU sunucusu | Anında |

### Kopyala-Yapıştır MCP Ayarı (`mcp.json`)

**LM Studio**, **Cursor** (`.cursor/mcp.json`), **Claude Desktop**, **Cline** ve **Antigravity** için:

```json
{
  "mcpServers": {
    "local-ai-tools": {
      "command": "python3",
      "args": [
        "/TAM/YOL/local-ai-tools/packages/py-tools/mcp_server.py",
        "--root",
        "/TAM/YOL/PROJENIZ"
      ],
      "env": {
        "LAT_MEMORY_DB": ".local-ai-memory.sqlite"
      }
    }
  }
}
```

### MCP İstemcisi Olmadan Doğrudan Yerel Model Komutları

```sh
# 1. Makinede hangi yerel AI sunucularının açık olduğunu gör (Ollama 11434, llama.cpp 8080, LM Studio 1234, vLLM 8000)
python3 packages/py-tools/agent_runner.py --call-tool port_check --args '{}'

# 2. Ollama ile çalıştır
python3 packages/py-tools/agent_runner.py --backend ollama --model qwen2.5-coder:7b --prompt "Bu repoyu tara ve varsa TODO notlarını listele."

# 3. LM Studio ile çalıştır (varsayılan port 1234)
python3 packages/py-tools/agent_runner.py --backend openai --host http://127.0.0.1:1234 --model local-model --prompt "examples/records.csv dosyasını profille."
```
