# Local AI Tools

[English](#english) · [Türkçe](#türkçe)

## English

Three small Python tools for experimenting with models on an Ollama server. The default server is local and the script uses the Python standard library.

| Command | Result |
| --- | --- |
| `inventory` | Markdown table of installed model tags, sizes, and quantization levels |
| `compare` | Two answers to the same prompt, with first visible text and total time |
| `run` | A Markdown report from a file with one prompt per non-empty line |

### Quick start

Use Python 3.10 or later. Start Ollama if it is stopped, then run `inventory` to see the tags available on your machine. Substitute two of those tags for `MODEL_A` and `MODEL_B` below. The single-model command uses the included `prompts.txt`.

```sh
python3 local_ai_tools.py inventory
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Explain a Python dictionary in one sentence."
python3 local_ai_tools.py run MODEL_A prompts.txt --output runs.md
```

For a different server, put `--host http://127.0.0.1:11435` before the command. Add `--output report.md` to any command to save the report. `compare` and `run` accept `--max-tokens` to cap generation.

Example comparison row with illustrative timings:

| Model | First visible text | Total time |
| --- | ---: | ---: |
| `example:latest` | 0.480 s | 1.260 s |

Timing starts when the request is sent. First visible text excludes thinking-only and whitespace-only fragments. Total time ends when Ollama reports completion. Model loading and cache state may affect both measurements. [Ollama generation API](https://docs.ollama.com/api/generate) · [Installed models API](https://docs.ollama.com/api/tags)

## Türkçe

Ollama sunucusundaki modelleri denemek için üç küçük Python aracı. Varsayılan bağlantı yereldir ve komutlar Python’un standart kütüphanesiyle çalışır.

| Komut | Çıktı |
| --- | --- |
| `inventory` | Kurulu model etiketlerini, boyutlarını ve nicemleme düzeylerini gösteren Markdown tablosu |
| `compare` | Aynı isteme verilen iki yanıt, ilk görünür metne kadar geçen süre ve toplam süre |
| `run` | Her dolu satırında bir istem bulunan dosyadan üretilen Markdown raporu |

### Hızlı başlangıç

Python 3.10 veya üzeri gerekir. Ollama kapalıysa aç, sonra makinede hangi etiketlerin bulunduğunu görmek için `inventory` komutunu çalıştır. Aşağıdaki `MODEL_A` ve `MODEL_B` yerine listeden iki etiket yaz. Tek model örneği depodaki `prompts.txt` dosyasını kullanır.

```sh
python3 local_ai_tools.py inventory
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Python sözlüğünü bir cümleyle açıkla."
python3 local_ai_tools.py run MODEL_A prompts.txt --output yanitlar.md
```

Başka bir sunucu için `--host http://127.0.0.1:11435` seçeneğini komuttan önce yaz. Her komutta `--output rapor.md` ile Markdown çıktısını dosyaya kaydedebilirsin. `compare` ve `run`, yanıt uzunluğunu sınırlamak için `--max-tokens` seçeneğini destekler.

Süre, istek gönderildiğinde başlar. İlk görünür metin hesabına yalnızca düşünme verisi veya boşluk içeren parçalar girmez. Toplam süre, Ollama işlemin bittiğini bildirdiğinde durur. Modelin yüklenmesi ve önbellek durumu her iki ölçümü de etkileyebilir.
