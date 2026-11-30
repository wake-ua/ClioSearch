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
# Límites del pool HTTP cliente -> Qdrant (evita apertura descontrolada de sockets)
QDRANT_HTTP_POOL_CONNECTIONS = int(os.getenv("QDRANT_HTTP_POOL_CONNECTIONS", "16"))
QDRANT_HTTP_POOL_MAXSIZE = int(os.getenv("QDRANT_HTTP_POOL_MAXSIZE", "32"))

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# =====================================================================
# PARÁMETROS DEL MÓDULO GENERATIVO
# =====================================================================

# Modelo generativo (ej. gpt-4.1-nano)
GENERATIVE_MODEL_NAME = os.getenv("GENERATIVE_MODEL_NAME", "gpt-5-nano")
# Modelo de respaldo para fallback rápido
GENERATIVE_FALLBACK_MODEL_NAME = os.getenv("GENERATIVE_FALLBACK_MODEL_NAME", "gpt-5-nano")
# Esfuerzo de razonamiento para extracción de keywords: minimal|low|medium|high
GENERATIVE_REASONING_EFFORT = os.getenv("GENERATIVE_REASONING_EFFORT", "low")
# Timeout de peticiones generativas (segundos)
GENERATIVE_TIMEOUT_SECONDS = float(os.getenv("GENERATIVE_TIMEOUT_SECONDS", "8"))
# TTL caché de respuestas generativas (segundos)
GENERATIVE_CACHE_TTL_SECONDS = int(os.getenv("GENERATIVE_CACHE_TTL_SECONDS", "300"))

# Generación adicional cuando hay resultados
FLAG_ADICIONAL_GENERATIVO = getenv_bool("FLAG_ADICIONAL_GENERATIVO", default=False)

# Generación cuando no hay resultados
FLAG_NO_RESULTADOS_GENERATIVO = getenv_bool("FLAG_NO_RESULTADOS_GENERATIVO", default=False)

# Activar prompt E5 para embeddings (si aplica)
USE_E5_PROMPT = getenv_bool("USE_E5_PROMPT", default=False)

# Usar prompt de instrucción en el embedding de la QUERY (no en los documentos).
# harrier-oss-v1 está entrenado así: sin instrucción la calidad cae mucho
# (todas las similitudes se apelotonan en ~0.6 y el ranking es casi aleatorio).
USAR_PROMPT_EMBEDDING_DEFAULT = True
USAR_PROMPT_EMBEDDING = getenv_bool("USAR_PROMPT_EMBEDDING", default=USAR_PROMPT_EMBEDDING_DEFAULT)

# Instrucción para la query. Por defecto, la oficial "web_search_query" del modelo
# (en pruebas con el índice de CLIO dio mejor ranking que una instrucción propia).
QUERY_PROMPT = os.getenv(
    "QUERY_PROMPT",
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ",
)

# Convertir modelo a float16
MODEL_TO_16 = getenv_bool("MODEL_TO_16", default=True)

# Desactivar caché Redis (si existe)
DESACTIVAR_CACHE_REDIS = getenv_bool("DESACTIVAR_CACHE_REDIS", default=True)

# =====================================================================
# PARÁMETROS DEL MÓDULO SEMÁNTICO — DATASETS
# =====================================================================

# Modelo de embeddings semánticos
SEMANTIC_MODEL_NAME = os.getenv(
    "SEMANTIC_MODEL_NAME",
    "microsoft/harrier-oss-v1-0.6b"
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
# Corte final de score tras ranking (0 desactiva)
FINAL_SCORE_CUTOFF = float(os.getenv("FINAL_SCORE_CUTOFF", "0.35"))
# Máximo de resultados sobre los que aplicar reranker
RERANK_TOP_N = int(os.getenv("RERANK_TOP_N", "50"))
# Número mínimo de tokens relevantes para activar filtro léxico
MIN_QUERY_TOKENS_FOR_OVERLAP = int(os.getenv("MIN_QUERY_TOKENS_FOR_OVERLAP", "2"))
# Solapamiento mínimo de tokens query-documento para considerar relevante
MIN_QUERY_TERM_OVERLAP = int(os.getenv("MIN_QUERY_TERM_OVERLAP", "1"))
# Longitud mínima de token para filtro léxico
MIN_QUERY_TOKEN_LENGTH = int(os.getenv("MIN_QUERY_TOKEN_LENGTH", "3"))
# Filtro léxico híbrido: un hit sin palabras en común con la query se conserva si su
# score >= ratio * score del mejor hit (rescata coincidencias entre idiomas).
# 0 desactiva el rescate (filtro léxico puro). 0.95 calibrado con el índice de CLIO.
LEXICAL_BYPASS_SCORE_RATIO = float(os.getenv("LEXICAL_BYPASS_SCORE_RATIO", "0.95"))
# Número máximo de subconsultas generativas de intención a evaluar
INTENT_MAX_KEYWORDS = int(os.getenv("INTENT_MAX_KEYWORDS", "3"))

# Límites de recuperación
TOP_N = int(os.getenv("TOP_N", 3000))
K_MAX = int(os.getenv("K_MAX", 3000))

# =====================================================================
# PARÁMETROS DEL MÓDULO SEMÁNTICO — SOLUCIONES CRED
# Configuración independiente: textos más cortos y precisos,
# sin colecciones de cabeceras ni contenidos.
# =====================================================================

SCORES_PESOS_SOLUCIONES = {
    "title":       float(os.getenv("SCORE_PESO_TITLE_SOLUCIONES", 0.5)),
    "description": float(os.getenv("SCORE_PESO_DESCRIPTION_SOLUCIONES", 0.5)),
}

UMBRAL_SIMILITUD_SOLUCIONES = float(os.getenv("UMBRAL_SIMILITUD_SOLUCIONES", "0.35"))
UMBRAL_SIMILITUD_GENERATIVO_SOLUCIONES = float(os.getenv("UMBRAL_SIMILITUD_GENERATIVO_SOLUCIONES", "0.35"))
FINAL_SCORE_CUTOFF_SOLUCIONES = float(os.getenv("FINAL_SCORE_CUTOFF_SOLUCIONES", "0.35"))

TOP_N_SOLUCIONES = int(os.getenv("TOP_N_SOLUCIONES", "500"))
K_MAX_SOLUCIONES = int(os.getenv("K_MAX_SOLUCIONES", "500"))