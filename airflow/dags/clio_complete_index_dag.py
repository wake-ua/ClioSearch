"""
DAG de indexación completa de datasets de CLIO en Qdrant.
Indexa 8 espacios de datos de forma secuencial:
  1. Heleade      (Federated Catalog)
  2. datos.gob.es (Linked Data API)
  3. VegDS        (API pública)
  4. AgrospAI     (Aquarius / Pontus-X)
  5. NEREIDAS     (EDC Catalog API — Espacio de Datos Marinos, UM)
  6. ForestDS     (ArcGIS Hub DCAT-AP 3.0 — CTFC)
  7. EPData       (DCAT-AP/JSON-LD — Europa Press, acceso con Bearer token)
  8. bitDS        (EDC QuerySpec — Balearic Islands Tourism Data Space)

Si uno falla, se loguea el error y se continúa con el resto.
Al final se muestra un resumen total y por espacio de datos.
"""

import re
import time
import traceback
from datetime import datetime
from typing import Any, Dict, List, Tuple
from urllib.parse import quote
from uuid import uuid5, NAMESPACE_DNS

import numpy as np
import requests
import torch
from sentence_transformers import SentenceTransformer

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from airflow.sdk import Variable


# ================================================================
# CONSTANTES INTERNAS
# ================================================================
DEBUG = True
MODEL_TO_16 = True
# ── CAMBIO: nuevo modelo de embeddings ──────────────────────────
MODEL_NAME = "microsoft/harrier-oss-v1-0.6b"
MODEL_MAX_TOKENS = 512

CHARS_PER_TOKEN = 4
BATCH_SIZE = 4
MAX_CONTENT_LINES = 25

REQ_VERIFY = False

# Qdrant collections
COL_TIT = "titulos"
COL_DESC = "descripciones"
COL_CAB = "cabeceras"
COL_CON = "contenidos"

# ── CAMBIO: tamaño de vector actualizado a 1024 ─────────────────
VECTOR_SIZE = 1024

# URLs externas (APIs públicas — hardcodeadas)
DATOS_GOB_BASE_URL    = "http://datos.gob.es/apidata/catalog/dataset"
DATOS_GOB_PORTAL_BASE = "https://datos.gob.es/es/catalogo"
DATASETS_DATOS_GOB    = [
    "e05068001-datos-diarios-de-calidad-del-aire",
    "e05068001-datos-horarios-de-calidad-del-aire",
    "e05068001-emisiones-nacionales-de-gases-de-efecto-invernadero-gei-serie-1990-2023",
]

VEGDS_CATALOG_URL  = "https://api.vegds.celtiberian.es/catalogs"
VEGDS_PORTAL_BASE  = "https://vegds.celtiberian.es/marketplace"
VEGDS_EXPECTED_ORIGIN = "VegDS"

AQUARIUS_URL          = "https://aquarius.pontus-x.eu/api/aquarius/assets/query"
AGROSPAI_PORTAL_BASE  = "https://portal.agrospai.udl.cat/asset"
AGROSPAI_TAG          = "agrospai"

HELEADE_PORTAL_BASE = "https://dataspace.heleade.iuii.ua.es"

NEREIDAS_CATALOG_URL  = "https://nereidas.um.es/api/v1/edc/public/catalog"
NEREIDAS_PORTAL_BASE  = "https://nereidas.um.es/catalogo"

FORESTDS_DCAT_URL    = "https://forestds-ctfc.hub.arcgis.com/api/feed/dcat-ap/3.0.0.json"
FORESTDS_ITEMS_URL   = "https://www.arcgis.com/sharing/rest/content/items/{item_id}"
FORESTDS_PORTAL_BASE = "https://forestds-ctfc.hub.arcgis.com"

EPDATA_API_BASE      = "https://api.epdata.es"
EPDATA_PORTAL_BASE   = "https://www.epdata.es"
EPDATA_USER_AGENT    = "CLIO-Indexer/1.0 (iuii.ua.es)"

BITDS_CATALOG_URL    = "https://www.bitds.eu/api/catalog/query-dcat/datasets"
BITDS_PORTAL_BASE    = "https://www.bitds.eu/"
BITDS_PAGE_SIZE      = 100


# ================================================================
# HELPERS DE TEXTO
# ================================================================
def extract_text(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, str):
        return x.strip()
    if isinstance(x, dict):
        if "value" in x:
            return str(x["value"]).strip()
        for lang in ("es", "en"):
            v = x.get(lang)
            if isinstance(v, str):
                return v.strip()
            if isinstance(v, list):
                for it in v:
                    if isinstance(it, dict) and "value" in it:
                        return str(it["value"]).strip()
    return ""


def extraer_texto_multilingue(campo, preferidas=("es", "en")) -> str:
    if campo is None:
        return ""
    if isinstance(campo, str):
        return campo.strip()
    if isinstance(campo, dict):
        for lang in preferidas:
            if lang in campo:
                v = campo[lang]
                if isinstance(v, str):
                    return v.strip()
                if isinstance(v, list):
                    for it in v:
                        if isinstance(it, dict) and "value" in it:
                            return str(it["value"]).strip()
    return ""


def extract_text_es(values) -> str:
    """Extrae texto en español desde listas tipo [{_value: ..., _lang: 'es'}, ...]"""
    if not values:
        return ""
    if isinstance(values, str):
        return values.strip()
    if isinstance(values, list):
        for v in values:
            if isinstance(v, dict) and v.get("_lang") == "es":
                return str(v.get("_value", "")).strip()
    return ""


def normalizar_texto(texto) -> str:
    if texto is None:
        return ""
    texto = str(texto).lower()
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def clip_for_model(text: str) -> str:
    max_chars = MODEL_MAX_TOKENS * CHARS_PER_TOKEN
    return (text or "")[:max_chars]


