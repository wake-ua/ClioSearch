from pathlib import Path
import os

# =====================================================================
# CONFIGURACIÓN GENERAL DEL SERVICIO DE BÚSQUEDA
# =====================================================================
# Este archivo centraliza las rutas internas y la lectura de variables
# de entorno. No deben existir rutas hardcodeadas en otros módulos.
# =====================================================================

# ---------------------------------------------------------------------
# BASE PATHS DENTRO DEL CONTENEDOR
# ---------------------------------------------------------------------
# BASE_DIR = /app
BASE_DIR = Path(__file__).resolve().parents[2]

# Código fuente del servicio
# /app/src/search
SRC_DIR = BASE_DIR / "src" / "search"

# Assets estáticos (modelos, pickles, CSVs)
# /app/assets
ASSETS_DIR = BASE_DIR / "assets"

# Clasificador de queries
QUERY_CLASSIFIER_PATH = ASSETS_DIR / "query_classifier.pickle"

# Jerarquía territorial
#JERARQUIA_TERRITORIAL_PATH = ASSETS_DIR / "jerarquia_territorial.csv"

# Certificados TLS (si Qdrant usa HTTPS)
TLS_DIR = BASE_DIR / "resources" / "tls"
CACERT_PATH = TLS_DIR / "cacert.pem"

# Directorio de trabajo (si se generan archivos temporales)
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# =====================================================================
# LECTURA DE VARIABLES DE ENTORNO
# =====================================================================

def getenv_bool(name: str, default=False):
    """
    Lee variables booleanas desde el entorno.
    Acepta: 1, true, yes, y (case-insensitive).
    """
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "y")

# ---------------------------------------------------------------------
# CONFIGURACIÓN EXTERNA
# ---------------------------------------------------------------------

# Qdrant
QDRANT_URL = os.getenv("QDRANT_URL", "http://qdrant:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", "")

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# =====================================================================
# PARÁMETROS DEL MÓDULO GENERATIVO
# =====================================================================

# Modelo generativo (ej. gpt-4.1-nano)
GENERATIVE_MODEL_NAME = os.getenv("GENERATIVE_MODEL_NAME", "gpt-4.1-nano")

# Generación adicional cuando hay resultados
FLAG_ADICIONAL_GENERATIVO = getenv_bool("FLAG_ADICIONAL_GENERATIVO", default=False)

# Generación cuando no hay resultados
FLAG_NO_RESULTADOS_GENERATIVO = getenv_bool("FLAG_NO_RESULTADOS_GENERATIVO", default=False)

# Activar prompt E5 para embeddings (si aplica)
USE_E5_PROMPT = getenv_bool("USE_E5_PROMPT", default=False)

# Usar prompt explícito en la generación de embeddings
USAR_PROMPT_EMBEDDING = getenv_bool("USAR_PROMPT_EMBEDDING", default=False)

# Convertir modelo a float16
MODEL_TO_16 = getenv_bool("MODEL_TO_16", default=True)

# Desactivar caché Redis (si existe)
DESACTIVAR_CACHE_REDIS = getenv_bool("DESACTIVAR_CACHE_REDIS", default=True)

# =====================================================================
# PARÁMETROS DEL MÓDULO SEMÁNTICO
# =====================================================================

# Modelo de embeddings semánticos
SEMANTIC_MODEL_NAME = os.getenv(
    "SEMANTIC_MODEL_NAME",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)

# Pesos para ranking de resultados
SCORES_PESOS = {
    "title": float(os.getenv("SCORE_PESO_TITLE", 0.5)),
    "description": float(os.getenv("SCORE_PESO_DESCRIPTION", 0.5)),
    "header": float(os.getenv("SCORE_PESO_HEADER", 0.0)),
    "rows": float(os.getenv("SCORE_PESO_ROWS", 0.0)),
}

# Umbrales de similitud
UMBRAL_SIMILITUD = float(os.getenv("UMBRAL_SIMILITUD", 0.3))
UMBRAL_SIMILITUD_GENERATIVO = float(os.getenv("UMBRAL_SIMILITUD_GENERATIVO", 0.3))

# Límites de recuperación
TOP_N = int(os.getenv("TOP_N", 3000))
K_MAX = int(os.getenv("K_MAX", 3000))
