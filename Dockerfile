FROM python:3.11-slim-bookworm
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && pip check
RUN apt-get update && apt-get install -y --no-install-recommends \
    antiword poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-vie stockfish libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY processing.lock .
RUN pip install --no-cache-dir -r processing.lock && pip check
COPY . .
USER 10001
CMD ["uvicorn", "senseiknowledge.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8091", "--no-access-log", "--no-proxy-headers"]
