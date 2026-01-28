FROM python:3.11-slim

# Runtime environment
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TOKENIZERS_PARALLELISM=false

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY requirements.txt /app/requirements.txt
RUN python -m pip install --upgrade pip && \
    pip install -r /app/requirements.txt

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
