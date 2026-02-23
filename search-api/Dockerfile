ARG PYTHON_IMAGE=python:3.11.11-slim-bookworm
FROM ${PYTHON_IMAGE}

# Runtime environment
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TOKENIZERS_PARALLELISM=false \
    HF_HOME=/root/.cache/huggingface

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY requirements.txt /app/requirements.txt
RUN python -m pip install --upgrade pip && \
    pip install -r /app/requirements.txt

# Preload semantic model during image build to reduce cold-start time.
ARG SEMANTIC_MODEL_NAME=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${SEMANTIC_MODEL_NAME}', trust_remote_code=True)"

# Application code
COPY src/ /app/src/

# Static assets and resources
COPY assets/ /app/assets/
COPY resources/ /app/resources/

# Python path
ENV PYTHONPATH=/app/src

# Service port
EXPOSE 8002

# Application entrypoint
CMD ["uvicorn", "search.main:app", "--host", "0.0.0.0", "--port", "8002", "--log-level", "info"]
