"""CPU OCR pre-processor for the RAG ingest flow.

Public surface:
    process(input_path, output_path, ...) -> ProcessResult
    has_text_layer(path, ...) -> bool
"""
from .core import (
    DEFAULT_IMAGE_TIMEOUT_SECONDS,
    DEFAULT_JOBS,
    DEFAULT_LANGUAGE,
    DEFAULT_MIN_CHARS,
    ProcessResult,
    extract_image_text,
    has_text_layer,
    process,
)

__all__ = [
    "process",
    "has_text_layer",
    "ProcessResult",
    "extract_image_text",
    "DEFAULT_LANGUAGE",
    "DEFAULT_JOBS",
    "DEFAULT_IMAGE_TIMEOUT_SECONDS",
    "DEFAULT_MIN_CHARS",
]
__version__ = "0.2.0"
