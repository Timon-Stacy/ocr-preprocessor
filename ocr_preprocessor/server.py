"""Minimal, optional HTTP endpoint: single file in -> single file out.

Stateless and queue-free on purpose, so future connectors can call it however
they end up structured. Run it with:

    uvicorn ocr_preprocessor.server:app --host 0.0.0.0 --port 8000

Endpoints:
    GET  /health   -> {"status": "ok"}
    POST /process  -> multipart upload "file"; returns the processed PDF.
                      Response headers: X-OCR-Action, X-OCR-Applied.
    POST /extract-text -> multipart image upload; returns OCR text as JSON.
"""
from __future__ import annotations

import os
import shutil
import tempfile

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from .core import DEFAULT_LANGUAGE, extract_image_text, process

app = FastAPI(title="OCR Pre-processor", version="0.2.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/process")
async def process_endpoint(
    file: UploadFile = File(...),
    language: str = Form(DEFAULT_LANGUAGE),
    deskew: bool = Form(False),
    clean: bool = Form(False),
    force_ocr: bool = Form(False),
):
    workdir = tempfile.mkdtemp(prefix="ocrpp_")
    name = os.path.basename(file.filename or "input.pdf")
    in_path = os.path.join(workdir, name)
    out_path = os.path.join(workdir, f"ocr_{name}")

    with open(in_path, "wb") as fh:
        shutil.copyfileobj(file.file, fh)

    result = await run_in_threadpool(
        process,
        in_path,
        out_path,
        language=language,
        deskew=deskew,
        clean=clean,
        force_ocr=force_ocr,
    )

    if not os.path.exists(out_path):
        shutil.rmtree(workdir, ignore_errors=True)
        return JSONResponse(
            status_code=500,
            content={"error": "processing produced no output", "detail": result.error},
        )

    # Stream the file back, then clean the temp dir once the response is sent.
    return FileResponse(
        out_path,
        media_type="application/pdf",
        filename=os.path.basename(out_path),
        headers={
            "X-OCR-Action": result.action,
            "X-OCR-Applied": str(result.ocr_applied).lower(),
        },
        background=BackgroundTask(shutil.rmtree, workdir, ignore_errors=True),
    )


@app.post("/extract-text")
async def extract_text_endpoint(
    file: UploadFile = File(...),
    language: str = Form(DEFAULT_LANGUAGE),
):
    workdir = tempfile.mkdtemp(prefix="ocrpp_image_")
    name = os.path.basename(file.filename or "input.png")
    in_path = os.path.join(workdir, name)

    try:
        with open(in_path, "wb") as fh:
            shutil.copyfileobj(file.file, fh)
        text = await run_in_threadpool(extract_image_text, in_path, language=language)
        return {"text": text}
    except Exception as exc:
        return JSONResponse(
            status_code=422,
            content={"error": "image OCR failed", "detail": type(exc).__name__},
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
