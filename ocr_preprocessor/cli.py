"""Thin CLI wrapper: one file in, one file out.

    python -m ocr_preprocessor.cli input.pdf output.pdf [options]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from .core import (
    DEFAULT_JOBS,
    DEFAULT_LANGUAGE,
    DEFAULT_MIN_CHARS,
    process,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ocr-preprocessor",
        description=(
            "Add a text layer to scanned PDFs on CPU; pass born-digital PDFs "
            "through unchanged. Never drops a document."
        ),
    )
    p.add_argument("input", help="path to the input PDF")
    p.add_argument("output", help="path to write the processed PDF")
    p.add_argument(
        "-l", "--language", default=DEFAULT_LANGUAGE,
        help='Tesseract language(s), e.g. "eng" or "eng+deu" (default: %(default)s)',
    )
    p.add_argument(
        "-j", "--jobs", type=int, default=DEFAULT_JOBS,
        help="OCR worker processes for CPU parallelism (default: all CPUs)",
    )
    p.add_argument("--deskew", action="store_true", help="deskew pages before OCR")
    p.add_argument("--clean", action="store_true", help="clean pages before OCR (requires unpaper)")
    p.add_argument(
        "--force-ocr", action="store_true",
        help="OCR even if a text layer is present (rasterizes the page)",
    )
    p.add_argument(
        "--min-chars", type=int, default=DEFAULT_MIN_CHARS,
        help="min extracted chars to treat a PDF as already-text (default: %(default)s)",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="verbose logging")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    result = process(
        args.input,
        args.output,
        language=args.language,
        jobs=args.jobs,
        deskew=args.deskew,
        clean=args.clean,
        force_ocr=args.force_ocr,
        min_chars=args.min_chars,
    )
    print(json.dumps(result.__dict__))
    # Output is always produced (document never dropped), so exit 0.
    return 0


if __name__ == "__main__":
    sys.exit(main())
