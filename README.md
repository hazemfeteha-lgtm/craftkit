# craftkit 🛠️

**أداة مفتوحة المصدر بتعمل كل حاجة (تقريبًا)** — مجموعة أوامر CLI صغيرة وسريعة ليومياتك، بدون أي مكتبات خارجية، تعمل على Python 3.9+ (Windows / macOS / Linux).

**An open-source Swiss Army knife CLI** for everyday file & text work. Zero dependencies, single file, MIT licensed.

## الاستخدام السريع / Quick start

```bash
python craftkit.py --help
python craftkit.py hash --text "hello"          # SHA-256 لأي نص أو ملف
python craftkit.py dedupe ./Downloads           # لاقي الملفات المكررة
python craftkit.py convert csv2json data.csv data.json
python craftkit.py convert json2csv data.json data.csv
python craftkit.py rename ./photos --template "img-{n:03d}{ext}" --dry-run
python craftkit.py passgen --length 24 --symbols
python craftkit.py encode encode "مرحبا" --codec base64
python craftkit.py json - --compact
python craftkit.py tree . --depth 2
python craftkit.py stats README.md
python craftkit.py serve . --port 8000
```

## الأوامر / Commands

| Command | What it does |
| --- | --- |
| `hash` | SHA-256 / MD5 / any hashlib algorithm for a file or string |
| `dedupe` | Recursively finds duplicate files by size + SHA-256 |
| `convert` | CSV ↔ JSON (array of objects) |
| `rename` | Batch rename with `{n}`, `{name}`, `{ext}`, regex, and `--dry-run` |
| `passgen` | Cryptographically strong random passwords |
| `encode` | Base64 or URL encode/decode (UTF-8 safe) |
| `json` | Pretty-print, compact, or sort JSON from a file or stdin |
| `tree` | Directory tree with optional depth, hidden files and summary |
| `stats` | Bytes, chars, lines and words count |
| `serve` | Instant local static HTTP server |

## الاختبارات / Tests

```bash
python -m unittest discover -s tests -v
```

التشغيل التلقائي للاختبارات مُعدّ عبر GitHub Actions على Python 3.10–3.12.

## الترخيص / License

MIT — استخدمه، عدّله، انشره، مفيش شروط مزعجة. انظر [LICENSE](LICENSE).
