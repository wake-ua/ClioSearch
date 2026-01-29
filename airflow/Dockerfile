FROM apache/airflow:2.8.1-python3.11

USER root

# Instala dependencias del sistema si las necesitas
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

USER airflow

# Instala las dependencias Python que necesiten tus scripts
# Copia el requirements.txt de tu indexer o especifica las dependencias aquí
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
