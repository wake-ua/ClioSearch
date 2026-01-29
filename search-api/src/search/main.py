import json
import time
import hashlib
import pandas as pd
import numpy as np
from io import StringIO
from typing import Optional, List
import math

# Servicios externos
from fastapi import FastAPI, Query, HTTPException, status, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.requests import Request

# Importación de componentes del buscador (estructura actual: src/search)
from search.search import SearchEngine
from search.logger import LoggerOpenSearch, LoggerBuscador
from search.db import DbEngine, QdrantAccessException
from search.generative import GenerativeEngine
from search.semantic import SemanticEngine
from search.config import (
    GENERATIVE_MODEL_NAME,
    SEMANTIC_MODEL_NAME,
    DESACTIVAR_CACHE_REDIS,
)

# =====================================================================
# Inicialización de FastAPI
# =====================================================================

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =====================================================================
# Inicialización de componentes
# =====================================================================

log = LoggerOpenSearch()
logbus = LoggerBuscador()
generative = GenerativeEngine(GENERATIVE_MODEL_NAME, logbus)
db = DbEngine()
semantic = SemanticEngine(SEMANTIC_MODEL_NAME, db, generative, logbus)
search = SearchEngine(db, generative, semantic, logbus)

# =====================================================================
# Control de errores de Qdrant
# =====================================================================

@app.exception_handler(QdrantAccessException)
async def qdrant_exception_handler(request: Request, exc: QdrantAccessException):
    print(f"[QDRANT ERROR] {exc}")
    return JSONResponse(
        status_code=exc.status_code or 502,
        content={"detail": str(exc)},
    )

# =====================================================================
# Endpoint principal: /search
# =====================================================================

@app.get("/search")
def search_api(
    request: Request,
    q: Optional[str] = Query(None),
    participant: Optional[List[str]] = Query(None),
    data_space: Optional[List[str]] = Query(None),
    title: Optional[str] = Query(None),
    issued_start: Optional[str] = Query(None),
    issued_end: Optional[str] = Query(None),
    modified_start: Optional[str] = Query(None),
    modified_end: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=1000),
    body: Optional[dict] = Body(None),
):
    client_ip = request.client.host
    start = time.time()

    if body:
        q = body.get("query") or body.get("q") or q
        participant = body.get("participant") or participant
        data_space = body.get("data_space") or data_space
        title = body.get("title") or title
        issued_start = body.get("issued_start") or issued_start
        issued_end = body.get("issued_end") or issued_end
        modified_start = body.get("modified_start") or modified_start
        modified_end = body.get("modified_end") or modified_end
        page = int(body.get("page", page))
        size = int(body.get("size", size))

    filters = {"must": []}

    if participant:
        filters["must"].append({"key": "participant", "match": {"any": participant}})
    if data_space:
        filters["must"].append({"key": "data_space", "match": {"any": data_space}})
    if title:
        filters["must"].append({"key": "title", "match": {"value": title}})
    if issued_start:
        filters["must"].append({"key": "issued", "range": {"gte": issued_start}})
    if issued_end:
        filters["must"].append({"key": "issued", "range": {"lte": issued_end}})
    if modified_start:
        filters["must"].append({"key": "modified", "range": {"gte": modified_start}})
    if modified_end:
        filters["must"].append({"key": "modified", "range": {"lte": modified_end}})

    if not filters["must"]:
        filters = None

    if not q:
        results = db.get_filtered_items(filters)
        total = len(results)

        start_idx = (page - 1) * size
        end_idx = start_idx + size

        r = {
            "type": "filters_only",
            "total": {"value": total},
            "hits": results[start_idx:end_idx],
        }
    else:
        r_search = search.search(q, filters=filters)
        results = r_search.get("hits", [])
        total = len(results)
        start_idx = (page - 1) * size
        end_idx = start_idx + size
        r = {
            "type": "with_query",
            "total": {"value": total},
            "hits": results[start_idx:end_idx],
        }

    r["pagination"] = {
        "page": page,
        "total_results": total,
        "total_pages": max(1, math.ceil(total / size)),
    }

    response_time = time.time() - start
    r["response_time"] = round(response_time, 3)
    log.save_log(q, response_time, client_ip)

    return r

# =====================================================================
# Endpoint: dataset completo
# =====================================================================

@app.get("/dataset/{dataset_uid}")
def read_dataset(dataset_uid: str):
    data = db.get_item(dataset_uid)
    if not data or not data["hits"]:
        raise HTTPException(status_code=404, detail="No encontrado")
    return data["hits"][0]["_source"]

# =====================================================================
# Endpoint: sugerencias generativas
# =====================================================================

@app.get("/dataset/{dataset_uid}/suggestions")
def get_suggestions(dataset_uid: str):
    resp = generative.get_suggestions(dataset_uid, db)

    if not resp or ("response" in resp and resp["response"] != "OK"):
        logbus.error(
            "Error durante la generación de sugerencias para dataset %s: %s",
            dataset_uid,
            resp,
        )
        raise HTTPException(
            status_code=404,
            detail=resp.get("response", "Error generando sugerencias"),
        )

    return resp

# =====================================================================
# Endpoint: muestra CSV
# =====================================================================

@app.get("/dataset/{dataset_uid}/sample")
def get_dataset_sample(dataset_uid: str):
    recursos = db.get_all_resources_by_dataset_uid("contenidos", dataset_uid)
    if not recursos:
        raise HTTPException(status_code=404, detail="No hay recursos CSV para este dataset")

    muestras = []

    for recurso in recursos:
        csv_text = recurso.get("text", "")
        resource_name = (
            recurso.get("resource_fileName")
            or recurso.get("resource_name")
            or "Recurso"
        )

        if not csv_text:
            continue

        try:
            df = pd.read_csv(
                StringIO(csv_text),
                engine="python",
                on_bad_lines="skip",
                encoding="utf-8",
            )
            muestra = df.head(10).replace({np.nan: None}).to_dict(orient="records")
        except Exception as e:
            muestra = f"Error leyendo CSV: {e}"

        muestras.append({
            "resource_name": resource_name,
            "sample": muestra,
        })

    if not muestras:
        raise HTTPException(status_code=404, detail="No se pudo obtener ninguna muestra")

    return {"response": muestras}

# =====================================================================
# Endpoint: similares por título
# =====================================================================

@app.get("/similar/{titulo}")
def read_item(titulo: str):
    return semantic.similar_items(titulo)

# =====================================================================
# Manejador global de excepciones
# =====================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import traceback
    print(f"[ERROR] Unhandled exception in {request.url}: {exc}")
    logbus.error("Error inesperado en endpoint: %s", exc)
    traceback.print_exc()
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal Server Error"},
    )
