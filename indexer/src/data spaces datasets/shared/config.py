from pathlib import Path
import os

# -------------------------------
# BASE PATHS INSIDE THE CONTAINER
# -------------------------------

# /app/
BASE_DIR = Path(__file__).resolve().parents[2]

# /app/src/
SRC_DIR = BASE_DIR / "src"

# /app/data/
# DATA_DIR = BASE_DIR / "data"
# METADATA_DIR = DATA_DIR / "metadata"
# SAMPLES_DIR = DATA_DIR / "samples"
# TMP_DIR = DATA_DIR / "tmp"      # Temporary CSVs or intermediate files

# Ensure data directories exist
# METADATA_DIR.mkdir(parents=True, exist_ok=True)
# SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
# TMP_DIR.mkdir(parents=True, exist_ok=True)

# /app/data/model_stats/
# MODEL_STATS_DIR = DATA_DIR / "model_stats"
# MODEL_STATS_DIR.mkdir(parents=True, exist_ok=True)

# /app/resources/
RESOURCES_DIR = BASE_DIR / "resources"
TLS_DIR = RESOURCES_DIR / "tls"

# Logs or debug output
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# -------------------------------
# EXTERNAL ENVIRONMENT VARIABLES
# -------------------------------

def getenv_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "y")

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", "")

FC_QUERY_URL = os.getenv(
    "FC_QUERY_URL",
    "http://host.docker.internal:39195/api/catalog/v1alpha/catalog/query",
)

FC_INCREMENTAL_LOOKBACK_MINUTES = 60


INDEX_DEBUG = getenv_bool("INDEX_DEBUG", default=False)
WRITE_SAMPLES = getenv_bool("WRITE_SAMPLES", default=False)

LIMIT = int(os.getenv("LIMIT", "10000"))
OFFSET = int(os.getenv("OFFSET", "0"))

# -------------------------------
# INTERNAL INDEXER CONSTANTS
# -------------------------------

DEFAULT_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_BATCH_SIZE = 4
DEFAULT_LINES_BATCH_SIZE = 4
DEFAULT_MAX_CONTENT_LINES = 25
