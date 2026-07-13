# OCR Pre-processor (CPU)

A small, self-contained CPU service that gives **scanned / image-only PDFs a
searchable text layer before they reach the RAG blueprint ingestor** and can
return plain Tesseract text for embedded document images. The
blueprint ingest is now configured **text-only (0 GPU)** — it reads the PDF text
layer with PDFium and does not run the GPU detector/OCR NIMs. Scanned documents
have no text layer, so without this step they would ingest as empty. This
pre-processor fills that gap on CPU.

It is deliberately **decoupled**: it knows nothing about Exchange/SharePoint
connectors, queues, or object stores. It works on local file paths (or an
uploaded file over HTTP) and exposes a clean interface so a future connector
layer can call it however it ends up structured.

## Where it sits in the flow

```
connector (Exchange / SharePoint, future)
        |
        v
OCR pre-processor (this) ── scanned PDF? add text layer on CPU : pass through
        |
        v
NVIDIA RAG blueprint ingestor (text-only, pdfium, 0 GPU)
        |
        v
TEI embeddings (CPU)  ->  Elasticsearch (hybrid: BM25 sparse + dense, RRF)
```

## What it does (and does not) do

* **Born-digital PDFs** (already have a text layer) are detected and **passed
  through unchanged** — the operation is idempotent and adds no latency cost
  beyond a quick check.
* **Scanned / image-only PDFs** are OCR'd with Tesseract (via `ocrmypdf`); the
  output PDF carries an embedded text layer. `--skip-text` is used as a per-page
  safety net so any pages that already have text are never double-OCR'd.
* **Failures never drop a document**: if OCR errors out, the original file is
  passed through unchanged and the error is logged.
* **Caveat — recovers text, not tables.** This restores *scanned-document text*
  so it becomes searchable/embeddable. It does **not** reconstruct table
  structure; tables in scanned pages come through as flat OCR text. That
  trade-off is accepted by design (the blueprint's GPU table-structure NIM is
  off).

## Interface

Three ways to call the same `process()` core:

### 1. Importable Python function

```python
from ocr_preprocessor import process

result = process("in.pdf", "out.pdf", language="eng", jobs=8)
print(result.action)       # passthrough_has_text | ocr_applied | passthrough_on_error
print(result.ocr_applied)  # bool
```

Signature:

```python
process(input_path, output_path, *,
        language="eng", jobs=None, deskew=False, clean=False,
        force_ocr=False, min_chars=16) -> ProcessResult
```

### 2. CLI (one file in, one file out)

```bash
python -m ocr_preprocessor.cli in.pdf out.pdf --language eng --jobs 8
# prints a JSON line describing the action taken
```

### 3. HTTP endpoint (optional, stateless)

```bash
uvicorn ocr_preprocessor.server:app --host 0.0.0.0 --port 8000

curl -fsS -X POST http://localhost:8000/process \
     -F file=@in.pdf -F language=eng -o out.pdf
# response headers include X-OCR-Action and X-OCR-Applied

curl -fsS -X POST http://localhost:8000/extract-text \
     -F file=@page.png -F language=eng
# returns {"text":"..."}; used for image-only DOCX files

# GET /health -> {"status": "ok"}
```

## Configuration

Per-call arguments override these environment defaults:

| Env var         | Default | Meaning                                              |
|-----------------|---------|------------------------------------------------------|
| `OCR_LANGUAGE`  | `eng`   | Tesseract language(s), e.g. `eng` or `eng+deu`       |
| `OCR_JOBS`      | (unset) | OCR worker processes; unset = all CPUs               |
| `OCR_MIN_CHARS` | `16`    | Min extracted chars to treat a PDF as already-text   |
| `OCR_IMAGE_TIMEOUT_SECONDS` | `300` | Timeout for one image Tesseract process       |

`--deskew` and `--clean` are optional pre-OCR image steps (`--clean` needs
`unpaper`, included in the image). The node is many-core, so set `--jobs` /
`OCR_JOBS` (or run multiple containers) for throughput.

## Build & run later (not done here)

> Nothing below was executed on this machine — no Tesseract/ocrmypdf was
> installed and the image was not built or pushed. These are the steps for when
> you are ready.

```bash
# from ocr-preprocessor/
docker build -t ocr-preprocessor:dev .

# HTTP service:
docker run --rm -p 8000:8000 ocr-preprocessor:dev

# one-off CLI over a mounted directory:
docker run --rm -v "$PWD:/data" ocr-preprocessor:dev \
    python -m ocr_preprocessor.cli /data/in.pdf /data/out.pdf --jobs 8

# add a language pack: extend the Dockerfile apt line with tesseract-ocr-<lang>
```

Local (non-Docker) dev:

```bash
python -m pip install -e ".[server]"   # needs system tesseract/ghostscript present
ocr-preprocessor in.pdf out.pdf        # console-script entry point
```

## Layout

```
ocr-preprocessor/
├── README.md
├── Dockerfile
├── requirements.txt
├── pyproject.toml
├── .dockerignore
└── ocr_preprocessor/
    ├── __init__.py     # exports process(), has_text_layer(), ProcessResult
    ├── core.py         # detection + OCR + never-drop fallback
    ├── cli.py          # argparse wrapper around process()
    └── server.py       # optional FastAPI single-file-in/-out endpoint
```
