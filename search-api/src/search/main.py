import json
import time
import hashlib
import uuid
import pandas as pd
import numpy as np
from io import StringIO
from typing import Optional, List
from collections import Counter
import math
from pydantic import BaseModel, Field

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
    GENERATIVE_FALLBACK_MODEL_NAME,
    GENERATIVE_REASONING_EFFORT,
    GENERATIVE_TIMEOUT_SECONDS,
    GENERATIVE_CACHE_TTL_SECONDS,
    SEMANTIC_MODEL_NAME,
    DESACTIVAR_CACHE_REDIS,
)
from search.mail import EmailSender, DSRegistration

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
generative = GenerativeEngine(
    GENERATIVE_MODEL_NAME,
    logbus,
    fallback_model_name=GENERATIVE_FALLBACK_MODEL_NAME,
    reasoning_effort=GENERATIVE_REASONING_EFFORT,
    timeout_seconds=GENERATIVE_TIMEOUT_SECONDS,
    cache_ttl_seconds=GENERATIVE_CACHE_TTL_SECONDS,
)
db = DbEngine()
semantic = SemanticEngine(SEMANTIC_MODEL_NAME, db, generative, logbus)
search = SearchEngine(db, generative, semantic, logbus)

@app.on_event("shutdown")
def shutdown_event():
    db.close()


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    request.state.request_id = request_id
    start = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        logbus.exception(
            "[HTTP] request_id=%s method=%s path=%s status=500 duration_ms=%s error=%s",
            request_id,
            request.method,
            request.url.path,
            duration_ms,
            exc,
        )
        raise

    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logbus.info(
        "[HTTP] request_id=%s method=%s path=%s status=%s duration_ms=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


class AssistantState(BaseModel):
    goal: str = ""
    include_terms: List[str] = Field(default_factory=list)
    exclude_terms: List[str] = Field(default_factory=list)
    selected_source: str = "all"
    selected_formats: List[str] = Field(default_factory=list)
    sort_by: str = "relevance"


class AssistantRefinePayload(BaseModel):
    instruction: str
    state: AssistantState
    available_sources: List[str] = Field(default_factory=list)
    available_formats: List[str] = Field(default_factory=list)

# =====================================================================
# Control de errores de Qdrant
# =====================================================================

@app.exception_handler(QdrantAccessException)
async def qdrant_exception_handler(request: Request, exc: QdrantAccessException):
    request_id = getattr(request.state, "request_id", "-")
    logbus.error(
        "[QDRANT ERROR] request_id=%s path=%s detail=%s",
        request_id,
        request.url.path,
        exc,
    )
    return JSONResponse(
        status_code=exc.status_code or 502,
        content={"detail": str(exc)},
    )


# =====================================================================
# Helper: cálculo de facetas desde la lista completa de resultados
# =====================================================================
def compute_facets(results: list) -> dict:
    """
    Calcula facet_counts al estilo Solr desde la lista completa de resultados
    (antes de paginar). Devuelve arrays planos [valor, count, valor, count, ...]
    ordenados de mayor a menor frecuencia.
    """
    participant_counts = Counter()
    data_space_counts = Counter()
    content_type_counts = Counter()
    keywords_counts = Counter()

    for item in results:
        if p := item.get("participant"):
            participant_counts[p] += 1

        if ds := item.get("data_space"):
            data_space_counts[ds] += 1

        if ct := item.get("content_type"):
            content_type_counts[ct] += 1

        for kw in item.get("keywords", []):
            if kw:
                keywords_counts[kw] += 1

    def to_solr_list(counter: Counter) -> list:
        """Convierte Counter a array plano [k, v, k, v, ...] ordenado por frecuencia."""
        result = []
        for k, v in counter.most_common():
            result.extend([k, v])
        return result

    return {
        "participant": to_solr_list(participant_counts),
        "data_space": to_solr_list(data_space_counts),
        "content_type": to_solr_list(content_type_counts),
        "keywords": to_solr_list(keywords_counts),
    }


# ── Nuevo: facetas para soluciones ────────────────────────────────────
def compute_facets_soluciones(results: list) -> dict:
    """
    Calcula facetas para soluciones CRED:
    sector, categoria, entidad, fuente.
    """
    sector_counts    = Counter()
    categoria_counts = Counter()
    entidad_counts   = Counter()
    fuente_counts    = Counter()

    for item in results:
        if v := item.get("sector"):
            sector_counts[v] += 1
        if v := item.get("categoria"):
            categoria_counts[v] += 1
        if v := item.get("entidad"):
            entidad_counts[v] += 1
        if v := item.get("fuente"):
            fuente_counts[v] += 1

    def to_solr_list(counter: Counter) -> list:
        result = []
        for k, v in counter.most_common():
            result.extend([k, v])
        return result

    return {
        "sector":    to_solr_list(sector_counts),
        "categoria": to_solr_list(categoria_counts),
        "entidad":   to_solr_list(entidad_counts),
        "fuente":    to_solr_list(fuente_counts),
    }


def flatten_intent_hits(intent_hits: list) -> list:
    """
    Convierte hits de intención (agrupados por query) a lista plana de datasets,
    manteniendo metadatos de la sugerencia para el frontend.
    """
    flat_hits = []
    for group in intent_hits or []:
        group_hits = (group.get("resultados") or {}).get("hits", [])
        for hit in group_hits:
            item = dict(hit)
            item["_intent_query"] = group.get("query", "")
            item["_intent_title"] = group.get("title", "")
            item["_intent_description"] = group.get("description", "")
            flat_hits.append(item)
    return flat_hits


# =====================================================================
# Endpoint principal: /search  — SIN CAMBIOS
# =====================================================================

@app.get("/search")
def search_api(
    request: Request,
    q: Optional[str] = Query(None),
    participant: Optional[List[str]] = Query(None),
    data_space: Optional[List[str]] = Query(None),
    content_type: Optional[List[str]] = Query(None),
    title: Optional[str] = Query(None),
    issued_start: Optional[str] = Query(None),
    issued_end: Optional[str] = Query(None),
    modified_start: Optional[str] = Query(None),
    modified_end: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    rows: int = Query(20, ge=1, le=1000),   # "rows" para alinearse con Solr
    body: Optional[dict] = Body(None),
):
    client_ip = request.client.host
    t_start = time.time()

    # ------------------------------------------------------------------
    # Lectura de parámetros desde body (si se envía JSON en el body)
    # ------------------------------------------------------------------
    if body:
        q = body.get("query") or body.get("q") or q
        participant = body.get("participant") or participant
        data_space = body.get("data_space") or data_space
        content_type = body.get("content_type") or content_type
        title = body.get("title") or title
        issued_start = body.get("issued_start") or issued_start
        issued_end = body.get("issued_end") or issued_end
        modified_start = body.get("modified_start") or modified_start
        modified_end = body.get("modified_end") or modified_end
        page = int(body.get("page", page))
        rows = int(body.get("rows", rows))

    # ------------------------------------------------------------------
    # Construcción de filtros para Qdrant
    # ------------------------------------------------------------------
    filters = {"must": []}

    if participant:
        filters["must"].append({"key": "participant", "match": {"any": participant}})
    if data_space:
        filters["must"].append({"key": "data_space", "match": {"any": data_space}})
    if content_type:
        filters["must"].append({"key": "content_type", "match": {"any": content_type}})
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

    # ------------------------------------------------------------------
    # Determinar tipo de búsqueda
    # ------------------------------------------------------------------
    search_type = "with_query" if q else "filters_only"

    # ------------------------------------------------------------------
    # Ejecución de la búsqueda (resultados COMPLETOS, sin paginar aún)
    # ------------------------------------------------------------------
    intro = ""
    additional = ""
    query_classification = "filters_only"
    intent_groups = []

    if not q:
        # Búsqueda por filtros únicamente
        results = db.get_filtered_items(filters)

    else:
        # Búsqueda semántica con query
        r_search = search.search(q, filters=filters)

        # Capturamos los campos generativos si existen, para el responseHeader
        intro = r_search.get("intro", "")
        additional = r_search.get("additional", "")
        query_classification = r_search.get("type", "keywords")
        raw_hits = r_search.get("hits", [])

        if query_classification == "intent":
            intent_groups = raw_hits
            results = flatten_intent_hits(raw_hits)
        else:
            results = raw_hits

    # ------------------------------------------------------------------
    # Filtrado post-búsqueda semántica
    # La búsqueda semántica siempre corre libre; los filtros se aplican
    # aquí sobre los hits ya obtenidos, garantizando que filtrar nunca
    # devuelva más resultados que sin filtrar.
    # ------------------------------------------------------------------
    if data_space:
        results = [r for r in results if r.get("data_space") in data_space]
    if content_type:
        results = [r for r in results if r.get("content_type") in content_type]

    # Filtrar también los intent_groups para que el front reciba grupos consistentes
    if intent_groups and (data_space or content_type):
        filtered_groups = []
        for group in intent_groups:
            hits = (group.get("resultados") or {}).get("hits", [])
            if data_space:
                hits = [h for h in hits if h.get("data_space") in data_space]
            if content_type:
                hits = [h for h in hits if h.get("content_type") in content_type]
            if hits:
                group = dict(group)
                group["resultados"] = {"hits": hits}
                filtered_groups.append(group)
        intent_groups = filtered_groups

    # ------------------------------------------------------------------
    # Cálculo de facetas sobre el conjunto completo
    # ------------------------------------------------------------------
    facet_fields = compute_facets(results)

    # ------------------------------------------------------------------
    # Paginación
    # ------------------------------------------------------------------
    total = len(results)
    start_offset = (page - 1) * rows
    docs = results[start_offset:start_offset + rows]

    # ------------------------------------------------------------------
    # Tiempo de respuesta (QTime en ms, como Solr)
    # ------------------------------------------------------------------
    q_time_ms = round((time.time() - t_start) * 1000)

    # ------------------------------------------------------------------
    # Construcción de params para responseHeader
    # ------------------------------------------------------------------
    params = {
        "type": search_type,
        "query_classification": query_classification,
        "rows": rows,
        "start": start_offset,
    }
    if q:
        params["q"] = q
    if participant:
        params["participant"] = participant
    if data_space:
        params["data_space"] = data_space
    if content_type:
        params["content_type"] = content_type
    if title:
        params["title"] = title
    if issued_start:
        params["issued_start"] = issued_start
    if issued_end:
        params["issued_end"] = issued_end
    if modified_start:
        params["modified_start"] = modified_start
    if modified_end:
        params["modified_end"] = modified_end

    # Campos generativos (solo cuando hay query y el módulo generativo está activo)
    if intro:
        params["intro"] = intro
    if additional:
        params["additional"] = additional

    # ------------------------------------------------------------------
    # Respuesta formato Solr
    # ------------------------------------------------------------------
    response = {
        "responseHeader": {
            "status": 0,
            "QTime": q_time_ms,
            "params": params,
        },
        "response": {
            "numFound": total,
            "start": start_offset,
            "docs": docs,
        },
        "facet_counts": {
            "facet_fields": facet_fields,
        },
        "intent_groups": intent_groups,
    }

    log.save_log(q, q_time_ms / 1000, client_ip)

    return response


# =====================================================================
# Endpoint: /soluciones  — NUEVO
# =====================================================================

@app.get("/soluciones")
def soluciones_api(
    request: Request,
    q: Optional[str] = Query(None),
    sector: Optional[List[str]] = Query(None),
    categoria: Optional[List[str]] = Query(None),
    entidad: Optional[List[str]] = Query(None),
    fuente: Optional[List[str]] = Query(None),
    page: int = Query(1, ge=1),
    rows: int = Query(20, ge=1, le=500),
    body: Optional[dict] = Body(None),
):
    client_ip = request.client.host
    t_start = time.time()

    # ------------------------------------------------------------------
    # Lectura de parámetros desde body
    # ------------------------------------------------------------------
    if body:
        q        = body.get("query") or body.get("q") or q
        sector   = body.get("sector")   or sector
        categoria = body.get("categoria") or categoria
        entidad  = body.get("entidad")  or entidad
        fuente   = body.get("fuente")   or fuente
        page     = int(body.get("page", page))
        rows     = int(body.get("rows", rows))

    # ------------------------------------------------------------------
    # Construcción de filtros Qdrant
    # ------------------------------------------------------------------
    filters = {"must": []}

    if sector:
        filters["must"].append({"key": "sector",    "match": {"any": sector}})
    if categoria:
        filters["must"].append({"key": "categoria", "match": {"any": categoria}})
    if entidad:
        filters["must"].append({"key": "entidad",   "match": {"any": entidad}})
    if fuente:
        filters["must"].append({"key": "fuente",    "match": {"any": fuente}})

    if not filters["must"]:
        filters = None

    # ------------------------------------------------------------------
    # Tipo de búsqueda
    # ------------------------------------------------------------------
    search_type = "with_query" if q else "filters_only"

    # ------------------------------------------------------------------
    # Ejecución
    # ------------------------------------------------------------------
    intro = ""
    query_classification = "filters_only"
    intent_groups = []

    if not q:
        results = db.get_filtered_soluciones(filters)

    else:
        r_search = search.search_soluciones(q, filters=filters)

        intro = r_search.get("intro", "")
        query_classification = r_search.get("type", "keywords")
        raw_hits = r_search.get("hits", [])

        if query_classification == "intent":
            intent_groups = raw_hits
            results = flatten_intent_hits(raw_hits)
        else:
            results = raw_hits

    # ------------------------------------------------------------------
    # Filtrado post-búsqueda semántica
    # ------------------------------------------------------------------
    if sector:
        results = [r for r in results if r.get("sector") in sector]
    if categoria:
        results = [r for r in results if r.get("categoria") in categoria]
    if entidad:
        results = [r for r in results if r.get("entidad") in entidad]
    if fuente:
        results = [r for r in results if r.get("fuente") in fuente]

    if intent_groups and (sector or categoria or entidad):
        filtered_groups = []
        for group in intent_groups:
            hits = (group.get("resultados") or {}).get("hits", [])
            if sector:
                hits = [h for h in hits if h.get("sector") in sector]
            if categoria:
                hits = [h for h in hits if h.get("categoria") in categoria]
            if entidad:
                hits = [h for h in hits if h.get("entidad") in entidad]
            if hits:
                group = dict(group)
                group["resultados"] = {"hits": hits}
                filtered_groups.append(group)
        intent_groups = filtered_groups

    # ------------------------------------------------------------------
    # Facetas
    # ------------------------------------------------------------------
    facet_fields = compute_facets_soluciones(results)

    # ------------------------------------------------------------------
    # Paginación
    # ------------------------------------------------------------------
    total = len(results)
    start_offset = (page - 1) * rows
    docs = results[start_offset:start_offset + rows]

    # ------------------------------------------------------------------
    # Tiempo de respuesta
    # ------------------------------------------------------------------
    q_time_ms = round((time.time() - t_start) * 1000)

    # ------------------------------------------------------------------
    # Params para responseHeader
    # ------------------------------------------------------------------
    params = {
        "type": search_type,
        "query_classification": query_classification,
        "rows": rows,
        "start": start_offset,
    }
    if q:
        params["q"] = q
    if sector:
        params["sector"] = sector
    if categoria:
        params["categoria"] = categoria
    if entidad:
        params["entidad"] = entidad
    if fuente:
        params["fuente"] = fuente
    if intro:
        params["intro"] = intro

    # ------------------------------------------------------------------
    # Respuesta (mismo formato Solr que /search)
    # ------------------------------------------------------------------
    response = {
        "responseHeader": {
            "status": 0,
            "QTime": q_time_ms,
            "params": params,
        },
        "response": {
            "numFound": total,
            "start": start_offset,
            "docs": docs,
        },
        "facet_counts": {
            "facet_fields": facet_fields,
        },
        "intent_groups": intent_groups,
    }

    log.save_log(q, q_time_ms / 1000, client_ip)

    return response


# =====================================================================
# Endpoint: dataset completo
# =====================================================================

@app.get("/dataset/{dataset_uid}")
def read_dataset(dataset_uid: str):
    data = db.get_item(dataset_uid)
    if not data or not data["hits"]:
        raise HTTPException(status_code=404, detail="Not found")
    return data["hits"][0]["_source"]


# =====================================================================
# Endpoint: sugerencias generativas
# =====================================================================

@app.get("/dataset/{dataset_uid}/suggestions")
def get_suggestions(dataset_uid: str):
    resp = generative.get_suggestions(dataset_uid, db)

    if not resp or ("response" in resp and resp["response"] != "OK"):
        logbus.error(
            "Error while generating suggestions for dataset %s: %s",
            dataset_uid,
            resp,
        )
        raise HTTPException(
            status_code=404,
            detail=resp.get("response", "Error generating suggestions"),
        )

    return resp


# =====================================================================
# Endpoint: refinamiento del asistente de búsqueda
# =====================================================================

@app.post("/assistant/refine")
def assistant_refine(payload: AssistantRefinePayload):
    refinement = generative.refine_assistant_strategy(
        instruction=payload.instruction,
        state=payload.state.model_dump(),
        available_sources=payload.available_sources,
        available_formats=payload.available_formats,
    )
    return refinement.model_dump()


# =====================================================================
# Endpoint: muestra CSV
# =====================================================================

@app.get("/dataset/{dataset_uid}/sample")
def get_dataset_sample(dataset_uid: str):
    recursos = db.get_all_resources_by_dataset_uid("contenidos", dataset_uid)
    if not recursos:
        raise HTTPException(status_code=404, detail="No CSV resources for this dataset")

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
            muestra = f"Error reading CSV: {e}"

        muestras.append({
            "resource_name": resource_name,
            "sample": muestra,
        })

    if not muestras:
        raise HTTPException(status_code=404, detail="Could not retrieve any sample")

    return {"response": muestras}


# =====================================================================
# Endpoint: similares por título
# =====================================================================

@app.get("/similar/{titulo}")
def read_item(titulo: str):
    return semantic.similar_items(titulo)


# =====================================================================
# Endpoint: Petición de inclusión de un nuevo espacio de datos
# =====================================================================

@app.post("/register")
def register_website(payload: DSRegistration):
    try:
        email_sender = EmailSender()
        admin_msg = email_sender.generate_body(payload)
        email_sender.send_email(admin_msg)

        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error sending email: {e}")


# =====================================================================
# Manejador global de excepciones
# =====================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "-")
    logbus.exception(
        "[ERROR] request_id=%s method=%s path=%s detail=%s",
        request_id,
        request.method,
        request.url.path,
        exc,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal Server Error"},
    )