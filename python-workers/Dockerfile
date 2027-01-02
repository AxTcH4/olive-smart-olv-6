# Workers Python d'OliveSmart (FastAPI) : détection des couronnes, changements, mode en direct.
# Construit par ifra/docker-compose.yaml (service workers) ; les modèles ONNX de models/ sont copiés dans l'image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    OLIVESMART_STORAGE_DIR=/data/storage
WORKDIR /app

# bibliothèques système absentes de l image slim : libgomp (onnxruntime, OpenCV), libexpat (rasterio)
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libexpat1 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN grep -v '^pytest' requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt

COPY app ./app
COPY models ./models

RUN useradd --create-home --uid 10001 worker && mkdir -p /data/storage && chown -R worker /data
USER worker

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
