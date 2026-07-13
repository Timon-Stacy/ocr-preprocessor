"""Core OCR pre-processing logic.

Adds a searchable text layer to scanned / image-only PDFs on CPU (ocrmypdf ->
Tesseract) so a downstream *text-only* ingest pipeline can extract their text.
Born-digital PDFs that already carry a usable text layer are passed through
unchanged, so the operation is idempotent. Documents are never dropped: if OCR
fails, the original file is passed through and the failure is logged.

This module knows nothing about connectors, queues, or object stores. It works
on local file paths only, so any future caller can wrap it however it likes.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger("ocr_preprocessor")

# -- Configuration defaults (overridable per-call or via environment) ----------
DEFAULT_LANGUAGE = os.environ.get("OCR_LANGUAGE", "eng")
DEFAULT_MIN_CHARS = int(os.environ.get("OCR_MIN_CHARS", "16"))
DEFAULT_IMAGE_TIMEOUT_SECONDS = int(os.environ.get("OCR_IMAGE_TIMEOUT_SECONDS", "300"))


def _default_jobs() -> Optional[int]:
    """Read OCR_JOBS from the environment; None means 'let ocrmypdf decide'."""
    val = os.environ.get("OCR_JOBS")
    if not val or not val.strip():
        return None
    try:
        return int(val)
    except ValueError:
        log.warning("ignoring non-integer OCR_JOBS=%r", val)
        return None


DEFAULT_JOBS = _default_jobs()


def extract_image_text(
    input_path,
    *,
    language: str = DEFAULT_LANGUAGE,
    timeout_seconds: int = DEFAULT_IMAGE_TIMEOUT_SECONDS,
) -> str:
    """Run CPU Tesseract OCR for one image and return plain text."""
    result = subprocess.run(
        ["tesseract", os.fspath(input_path), "stdout", "-l", language],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=timeout_seconds,
    )
    return result.stdout.strip()


@dataclass
class ProcessResult:
    """Outcome of processing a single document."""

    input_path: str
    output_path: str
    action: str            # "passthrough_has_text" | "ocr_applied" | "passthrough_on_error"
    ocr_applied: bool
    error: Optional[str] = None


# -- Text-layer detection ------------------------------------------------------
def _has_text_layer_pymupdf(path: str, min_chars: int) -> bool:
    import fitz  # PyMuPDF; import name is "fitz"

    chars = 0
    with fitz.open(path) as doc:
        for page in doc:
            chars += len(page.get_text("text").strip())
            if chars >= min_chars:
                return True
    return False


def _has_text_layer_pdffonts(path: str) -> bool:
    """Fallback using poppler's `pdffonts`.

    A born-digital text PDF reports at least one embedded/used font. The command
    prints a 2-line header before any font rows, so >2 non-empty lines => fonts.
    """
    proc = subprocess.run(
        ["pdffonts", path], capture_output=True, text=True, check=True
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    return len(lines) > 2


def has_text_layer(path: str, min_chars: int = DEFAULT_MIN_CHARS) -> bool:
    """Return True if the PDF already has a usable text layer.

    Prefers PyMuPDF; falls back to ``pdffonts`` if PyMuPDF is unavailable. If
    neither can decide, returns False so the caller attempts OCR (ocrmypdf with
    ``skip_text`` still protects any pages that do contain text).
    """
    try:
        return _has_text_layer_pymupdf(path, min_chars)
    except ImportError:
        pass
    try:
        return _has_text_layer_pdffonts(path)
    except Exception as exc:  # host tooling may be missing
        log.warning("text-layer detection failed for %s (%s); will attempt OCR", path, exc)
        return False


# -- Main entry point ----------------------------------------------------------
def process(
    input_path,
    output_path,
    *,
    language: str = DEFAULT_LANGUAGE,
    jobs: Optional[int] = DEFAULT_JOBS,
    deskew: bool = False,
    clean: bool = False,
    force_ocr: bool = False,
    min_chars: int = DEFAULT_MIN_CHARS,
) -> ProcessResult:
    """OCR ``input_path`` into ``output_path`` when it lacks a text layer.

    Importable entry point. Always produces ``output_path`` (a document is never
    dropped):

    * born-digital PDF with text  -> copied through unchanged (idempotent)
    * scanned / image-only PDF    -> OCR'd, output carries an embedded text layer
    * OCR error                   -> original copied through, error recorded

    ``jobs`` sets ocrmypdf's worker-process count for CPU parallelism (None =
    all available CPUs). ``force_ocr`` rasterizes and re-OCRs even text pages.
    """
    input_path = os.fspath(input_path)
    output_path = os.fspath(output_path)

    out_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(out_dir, exist_ok=True)

    # 1) Fast path: already has text -> pass through unchanged (idempotent).
    if not force_ocr:
        try:
            if has_text_layer(input_path, min_chars=min_chars):
                shutil.copyfile(input_path, output_path)
                log.info("%s already has a text layer; passed through", input_path)
                return ProcessResult(input_path, output_path, "passthrough_has_text", False)
        except Exception as exc:  # detection must never be fatal
            log.warning("text-layer check errored for %s (%s); attempting OCR", input_path, exc)

    # 2) OCR path (CPU). skip_text is the per-page safety net against double-OCR.
    try:
        import ocrmypdf

        ocrmypdf.ocr(
            input_path,
            output_path,
            language=language,
            skip_text=not force_ocr,
            force_ocr=force_ocr,
            deskew=deskew,
            clean=clean,
            jobs=jobs,
            progress_bar=False,
        )
        log.info("OCR applied: %s -> %s", input_path, output_path)
        return ProcessResult(input_path, output_path, "ocr_applied", True)
    except Exception as exc:
        # 3) Never drop: pass the original through and record the failure.
        log.warning("OCR failed for %s (%s); passing original through", input_path, exc)
        try:
            shutil.copyfile(input_path, output_path)
        except Exception:
            log.error("could not copy original %s to %s after OCR failure", input_path, output_path)
            raise
        return ProcessResult(input_path, output_path, "passthrough_on_error", False, str(exc))
