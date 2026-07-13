# CPU-only OCR pre-processor. No GPU. Build but DO NOT push from this machine.
FROM python:3.11-slim

# System packages:
#   tesseract-ocr, tesseract-ocr-eng  -> OCR engine + English language pack
#   ghostscript, qpdf                 -> ocrmypdf core dependencies
#   unpaper                           -> required for the optional --clean step
#   pngquant                          -> optional image optimization
#   poppler-utils                     -> pdffonts, the text-layer detection fallback
# To add languages, append e.g. tesseract-ocr-deu and pass --language eng+deu.
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        ghostscript \
        qpdf \
        unpaper \
        pngquant \
        poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY ocr_preprocessor ./ocr_preprocessor
COPY README.md pyproject.toml ./
COPY tests ./tests
RUN python -m compileall -q ocr_preprocessor \
    && python -m unittest discover -s tests -v \
    && rm -rf tests

# Run as a non-root CPU workload.
RUN useradd --create-home --uid 10001 appuser
USER appuser

# Default: start the stateless HTTP endpoint.
# To use the CLI instead, override the command, e.g.:
#   docker run --rm -v "$PWD:/data" ocr-preprocessor:dev \
#     python -m ocr_preprocessor.cli /data/in.pdf /data/out.pdf
EXPOSE 8000
CMD ["uvicorn", "ocr_preprocessor.server:app", "--host", "0.0.0.0", "--port", "8000"]
