FROM python:3.11-slim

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

# Ensure runtime directories exist
#RUN mkdir -p /app/data

# Application code and resources
COPY src/ /app/src
COPY resources/ /app/resources

ENV PYTHONPATH=/app/src

# Run indexer and keep container alive
CMD ["sh", "-c", "python -m dev.dev_complete_index && tail -f /dev/null"]
