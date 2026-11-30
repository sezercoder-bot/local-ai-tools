# Local AI Tools

[English](#english) · [Türkçe](#türkçe)

## English

Python tools for local text generation and searching your own files. Start with the standard-library commands and add an optional backend when you need it.

[Tools and model catalog](CATALOG.md) lists the original sources, licenses, and commands to get started.

| Command | Result |
| --- | --- |
| `inventory` | Markdown table of installed model tags, sizes, and quantization levels |
| `compare` | Two answers to the same prompt, with first visible text and total time |
| `run` | A Markdown report from a file with one prompt per non-empty line |
| `ask` | One answer from Ollama or llama.cpp |
| `search` | Ranked passages with source files and line numbers, using built-in word matching or an embedding backend |
| `csv-check` | Offline CSV audit with source line numbers |
| `eval` | Run explicit exact or substring checks against one Ollama model |

### Quick start

Use Python 3.10 or later. Start Ollama if it is stopped, then run `inventory` to see the tags available on your machine. Substitute two of those tags for `MODEL_A` and `MODEL_B` below. The single-model command uses the included `prompts.txt`.

```sh
python3 local_ai_tools.py inventory
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Explain a Python dictionary in one sentence."
python3 local_ai_tools.py run MODEL_A prompts.txt --output runs.md
python3 local_ai_tools.py ask MODEL_A --prompt "What is a Python dictionary?"
python3 local_ai_tools.py search README.md --query "local server" --limit 3
```

For a different server, put `--host http://127.0.0.1:11435` before the command. Add `--output report.md` to any command to save the report. `compare`, `run`, and `ask` accept `--max-tokens` to cap generation. `search` takes a UTF-8 `.md` or `.txt` file or a directory containing those files. Its default `lexical` mode runs without a model, server, or network connection.

Example comparison row with illustrative timings:

| Model | First visible text | Total time |
| --- | ---: | ---: |
| `example:latest` | 0.480 s | 1.260 s |

Timing starts when the request is sent. First visible text excludes thinking-only and whitespace-only fragments. Total time ends when Ollama reports completion. Model loading and cache state may affect both measurements. [Ollama generation API](https://docs.ollama.com/api/generate) · [Installed models API](https://docs.ollama.com/api/tags)

### Check data and prompts

```sh
python3 local_ai_tools.py csv-check examples/records.csv --required email --key id --date joined_at
python3 local_ai_tools.py eval MODEL_A examples/eval.jsonl --output evaluation.md
```

The [CSV sample](examples/records.csv) intentionally has three findings. Repeat `--key` for a composite key and use `--delimiter ';'` for semicolon-delimited files. Blank dates are allowed unless the date column is also required.

The [evaluation sample](examples/eval.jsonl) uses one JSON object per line. Supply `id`, `prompt`, and `expected`. Set `"match": "contains"` for a substring check. Matching is case-sensitive. Exact mode ignores surrounding whitespace in the answer. The report shows the expected and observed text, and evaluates the selected conditions rather than overall model quality.

Both check commands exit with `0` if clean, `3` if the report contains findings or failed cases, `1` if processing fails, and `2` on invalid arguments.

## Türkçe

Yerel modellerle metin üretmek ve kendi dosyalarında arama yapmak için Python araçları. Standart kütüphaneyle çalışan komutlarla başlayabilir, ihtiyaç duyduğunda başka bir altyapı ekleyebilirsin.

[Araç ve model kataloğunda](CATALOG.md) özgün kaynaklar, lisanslar ve başlangıç komutları var.

| Komut | Çıktı |
| --- | --- |
| `inventory` | Kurulu model etiketlerini, boyutlarını ve nicemleme düzeylerini gösteren Markdown tablosu |
| `compare` | Aynı isteme verilen iki yanıt, ilk görünür metne kadar geçen süre ve toplam süre |
| `run` | Her dolu satırında bir istem bulunan dosyadan üretilen Markdown raporu |
| `ask` | Ollama veya llama.cpp üzerinden tek isteme bir yanıt |
| `search` | Kelime eşleşmesine veya anlam benzerliğine göre sıralanmış metin parçaları, kaynak dosya ve satır numaraları |
| `csv-check` | CSV dosyasını çevrimdışı denetler ve bulguları kaynak satırıyla verir |
| `eval` | Ollama modelinin yanıtını tam veya kısmi metin eşleşmesiyle kontrol eder |

### Hızlı başlangıç

Python 3.10 veya üzeri gerekir. Ollama kapalıysa aç, sonra makinede hangi etiketlerin bulunduğunu görmek için `inventory` komutunu çalıştır. Aşağıdaki `MODEL_A` ve `MODEL_B` yerine listeden iki etiket yaz. Tek model örneği depodaki `prompts.txt` dosyasını kullanır.

```sh
python3 local_ai_tools.py inventory
python3 local_ai_tools.py compare MODEL_A MODEL_B --prompt "Python sözlüğünü bir cümleyle açıkla."
python3 local_ai_tools.py run MODEL_A prompts.txt --output yanitlar.md
python3 local_ai_tools.py ask MODEL_A --prompt "Python sözlüğü nedir?"
python3 local_ai_tools.py search README.md --query "yerel sunucu" --limit 3
```

Başka bir sunucu için `--host http://127.0.0.1:11435` seçeneğini komuttan önce yaz. Her komutta `--output rapor.md` ile Markdown çıktısını dosyaya kaydedebilirsin. `compare`, `run` ve `ask` yanıt uzunluğunu sınırlamak için `--max-tokens` seçeneğini destekler. `search` bir UTF-8 `.md` veya `.txt` dosyasını ya da bunları içeren bir klasörü alır. Varsayılan `lexical` seçeneği model, sunucu ve internet bağlantısı gerektirmez.

Süre, istek gönderildiğinde başlar. İlk görünür metin hesabına yalnızca düşünme verisi veya boşluk içeren parçalar girmez. Toplam süre, Ollama işlemin bittiğini bildirdiğinde durur. Modelin yüklenmesi ve önbellek durumu her iki ölçümü de etkileyebilir.

### Veriyi ve istemleri kontrol et

```sh
python3 local_ai_tools.py csv-check examples/records.csv --required email --key id --date joined_at
python3 local_ai_tools.py eval MODEL_A examples/eval.jsonl --output degerlendirme.md
```

[CSV örneği](examples/records.csv) denemek için bilerek üç sorun içerir. Birleşik anahtar için `--key` seçeneğini tekrarla. Noktalı virgülle ayrılmış dosyalarda `--delimiter ';'` kullan. Tarih alanındaki boş değer yalnızca sütun zorunluysa bulgu olur.

[Değerlendirme örneğinde](examples/eval.jsonl) her satır bir JSON nesnesi içerir. `id`, `prompt` ve `expected` alanlarını gir. Kısmi eşleşmede `"match": "contains"` kullan. Karşılaştırma büyük ve küçük harfe duyarlıdır. Tam eşleşmede yanıtın başındaki ve sonundaki boşluklar atılır. Rapor beklenen ve gözlenen metni birlikte gösterir.

İki denetim komutunda da çıkış kodu temiz sonuç için `0`, bulgu veya başarısız senaryo için `3`, işleme hatası için `1` ve geçersiz komut argümanı için `2` olur.
