FROM python:3.12-slim

WORKDIR /app

# Install system Tesseract OCR for scanned PDF pages
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

COPY rag-python/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY rag-python/app ./app
COPY rag-python/tests ./tests

ENV PYTHONUNBUFFERED=1
ENV RAG_DB_PATH=/app/data/rag_index.db
ENV SAMPLE_PDF_DIR=/app/data/sample_pdfs

EXPOSE 8000

CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