# ================================================================
# HELPERS DE TIPO
# ================================================================
def is_dataset(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "dcat:Dataset"


def is_sample(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "cbm:Sample"


# ================================================================
# QDRANT — UTILS
# ================================================================
def ensure_qdrant_collection(name: str, qdrant_url: str, qdrant_api_key: str):
    """
    Comprueba si la colección existe y tiene el vector size correcto.
    Si no existe → la crea.
    Si existe con un size incorrecto → la ELIMINA y la recrea.
    (Necesario tras cambiar el modelo de embeddings de 384 a 1024 dims.)
    """
    url = f"{qdrant_url}/collections/{name}"
    r = requests.get(url, headers={"api-key": qdrant_api_key}, verify=REQ_VERIFY)

    if r.status_code == 200:
        existing_size = (
            r.json()
            .get("result", {})
            .get("config", {})
            .get("params", {})
            .get("vectors", {})
            .get("size")
        )
        if existing_size == VECTOR_SIZE:
            if DEBUG:
                print(f"[QDRANT] Colección '{name}' ya existe con size={VECTOR_SIZE} ✓")
            return
        # Size incorrecto → eliminar para recrear
        print(
            f"[QDRANT] Colección '{name}' existe con size={existing_size}, "
            f"esperado {VECTOR_SIZE}. Eliminando para recrear..."
        )
        del_r = requests.delete(
            url,
            headers={"api-key": qdrant_api_key},
            verify=REQ_VERIFY,
        )
        if del_r.status_code not in (200, 204):
            raise RuntimeError(
                f"[QDRANT][ERROR] No se pudo eliminar colección '{name}': "
                f"{del_r.status_code} {del_r.text}"
            )
        print(f"[QDRANT] Colección '{name}' eliminada OK.")

    elif r.status_code != 404:
        raise RuntimeError(
            f"[QDRANT][ERROR] No se pudo comprobar colección '{name}': "
            f"{r.status_code} {r.text}"
        )

    print(f"[QDRANT] Creando colección '{name}' con size={VECTOR_SIZE}...")
    body = {
        "write_consistency_factor": 1,
        "vectors": {"size": VECTOR_SIZE, "distance": "Cosine"},
    }
    r = requests.put(
        url,
        headers={"Content-Type": "application/json", "api-key": qdrant_api_key},
        json=body,
        verify=REQ_VERIFY,
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(
            f"[QDRANT][ERROR] Error creando colección '{name}': "
            f"{r.status_code} {r.text}"
        )
    print(f"[QDRANT] Colección '{name}' creada OK.")


def qdrant_upsert(
    name: str,
    ids: List[str],
    vectors: List,
    texts: List[str],
    qdrant_url: str,
    qdrant_api_key: str,
    extras: Dict = None,
):
    points = []
    for uid, vec, txt in zip(ids, vectors, texts):
        payload = {"text": txt}
        if extras and uid in extras:
            payload.update(extras[uid])
        points.append(
            {
                "id": str(uuid5(NAMESPACE_DNS, uid)),
                "vector": vec,
                "payload": payload,
            }
        )

    r = requests.put(
        f"{qdrant_url}/collections/{name}/points?wait=true",
        headers={"Content-Type": "application/json", "api-key": qdrant_api_key},
        json={"points": points},
        verify=REQ_VERIFY,
    )
    if r.status_code not in (200, 202):
        raise RuntimeError(f"[QDRANT][ERROR] {name}: {r.status_code} {r.text}")


def indexar_en_qdrant(
    model,
    ids: List[str],
    titulos: List[str],
    descripciones: List[str],
    extras_titles: Dict,
    extras_desc: Dict,
    qdrant_url: str,
    qdrant_api_key: str,
):
    """Codifica y sube a Qdrant los títulos y descripciones de un batch de datasets."""
    for i in range(0, len(ids), BATCH_SIZE):
        batch_ids  = ids[i:i + BATCH_SIZE]
        batch_tit  = titulos[i:i + BATCH_SIZE]
        batch_desc = descripciones[i:i + BATCH_SIZE]

        emb_tit  = model.encode(batch_tit,  batch_size=BATCH_SIZE, normalize_embeddings=True).tolist()
        emb_desc = model.encode(batch_desc, batch_size=BATCH_SIZE, normalize_embeddings=True).tolist()

        qdrant_upsert(COL_TIT, batch_ids, emb_tit,  batch_tit,  qdrant_url, qdrant_api_key, extras=extras_titles)
        qdrant_upsert(COL_DESC, batch_ids, emb_desc, batch_desc, qdrant_url, qdrant_api_key, extras=extras_desc)

        print(f"  Batch {i // BATCH_SIZE + 1}/{(len(ids) + BATCH_SIZE - 1) // BATCH_SIZE} procesado")


# ================================================================
# ── INDEXADOR 1: HELEADE (Federated Catalog) ──────────────────
# ================================================================
def fetch_heleade_catalog(fc_query_url: str, limit: int) -> Any:
    print("[Heleade] Solicitando catálogo al Federated Catalog...")
    body = {
        "@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"},
        "@type": "QuerySpec",
        "offset": 0,
        "limit": limit,
        "filterExpression": [],
    }
    r = requests.post(
        fc_query_url,
        headers={"Content-Type": "application/json"},
        json=body,
        timeout=30,
        verify=REQ_VERIFY,
    )
    r.raise_for_status()
    return r.json()


def iter_heleade_datasets(catalog_obj):
    if isinstance(catalog_obj, list):
        for block in catalog_obj:
            yield from iter_heleade_datasets(block)
        return
    if not isinstance(catalog_obj, dict):
        return
    ds = catalog_obj.get("dcat:dataset")
    if isinstance(ds, list):
        for it in ds:
            yield it
    elif isinstance(ds, dict):
        yield ds


def indexar_heleade(model, qdrant_url: str, qdrant_api_key: str, fc_query_url: str, limit: int) -> Tuple[int, int]:
    DATA_SPACE = "Heleade"
    PARTICIPANT_ID = "heleade"

    catalog = fetch_heleade_catalog(fc_query_url, limit)
    items = list(iter_heleade_datasets(catalog))
    total_recibidos = len(items)
    print(f"[Heleade] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc = {}, {}

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        asset_id    = item.get("@id") or item.get("id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(extraer_texto_multilingue(
            extract_text(item.get("dct:title") or item.get("title"))
        )))
        desc = clip_for_model(normalizar_texto(extraer_texto_multilingue(
            extract_text(item.get("dct:description") or item.get("description"))
        )))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        resource_paths = (
            f"{HELEADE_PORTAL_BASE}/catalog/{asset_id}?provider={participant}"
        )

        extras_titles[uid] = {
            "dataset_uid": uid,
            "asset_id": asset_id,
            "participant": participant,
            "identifier": uid,
            "data_space": DATA_SPACE,
            "title_raw": extract_text(item.get("dct:title") or item.get("title")),
            "description_raw": extract_text(item.get("dct:description") or item.get("description")),
            "keywords": item.get("dcat:keyword") or [],
            "content_type": item.get("contenttype"),
            "in_series": item.get("dcat:inSeries"),
            "issued": item.get("dct:issued"),
            "modified": item.get("dct:modified"),
            "accrual_periodicity": item.get("dct:accrualPeriodicity"),
            "temporal_resolution": item.get("dcat:temporalResolution"),
            "temporal": item.get("dct:temporal") or {},
            "spatial": item.get("dct:spatial"),
            "access_rights": item.get("dct:accessRights"),
            "sample_asset_id": (
                item.get("cbm:hasSample") if item.get("cbm:hasSample") else None
            ),
            "resource_paths": resource_paths,
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[Heleade] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(model, ids, titulos, descripciones, extras_titles, extras_desc, qdrant_url, qdrant_api_key)

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 2: DATOS.GOB.ES ─────────────────────────────────
# ================================================================
def fetch_datos_gob_dataset(dataset_id: str) -> Dict:
    url = f"{DATOS_GOB_BASE_URL}/{dataset_id}.json"
    r = requests.get(url, verify=REQ_VERIFY, timeout=30)
    r.raise_for_status()
    items = r.json().get("result", {}).get("items", [])
    if not items:
        raise RuntimeError(f"[datos.gob.es] No se encontraron items para {dataset_id}")
    return items[0]


def datos_gob_to_dcat(item: Dict, participant_id: str, data_space: str) -> Dict:
    dataset_id = item.get("_about", "").split("/")[-1]
    return {
        "@id": dataset_id,
        "@type": "dcat:Dataset",
        "dspace:participantId": participant_id,
        "dataSpace": data_space,
        "dct:title": extract_text_es(item.get("title")),
        "dct:description": extract_text_es(item.get("description")),
        "dct:issued": item.get("issued"),
        "dct:modified": item.get("modified"),
        "dct:accessRights": item.get("license"),
        "dcat:keyword": [
            k.get("_value") for k in item.get("keyword", []) if isinstance(k, dict)
        ],
        "landingPage": f"{DATOS_GOB_PORTAL_BASE}/{dataset_id}",
        "publisher": item.get("publisher"),
    }


def indexar_datosgob(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE    = "datos_gob"
    PARTICIPANT_ID = "miteco"

    raw_items = []
    for ds_id in DATASETS_DATOS_GOB:
        print(f"[datos.gob.es] Solicitando dataset {ds_id}")
        raw_items.append(fetch_datos_gob_dataset(ds_id))

    items = [datos_gob_to_dcat(it, PARTICIPANT_ID, DATA_SPACE) for it in raw_items]
    total_recibidos = len(items)
    print(f"[datos.gob.es] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc = {}, {}

    for item in items:
        if not is_dataset(item):
            continue

        asset_id    = item.get("@id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(item.get("dct:title", "")))
        desc  = clip_for_model(normalizar_texto(item.get("dct:description", "")))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid": uid,
            "asset_id": asset_id,
            "participant": participant,
            "identifier": uid,
            "data_space": DATA_SPACE,
            "title_raw": item.get("dct:title"),
            "description_raw": item.get("dct:description"),
            "keywords": item.get("dcat:keyword") or [],
            "content_type": None,
            "in_series": None,
            "issued": item.get("dct:issued"),
            "modified": item.get("dct:modified"),
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal": {},
            "spatial": None,
            "access_rights": item.get("dct:accessRights"),
            "sample_asset_id": None,
            "resource_paths": item.get("landingPage"),
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[datos.gob.es] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(model, ids, titulos, descripciones, extras_titles, extras_desc, qdrant_url, qdrant_api_key)

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 3: VEGDS ────────────────────────────────────────
# ================================================================
def fetch_vegds_catalog() -> List[Dict]:
    print("[VegDS] Solicitando catálogo...")
    r = requests.get(VEGDS_CATALOG_URL, verify=REQ_VERIFY, timeout=30)
    r.raise_for_status()
    return r.json()


def vegds_to_dcat(item: Dict, participant_id: str, data_space: str) -> Dict:
    return {
        "@id": item.get("id"),
        "@type": "dcat:Dataset",
        "dspace:participantId": participant_id,
        "dataSpace": data_space,
        "dct:title": item.get("name"),
        "dct:description": item.get("description"),
        "dct:issued": item.get("createdAt"),
        "dct:modified": item.get("updatedAt"),
        "dct:accrualPeriodicity": item.get("updateFrequency"),
        "dct:temporal": item.get("selection"),
        "dct:accessRights": item.get("license"),
        "dcat:keyword": item.get("role", []),
    }


def indexar_vegds(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE    = "VegDS"
    PARTICIPANT_ID = "vegds"

    raw_items = fetch_vegds_catalog()
    raw_items = [it for it in raw_items if it.get("origin") == VEGDS_EXPECTED_ORIGIN]

    items = [vegds_to_dcat(it, PARTICIPANT_ID, DATA_SPACE) for it in raw_items]
    total_recibidos = len(items)
    print(f"[VegDS] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc = {}, {}

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        asset_id    = item.get("@id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(extraer_texto_multilingue(
            extract_text(item.get("dct:title"))
        )))
        desc = clip_for_model(normalizar_texto(extraer_texto_multilingue(
            extract_text(item.get("dct:description"))
        )))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid": uid,
            "asset_id": asset_id,
            "participant": participant,
            "identifier": uid,
            "data_space": DATA_SPACE,
            "title_raw": extract_text(item.get("dct:title")),
            "description_raw": extract_text(item.get("dct:description")),
            "keywords": item.get("dcat:keyword") or [],
            "content_type": None,
            "in_series": None,
            "issued": item.get("dct:issued"),
            "modified": item.get("dct:modified"),
            "accrual_periodicity": item.get("dct:accrualPeriodicity"),
            "temporal_resolution": None,
            "temporal": item.get("dct:temporal") or {},
            "spatial": None,
            "access_rights": item.get("dct:accessRights"),
            "sample_asset_id": None,
            "resource_paths": f"{VEGDS_PORTAL_BASE}/{asset_id}",
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[VegDS] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(model, ids, titulos, descripciones, extras_titles, extras_desc, qdrant_url, qdrant_api_key)

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 4: AGROSPAI ─────────────────────────────────────
# ================================================================
def fetch_agrospai_catalog() -> List[Dict]:
    print("[AgrospAI] Solicitando catálogo desde Aquarius...")
    all_hits = []
    search_after = None
    page = 0

    while True:
        body = {
            "track_total_hits": True,
            "size": 15,
            "sort": [{"nft.created": "desc"}],
            "query": {
                "bool": {
                    "must": [
                        {"term": {"metadata.type": "dataset"}},
                        {"term": {"metadata.tags": AGROSPAI_TAG}},
                    ],
                    "filter": [{"term": {"purgatory.state": False}}],
                }
            },
        }
        if search_after is not None:
            body["search_after"] = [search_after]

        r = requests.post(AQUARIUS_URL, json=body, verify=REQ_VERIFY, timeout=30)
        r.raise_for_status()

        hits = r.json().get("hits", {}).get("hits", [])
        if not hits:
            break

        page += 1
        print(f"[AgrospAI] Página {page}: {len(hits)} datasets")
        all_hits.extend(hits)
        search_after = hits[-1]["_source"]["nft"]["created"]
        time.sleep(0.2)

    print(f"[AgrospAI] TOTAL datasets obtenidos: {len(all_hits)}")
    return all_hits


def agrospai_to_dcat(item: Dict, participant_id: str, data_space: str) -> Dict:
    src  = item["_source"]
    meta = src.get("metadata", {})
    return {
        "@id": src.get("id"),
        "@type": "dcat:Dataset",
        "dspace:participantId": participant_id,
        "dataSpace": data_space,
        "dct:title": meta.get("name"),
        "dct:description": meta.get("description"),
        "dct:issued": meta.get("created"),
        "dct:modified": meta.get("updated"),
        "dct:accrualPeriodicity": None,
        "dct:temporal": None,
        "dct:accessRights": meta.get("license"),
        "dcat:keyword": meta.get("tags", []),
    }


def indexar_agrospai(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE    = "AgrospAI"
    PARTICIPANT_ID = "agrospai"

    raw_items = fetch_agrospai_catalog()
    items = [agrospai_to_dcat(it, PARTICIPANT_ID, DATA_SPACE) for it in raw_items]
    total_recibidos = len(items)
    print(f"[AgrospAI] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc = {}, {}

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        asset_id    = item.get("@id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(extraer_texto_multilingue(
            extract_text(item.get("dct:title"))
        )))
        desc = clip_for_model(normalizar_texto(extraer_texto_multilingue(
            extract_text(item.get("dct:description"))
        )))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid": uid,
            "asset_id": asset_id,
            "participant": participant,
            "identifier": uid,
            "data_space": DATA_SPACE,
            "title_raw": extract_text(item.get("dct:title")),
            "description_raw": extract_text(item.get("dct:description")),
            "keywords": item.get("dcat:keyword") or [],
            "content_type": None,
            "in_series": None,
            "issued": item.get("dct:issued"),
            "modified": item.get("dct:modified"),
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal": {},
            "spatial": None,
            "access_rights": item.get("dct:accessRights"),
            "sample_asset_id": None,
            "resource_paths": f"{AGROSPAI_PORTAL_BASE}/{asset_id}",
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[AgrospAI] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(model, ids, titulos, descripciones, extras_titles, extras_desc, qdrant_url, qdrant_api_key)

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 5: NEREIDAS (EDC Catalog API) ───────────────────
# ================================================================
def fetch_nereidas_catalog() -> List[Dict]:
    """
    Consume el endpoint público EDC de NEREIDAS con paginación por
    offset/limit. Detiene cuando la respuesta es vacía.
    """
    print("[NEREIDAS] Solicitando catálogo...")
    all_items: List[Dict] = []
    offset = 0
    limit  = 100

    while True:
        r = requests.get(
            NEREIDAS_CATALOG_URL,
            params={"offset": offset, "limit": limit},
            verify=REQ_VERIFY,
            timeout=30,
        )
        r.raise_for_status()

        data = r.json()

        if isinstance(data, list):
            page_items = data
        elif isinstance(data, dict):
            page_items = (
                data.get("assets")
                or data.get("datasets")
                or data.get("items")
                or data.get("results")
                or []
            )
        else:
            break

        if not page_items:
            break

        all_items.extend(page_items)
        print(f"[NEREIDAS] Página offset={offset}: {len(page_items)} assets")

        if len(page_items) < limit:
            break

        offset += limit

    print(f"[NEREIDAS] TOTAL assets obtenidos: {len(all_items)}")
    return all_items


def nereidas_to_dcat(item: Dict, participant_id: str, data_space: str) -> Dict:
    raw = item.get("raw", {})
    return {
        "@id":                    item.get("id"),
        "@type":                  "dcat:Dataset",
        "dspace:participantId":   participant_id,
        "dataSpace":              data_space,
        "dct:title":              item.get("name"),
        "dct:description":        item.get("description"),
        "dct:issued":             item.get("created_at"),
        "dct:modified":           None,
        "dct:accrualPeriodicity": None,
        "dct:temporal": {
            "start": raw.get("datatypes:STRT8601/"),
            "end":   raw.get("datatypes:ENDX8601/"),
        },
        "dct:accessRights": (
            item["policies"][0]["type"] if item.get("policies") else None
        ),
        "dcat:keyword":           raw.get("dct:subject") or [],
        "dcat:temporalResolution": raw.get(
            "https://www.w3.org/TR/vocab-dcat-3/#Property:dataset_temporal_resolution"
        ),
        "contenttype":            item.get("mime_type"),
        "dct:spatial":            item.get("geojson"),
    }


def indexar_nereidas(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE     = "NEREIDAS"
    PARTICIPANT_ID = "nereidas"

    raw_items = fetch_nereidas_catalog()
    items     = [nereidas_to_dcat(it, it.get("participant_id", PARTICIPANT_ID), DATA_SPACE)
                 for it in raw_items]
    total_recibidos = len(items)
    print(f"[NEREIDAS] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for item in items:
        if not is_dataset(item):
            continue

        asset_id    = item.get("@id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(
            extract_text(item.get("dct:title"))
        ))
        desc = clip_for_model(normalizar_texto(
            extract_text(item.get("dct:description"))
        ))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            asset_id,
            "participant":         participant,
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           extract_text(item.get("dct:title")),
            "description_raw":     extract_text(item.get("dct:description")),
            "keywords":            item.get("dcat:keyword") or [],
            "content_type":        item.get("contenttype"),
            "in_series":           None,
            "issued":              item.get("dct:issued"),
            "modified":            None,
            "accrual_periodicity": None,
            "temporal_resolution": item.get("dcat:temporalResolution"),
            "temporal":            item.get("dct:temporal") or {},
            "spatial":             item.get("dct:spatial"),
            "access_rights":       item.get("dct:accessRights"),
            "sample_asset_id":     None,
            "resource_paths":      NEREIDAS_PORTAL_BASE,
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[NEREIDAS] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 6: ForestDS / CTFC (ArcGIS Hub DCAT-AP 3.0) ────
# ================================================================
def _strip_html(text: str) -> str:
    """Elimina etiquetas HTML de un string."""
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def _epoch_ms_to_iso(epoch_ms) -> str:
    """Convierte epoch en milisegundos a string ISO 8601."""
    if not epoch_ms:
        return None
    try:
        return datetime.utcfromtimestamp(int(epoch_ms) / 1000).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    except Exception:
        return None


def fetch_forestds_dcat() -> List[Dict]:
    """Descarga el feed DCAT-AP 3.0 de ForestDS y devuelve la lista de datasets."""
    print("[ForestDS] Solicitando feed DCAT-AP 3.0...")
    r = requests.get(FORESTDS_DCAT_URL, verify=REQ_VERIFY, timeout=30)
    r.raise_for_status()
    data = r.json()
    datasets = data.get("dcat:dataset", [])
    print(f"[ForestDS] Datasets en feed: {len(datasets)}")
    return datasets


def enrich_forestds_item(item_id: str) -> Dict:
    """Llama a la ArcGIS Items API para obtener metadatos reales del dataset."""
    url = FORESTDS_ITEMS_URL.format(item_id=item_id)
    r = requests.get(url, params={"f": "json"}, verify=REQ_VERIFY, timeout=15)
    if r.status_code != 200:
        return {}
    return r.json()


def forestds_to_dcat(
    dcat_entry: Dict, item: Dict, participant_id: str, data_space: str
) -> Dict:
    extent_raw = item.get("extent")
    spatial = None
    if (
        isinstance(extent_raw, list)
        and len(extent_raw) == 2
        and all(isinstance(c, list) and len(c) == 2 for c in extent_raw)
    ):
        spatial = {
            "type": "envelope",
            "coordinates": extent_raw,
        }

    return {
        "@id":                    dcat_entry.get("@id"),
        "@type":                  "dcat:Dataset",
        "dspace:participantId":   participant_id,
        "dataSpace":              data_space,
        "dct:title":              item.get("title") or "",
        "dct:description":        item.get("snippet") or "",
        "dct:issued":             _epoch_ms_to_iso(item.get("created")),
        "dct:modified":           _epoch_ms_to_iso(item.get("modified")),
        "dct:accrualPeriodicity": None,
        "dct:temporal":           {},
        "dct:accessRights":       _strip_html(item.get("licenseInfo") or ""),
        "dcat:keyword":           item.get("tags") or [],
        "contenttype":            item.get("type"),
        "dct:spatial":            spatial,
        "landingPage":            dcat_entry.get("dct:landingPage") or (
            f"{FORESTDS_PORTAL_BASE}/datasets/{dcat_entry.get('@id')}"
        ),
    }


def indexar_forestds(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE     = "ForestDS"
    PARTICIPANT_ID = "forestds-ctfc"

    dcat_entries = fetch_forestds_dcat()
    total_recibidos = len(dcat_entries)

    items, items_dcat = [], []
    for entry in dcat_entries:
        item_id = entry.get("@id")
        if not item_id:
            continue
        enriched = enrich_forestds_item(item_id)
        if enriched:
            items.append(forestds_to_dcat(entry, enriched, PARTICIPANT_ID, DATA_SPACE))
            items_dcat.append(entry)
        time.sleep(0.1)

    print(f"[ForestDS] Items enriquecidos: {len(items)}/{total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for item in items:
        if not is_dataset(item):
            continue

        asset_id    = item.get("@id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(
            extract_text(item.get("dct:title"))
        ))
        desc = clip_for_model(normalizar_texto(
            extract_text(item.get("dct:description"))
        ))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            asset_id,
            "participant":         participant,
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           extract_text(item.get("dct:title")),
            "description_raw":     extract_text(item.get("dct:description")),
            "keywords":            item.get("dcat:keyword") or [],
            "content_type":        item.get("contenttype"),
            "in_series":           None,
            "issued":              item.get("dct:issued"),
            "modified":            item.get("dct:modified"),
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {},
            "spatial":             item.get("dct:spatial"),
            "access_rights":       item.get("dct:accessRights"),
            "sample_asset_id":     None,
            "resource_paths":      item.get("landingPage"),
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[ForestDS] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 7: EPDATA (DCAT-AP JSON-LD — Europa Press) ──────
# ================================================================
def epdata_get_token(epdata_email: str, epdata_password: str, epdata_refresh_token: str) -> tuple:
    """
    Renueva el refresh token y obtiene un access token fresco.
    Devuelve (access_token, nuevo_refresh_token).
    """
    r = requests.get(
        f"{EPDATA_API_BASE}/generar-refresh-token",
        params={
            "email":        epdata_email,
            "password":     epdata_password,
            "refreshToken": epdata_refresh_token,
        },
        headers={"User-Agent": EPDATA_USER_AGENT},
        verify=REQ_VERIFY,
        timeout=30,
    )
    r.raise_for_status()
    new_refresh_token = r.text.strip().strip('"')
    if not new_refresh_token:
        raise RuntimeError("[EPData] No se obtuvo nuevo refresh token")
    print(f"[EPData] Refresh token renovado OK")

    r2 = requests.get(
        f"{EPDATA_API_BASE}/generar-access-token",
        params={
            "email":        epdata_email,
            "password":     epdata_password,
            "refreshToken": new_refresh_token,
        },
        headers={"User-Agent": EPDATA_USER_AGENT},
        verify=REQ_VERIFY,
        timeout=30,
    )
    r2.raise_for_status()
    access_token = r2.text.strip().strip('"')
    if not access_token:
        raise RuntimeError("[EPData] No se obtuvo access token")
    print(f"[EPData] Access token obtenido OK")

    return access_token, new_refresh_token


def epdata_auth_headers(access_token: str) -> dict:
    return {
        "Authorization": f"Bearer {access_token}",
        "User-Agent":    EPDATA_USER_AGENT,
    }


def fetch_epdata_catalog(access_token: str) -> list:
    print("[EPData] Solicitando catálogo DCAT-AP (/documentacion-idsa)...")
    r = requests.get(
        f"{EPDATA_API_BASE}/documentacion-idsa",
        headers={**epdata_auth_headers(access_token), "Accept": "application/json"},
        verify=REQ_VERIFY,
        timeout=60,
    )
    r.raise_for_status()

    data = r.json()

    if isinstance(data, list):
        entries = data
    elif isinstance(data, dict):
        entries = data.get("@graph") or data.get("dcat:dataset") or []
    else:
        entries = []

    datasets = [
        e for e in entries
        if isinstance(e, dict) and (
            e.get("@type") in ("dcat:Dataset", "Dataset")
            or "dct:title" in e
        )
    ]
    print(f"[EPData] Datasets encontrados en catálogo: {len(datasets)}")
    return datasets


def epdata_to_dcat(entry: dict, participant_id: str, data_space: str) -> dict:
    raw_id = entry.get("@id") or entry.get("dct:identifier") or ""

    def _text(field):
        if field is None:
            return ""
        if isinstance(field, str):
            return field.strip()
        if isinstance(field, dict):
            return str(field.get("@value") or field.get("value") or "").strip()
        if isinstance(field, list):
            for item in field:
                t = _text(item)
                if t:
                    return t
        return ""

    def _keywords(field):
        if not field:
            return []
        if isinstance(field, str):
            return [field]
        if isinstance(field, list):
            return [_text(k) for k in field if _text(k)]
        return []

    def _date(field):
        if not field:
            return None
        if isinstance(field, str):
            return field
        if isinstance(field, dict):
            return field.get("@value") or field.get("value")
        return None

    title       = _text(entry.get("dct:title"))
    description = _text(entry.get("dct:description"))
    issued      = _date(entry.get("dct:issued"))
    modified    = _date(entry.get("dct:modified"))
    keywords    = _keywords(entry.get("dcat:keyword"))
    license_    = _text(entry.get("dct:license") or entry.get("dct:accessRights"))

    landing = _text(entry.get("dcat:landingPage") or entry.get("foaf:homepage"))
    if not landing and raw_id:
        dataset_id = raw_id.split("#dataset-")[-1] if "#dataset-" in raw_id else raw_id
        landing = f"{EPDATA_PORTAL_BASE}/data/{dataset_id}"

    return {
        "@id":                    raw_id,
        "@type":                  "dcat:Dataset",
        "dspace:participantId":   participant_id,
        "dataSpace":              data_space,
        "dct:title":              title,
        "dct:description":        description,
        "dct:issued":             issued,
        "dct:modified":           modified,
        "dct:accrualPeriodicity": None,
        "dct:temporal":           {},
        "dct:accessRights":       license_,
        "dcat:keyword":           keywords,
        "contenttype":            None,
        "dct:spatial":            None,
        "landingPage":            landing,
    }


def indexar_epdata(
    model, qdrant_url: str, qdrant_api_key: str,
    epdata_email: str, epdata_password: str, epdata_refresh_token: str,
) -> tuple:
    DATA_SPACE     = "EPData"
    PARTICIPANT_ID = "epdata"

    access_token, _ = epdata_get_token(epdata_email, epdata_password, epdata_refresh_token)
    _token_ts = time.time()
    TOKEN_TTL = 240

    raw_entries = fetch_epdata_catalog(access_token)
    total_recibidos = len(raw_entries)

    items = [epdata_to_dcat(e, PARTICIPANT_ID, DATA_SPACE) for e in raw_entries]

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for i, item in enumerate(items):
        if time.time() - _token_ts > TOKEN_TTL:
            print(f"[EPData] Renovando token (item {i}/{len(items)})...")
            access_token, _ = epdata_get_token(epdata_email, epdata_password, epdata_refresh_token)
            _token_ts = time.time()

        asset_id    = item.get("@id")
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        title = clip_for_model(normalizar_texto(item.get("dct:title", "")))
        desc  = clip_for_model(normalizar_texto(item.get("dct:description", "")))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            asset_id,
            "participant":         participant,
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           item.get("dct:title"),
            "description_raw":     item.get("dct:description"),
            "keywords":            item.get("dcat:keyword") or [],
            "content_type":        None,
            "in_series":           None,
            "issued":              item.get("dct:issued"),
            "modified":            item.get("dct:modified"),
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {},
            "spatial":             None,
            "access_rights":       item.get("dct:accessRights"),
            "sample_asset_id":     None,
            "resource_paths":      item.get("landingPage"),
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[EPData] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 8: bitDS (EDC QuerySpec — Balearic Islands Tourism DS)
# ================================================================
def fetch_bitds_catalog() -> List[Dict]:
    """
    Consulta el catálogo EDC de bitDS con POST + QuerySpec, paginando por
    offset/limit. Sin 'limit' el servidor devuelve solo 50 elementos.
    Detiene cuando la página llega vacía o incompleta.
    """
    print("[bitDS] Solicitando catálogo...")
    all_items: List[Dict] = []
    seen_ids = set()
    offset = 0

    while True:
        r = requests.post(
            BITDS_CATALOG_URL,
            headers={"Content-Type": "application/json"},
            json={
                "@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"},
                "@type": "QuerySpec",
                "offset": offset,
                "limit": BITDS_PAGE_SIZE,
            },
            verify=REQ_VERIFY,
            timeout=60,
        )
        r.raise_for_status()

        page_items = r.json()
        if not isinstance(page_items, list) or not page_items:
            break

        # Protección ante un servidor que ignore 'offset' y repita la misma página
        new_items = [it for it in page_items if it.get("@id") not in seen_ids]
        if not new_items:
            break
        seen_ids.update(it.get("@id") for it in new_items)
        all_items.extend(new_items)
        print(f"[bitDS] Página offset={offset}: {len(page_items)} datasets")

        if len(page_items) < BITDS_PAGE_SIZE:
            break

        offset += BITDS_PAGE_SIZE

    print(f"[bitDS] TOTAL datasets obtenidos: {len(all_items)}")
    return all_items


def bitds_participant_did(item: Dict) -> str:
    raw = item.get("dspace:participantId")
    did = raw.get("@id") if isinstance(raw, dict) else raw
    return str(did) if did else ""


def bitds_participant(did: str) -> str:
    """
    'did:web:bitds.eu:participant:aena-datos-abiertos:public:did' -> 'aena-datos-abiertos'
    """
    if not did:
        return "bitds"
    m = re.search(r":participant:([^:]+)", did)
    return m.group(1) if m else did


def bitds_dataset_url(asset_id: str, did: str) -> str:
    """
    Página de detalle del portal: /catalog/<asset_id>?provider=<DID completo>.
    El portal necesita el DID completo (con el nombre corto devuelve 404).
    """
    if not asset_id or not did:
        return BITDS_PORTAL_BASE
    return (
        f"{BITDS_PORTAL_BASE}catalog/{quote(asset_id, safe='')}"
        f"?provider={quote(did, safe='')}"
    )


def bitds_content_type(item: Dict) -> Any:
    for dist in item.get("dcat:distribution") or []:
        if isinstance(dist, dict) and dist.get("contenttype"):
            return dist["contenttype"]
    return None


def indexar_bitds(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE = "bitDS"

    items = fetch_bitds_catalog()
    total_recibidos = len(items)
    print(f"[bitDS] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for item in items:
        if not is_dataset(item):
            continue

        asset_id    = item.get("@id") or item.get("id")
        did         = bitds_participant_did(item)
        participant = bitds_participant(did)
        uid         = f"{asset_id}::{participant}"

        # Título/descripción pueden ser string o dict multilingüe {es, en, ca}
        title_raw = extraer_texto_multilingue(item.get("dct:title"))
        desc_raw  = extraer_texto_multilingue(item.get("dct:description"))

        title = clip_for_model(normalizar_texto(title_raw))
        desc  = clip_for_model(normalizar_texto(desc_raw))

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        keywords = item.get("dcat:keyword") or []
        if not isinstance(keywords, list):
            keywords = [keywords]

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            asset_id,
            "participant":         participant,
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           title_raw,
            "description_raw":     desc_raw,
            "keywords":            keywords,
            "content_type":        bitds_content_type(item),
            "in_series":           item.get("dcat:inSeries") or None,
            "issued":              item.get("dct:issued"),
            "modified":            item.get("dct:modified"),
            "accrual_periodicity": item.get("dct:accrualPeriodicity"),
            "temporal_resolution": item.get("dcat:temporalResolution") or None,
            "temporal":            item.get("dct:temporal") or {},
            "spatial":             item.get("dct:spatial"),
            "access_rights":       item.get("dct:accessRights"),
            "license":             item.get("dct:license"),
            "sample_asset_id":     None,
            "resource_paths":      bitds_dataset_url(asset_id, did),
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[bitDS] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# TASK PRINCIPAL
# ================================================================
def ejecutar_indexacion_clio(**context):
    # ============================================================
    # VARIABLES DE AIRFLOW
    # ============================================================
    clio_qdrant_host    = Variable.get("CLIO_QDRANT_HOST")
    clio_qdrant_api_key = Variable.get("CLIO_QDRANT_API_KEY", default="")
    federated_catalog_host = Variable.get("FEDERATED_CATALOG_HOST")
    limit = int(Variable.get("LIMIT", default="10000"))

    epdata_email         = Variable.get("EPDATA_EMAIL")
    epdata_password      = Variable.get("EPDATA_PSW")
    epdata_refresh_token = Variable.get("EPDATA_REFRESH_TOKEN")

    clio_qdrant_url = f"http://{clio_qdrant_host}:6333"
    fc_query_url    = f"http://{federated_catalog_host}:39195/api/catalog/v1alpha/catalog/query"

    print("=" * 60)
    print("INDEXACIÓN COMPLETA CLIO")
    print("=" * 60)
    print(f"Qdrant CLIO:            {clio_qdrant_url}")
    print(f"Federated Catalog URL:  {fc_query_url}")
    print(f"Limit:                  {limit}")
    print(f"EPData email:           {epdata_email}")
    print(f"Modelo embeddings:      {MODEL_NAME}")
    print(f"Tamaño vector:          {VECTOR_SIZE}")
    print("-" * 60)

    # ============================================================
    # MODELO (se carga una sola vez para todos los indexadores)
    # ============================================================
    torch.cuda.empty_cache()
    print("Inicializando modelo de embeddings...", flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Dispositivo: {device}")

    model = SentenceTransformer(MODEL_NAME, device=device)
    if MODEL_TO_16:
        model.to(torch.float16)

    try:
        global MODEL_MAX_TOKENS
        MODEL_MAX_TOKENS = int(model.get_max_seq_length())
    except Exception:
        MODEL_MAX_TOKENS = 512

    print(f"Modelo cargado. Max tokens: {MODEL_MAX_TOKENS}")

    # Verificación de sanidad: el modelo debe producir vectores de VECTOR_SIZE dims
    test_emb = model.encode(["test"], normalize_embeddings=True)
    actual_size = test_emb.shape[1]
    if actual_size != VECTOR_SIZE:
        raise RuntimeError(
            f"El modelo produce vectores de {actual_size} dims, "
            f"pero VECTOR_SIZE está configurado a {VECTOR_SIZE}. "
            f"Revisa la constante VECTOR_SIZE en el DAG."
        )
    print(f"Verificación de dimensión OK: {actual_size} dims ✓")

    # ============================================================
    # COLECCIONES QDRANT
    # Nota: ensure_qdrant_collection detecta automáticamente si la
    # colección existe con un size incorrecto y la recrea.
    # ============================================================
    print("\nVerificando colecciones en Qdrant CLIO...")
    for col in (COL_TIT, COL_DESC, COL_CAB, COL_CON):
        ensure_qdrant_collection(col, clio_qdrant_url, clio_qdrant_api_key)

    # ============================================================
    # EJECUCIÓN DE CADA INDEXADOR  (continúa aunque uno falle)
    # ============================================================
    resultados = {}

    indexadores = [
        (
            "Heleade",
            lambda: indexar_heleade(model, clio_qdrant_url, clio_qdrant_api_key, fc_query_url, limit),
        ),
        (
            "datos.gob.es",
            lambda: indexar_datosgob(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "VegDS",
            lambda: indexar_vegds(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "AgrospAI",
            lambda: indexar_agrospai(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "NEREIDAS",
            lambda: indexar_nereidas(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "ForestDS",
            lambda: indexar_forestds(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "EPData",
            lambda: indexar_epdata(
                model, clio_qdrant_url, clio_qdrant_api_key,
                epdata_email, epdata_password, epdata_refresh_token,
            ),
        ),
        (
            "bitDS",
            lambda: indexar_bitds(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
    ]

    for nombre, fn in indexadores:
        print(f"\n{'=' * 60}")
        print(f"  INICIANDO INDEXACIÓN: {nombre}")
        print(f"{'=' * 60}")
        try:
            recibidos, indexados = fn()
            resultados[nombre] = {"recibidos": recibidos, "indexados": indexados, "error": None}
            print(f"[{nombre}] ✓ OK — recibidos: {recibidos}, indexados: {indexados}")
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            print(f"\n[{nombre}] ✗ ERROR — {msg}")
            traceback.print_exc()
            resultados[nombre] = {"recibidos": 0, "indexados": 0, "error": msg}

    # ============================================================
    # RESUMEN FINAL
    # ============================================================
    total_recibidos = sum(v["recibidos"] for v in resultados.values())
    total_indexados = sum(v["indexados"] for v in resultados.values())
    espacios_con_error = [k for k, v in resultados.items() if v["error"]]

    print("\n" + "=" * 60)
    print("  RESUMEN FINAL — INDEXACIÓN CLIO")
    print("=" * 60)
    print(f"{'Espacio de datos':<20} {'Recibidos':>10} {'Indexados':>10}  {'Estado'}")
    print("-" * 60)
    for nombre, res in resultados.items():
        estado = f"✗ ERROR: {res['error']}" if res["error"] else "✓ OK"
        print(f"{nombre:<20} {res['recibidos']:>10} {res['indexados']:>10}  {estado}")
    print("-" * 60)
    print(f"{'TOTAL':<20} {total_recibidos:>10} {total_indexados:>10}")
    print("=" * 60)

    if espacios_con_error:
        print(f"\n⚠ Espacios con error: {', '.join(espacios_con_error)}")
    else:
        print("\n✓ Todos los espacios de datos indexados correctamente.")

    return {
        "status": "partial_error" if espacios_con_error else "success",
        "timestamp": str(datetime.utcnow()),
        "total_recibidos": total_recibidos,
        "total_indexados": total_indexados,
        "por_espacio": resultados,
    }


# ================================================================
# DAG DEFINITION
# ================================================================
with DAG(
    dag_id="clio_complete_index",
    start_date=datetime(2024, 2, 16),
    schedule="@monthly",
    catchup=False,
    tags=["initialization", "clio", "indexer"],
) as dag:

    index_task = PythonOperator(
        task_id="ejecutar_indexacion_clio",
        python_callable=ejecutar_indexacion_clio,
    )