# Local tools and models · Yerel araçlar ve modeller

[English](#english) · [Türkçe](#türkçe)

## English

These upstream projects supply the optional local runtimes. The CLI, Markdown reports, and lexical search are implemented in this repository. Upstream code, binaries, and model weights are obtained from the original publishers.

| Upstream tool | Code license | Integration in this repo |
| --- | --- | --- |
| [Ollama](https://github.com/ollama/ollama) | [MIT](https://github.com/ollama/ollama/blob/main/LICENSE) | `ask`, `compare`, `run`, `inventory`, and `search --backend ollama` |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | [MIT](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE) | `ask --backend llama.cpp` via its [local chat API](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) |
| [Sentence Transformers](https://github.com/huggingface/sentence-transformers) | [Apache-2.0](https://github.com/huggingface/sentence-transformers/blob/main/LICENSE) | `search --backend sentence-transformers` using [locally cached model files](https://sbert.net/docs/package_reference/sentence_transformer/model.html) |

| Example model and original publisher | Model license | Use |
| --- | --- | --- |
| [Qwen2.5-Coder-1.5B-Instruct GGUF · Qwen](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF) | Apache-2.0 | Text generation with llama.cpp, or use the [Ollama tag](https://ollama.com/library/qwen2.5-coder:1.5b-instruct) |
| [Nomic Embed Text v1.5 · Nomic AI](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5) | Apache-2.0 | Embedding search with the [Ollama tag](https://ollama.com/library/nomic-embed-text:v1.5) |
| [all-MiniLM-L6-v2 · Sentence Transformers](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Apache-2.0 | English embedding search with Sentence Transformers |

## Türkçe

Tablolardaki bağlantılar araçların kaynak deposuna, lisansına ve modelleri yayımlayan ekiplerin sayfalarına gider. Komut arayüzü, Markdown raporları ve kelime tabanlı arama bu depoda yazıldı. Dış araçların kodu, çalıştırılabilir dosyaları ve model ağırlıkları özgün yayıncılardan edinilir.

- **Ollama** metin üretimi ve gömme vektörleri için yerel sunucu sağlar. `nomic-embed-text:v1.5` ile dosyalarda anlam benzerliğine göre arayabilirsin.
- **llama.cpp** GGUF modeliyle yerel metin üretir. Aynı `ask` komutunda Ollama yerine kullanılabilir.
- **Sentence Transformers** yerel model klasöründen metin vektörü çıkarır. Örnekteki `all-MiniLM-L6-v2` İngilizce metin için seçildi.
- **Depodaki özgün seçenek** kelime sıklığına ve kelimenin belgelerde ne kadar yaygın olduğuna göre metin parçalarını sıralar. Dosyayı ve satır aralığını doğrudan gösterir.

## Quick recipes · Hızlı örnekler

### Built-in search · Model gerektirmeyen arama

```sh
python3 local_ai_tools.py search README.md --query "Ollama server" --limit 3
```

### Ollama

Run these commands with Ollama already started. The model downloads are explicit.

```sh
ollama pull qwen2.5-coder:1.5b-instruct
python3 local_ai_tools.py ask qwen2.5-coder:1.5b-instruct --prompt "Explain a Python list."

ollama pull nomic-embed-text:v1.5
python3 local_ai_tools.py search README.md --query "How do I save results?" --backend ollama --model nomic-embed-text:v1.5 --nomic-prefixes
```

### llama.cpp

Get `llama-server` from the [official releases](https://github.com/ggml-org/llama.cpp/releases). Start it in one terminal, then run `ask` in another. The server downloads the selected GGUF on its first run.

```sh
llama-server -hf Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF:Q4_K_M --alias local-coder --host 127.0.0.1 --port 8080
```

```sh
python3 local_ai_tools.py ask local-coder --backend llama.cpp --prompt "Explain a Python list."
```

### Sentence Transformers

The following POSIX shell example installs the optional dependency in a virtual environment and downloads the model files once. The search command then uses only the local copy.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install sentence-transformers huggingface_hub
hf download sentence-transformers/all-MiniLM-L6-v2 --local-dir models/all-MiniLM-L6-v2
python local_ai_tools.py search README.md --query "How do I save results?" --backend sentence-transformers --model models/all-MiniLM-L6-v2
```
