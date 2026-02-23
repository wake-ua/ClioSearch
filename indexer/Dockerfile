ARG PYTHON_IMAGE=python:3.11.11-slim-bookworm
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TOKENIZERS_PARALLELISM=false

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY requirements.txt /app/requirements.txt
RUN python -m pip install --upgrade pip \
 && pip install -r /app/requirements.txt

# Application code and resources
COPY src/ /app/src
COPY resources/ /app/resources

ENV PYTHONPATH=/app/src

# ------------------------------------------------------------
# Run indexers sequentially, then keep container alive
# ------------------------------------------------------------
CMD ["sh", "-c", "\
    echo '[INDEXER] Starting HELEADE indexer' && \
    python /app/src/dev/dev_index_heleade.py && \
    echo '[INDEXER] Starting vegDS indexer' && \
    python /app/src/dev/dev_index_vegDS.py && \
    echo '[INDEXER] Starting AgrospAI indexer' && \
    python /app/src/dev/dev_index_agrospai.py && \
    echo '[INDEXER] Starting datos.gob.es indexer' && \
    python /app/src/dev/dev_index_datosgob.py && \
    echo '[INDEXER] Indexing finished, container alive' && \
    tail -f /dev/null \
"]
