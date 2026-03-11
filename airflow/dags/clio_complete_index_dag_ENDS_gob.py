"""
DAG de indexación completa de datasets de CLIO en Qdrant.
Indexa 5 espacios de datos de forma secuencial:
  1. Heleade      (Federated Catalog)
  2. datos.gob.es (Linked Data API)
  3. VegDS        (API pública)
  4. AgrospAI     (Aquarius / Pontus-X)
  5. ENDS         (Espacio Nacional de Datos de Salud — CKAN API v3)

Si uno falla, se loguea el error y se continúa con el resto.
Al final se muestra un resumen total y por espacio de datos.
"""

import re
import time
import traceback
from datetime import datetime
from typing import Any, Dict, List, Tuple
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
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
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

# ENDS — Espacio Nacional de Datos de Salud (instancia CKAN pública)
ENDS_API_BASE    = "https://catalogo.ends.gob.es/api/3/action"
ENDS_PORTAL_BASE = "https://catalogo.ends.gob.es/dataset"
ENDS_PAGE_SIZE   = 100   # filas por página (máx. recomendado en CKAN)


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
    url = f"{qdrant_url}/collections/{name}"
    r = requests.get(url, headers={"api-key": qdrant_api_key}, verify=REQ_VERIFY)

    if r.status_code == 200:
        if DEBUG:
            print(f"[QDRANT] Colección '{name}' ya existe")
        return

    if r.status_code != 404:
        raise RuntimeError(
            f"[QDRANT][ERROR] No se pudo comprobar colección '{name}': "
            f"{r.status_code} {r.text}"
        )

    print(f"[QDRANT] Creando colección '{name}'...")
    body = {
        "write_consistency_factor": 1,
        "vectors": {"size": 384, "distance": "Cosine"},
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
    """
    Retorna (total_recibidos, total_indexados).
    Lanza excepción si algo va mal para que el caller la capture.
    """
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
# ── INDEXADOR 5: ENDS (CKAN API v3) ───────────────────────────
# ================================================================
def fetch_ends_catalog() -> List[Dict]:
    """
    Pagina sobre package_search hasta recuperar todos los datasets del catálogo.
    Devuelve la lista completa de objetos CKAN en bruto.
    """
    print("[ENDS] Solicitando catálogo desde CKAN API v3...")
    all_results: List[Dict] = []
    start = 0

    # Primera llamada: obtenemos el total real para saber cuándo parar
    url = f"{ENDS_API_BASE}/package_search"
    r = requests.get(
        url,
        params={"rows": ENDS_PAGE_SIZE, "start": start},
        timeout=30,
        verify=REQ_VERIFY,
    )
    r.raise_for_status()
    data = r.json()

    if not data.get("success"):
        raise RuntimeError(f"[ENDS] La API devolvió success=false: {data}")

    total = data["result"]["count"]
    page_results = data["result"]["results"]
    all_results.extend(page_results)
    start += len(page_results)
    print(f"[ENDS] Total disponible: {total} — Página 1: {len(page_results)} datasets")

    # Páginas restantes
    page = 2
    while start < total:
        time.sleep(0.2)   # cortesía hacia el servidor público
        r = requests.get(
            url,
            params={"rows": ENDS_PAGE_SIZE, "start": start},
            timeout=30,
            verify=REQ_VERIFY,
        )
        r.raise_for_status()
        data = r.json()

        if not data.get("success"):
            raise RuntimeError(f"[ENDS] La API devolvió success=false en página {page}: {data}")

        page_results = data["result"]["results"]
        if not page_results:
            break   # salvaguarda ante respuesta vacía inesperada

        all_results.extend(page_results)
        start += len(page_results)
        print(f"[ENDS] Página {page}: {len(page_results)} datasets (acumulado: {len(all_results)})")
        page += 1

    print(f"[ENDS] TOTAL datasets obtenidos: {len(all_results)}")
    return all_results


def _ends_extract_tags(tags_raw) -> List[str]:
    """Extrae los nombres de los tags desde la lista de objetos CKAN."""
    if not isinstance(tags_raw, list):
        return []
    return [t["name"] for t in tags_raw if isinstance(t, dict) and t.get("name")]


def _ends_extract_temporal(temporal_coverage_raw) -> Dict:
    """
    Normaliza temporal_coverage (lista de {start, end}) al mismo formato
    que usan otros indexadores: {"start": ..., "end": ...} del primer elemento.
    """
    if not isinstance(temporal_coverage_raw, list) or not temporal_coverage_raw:
        return {}
    first = temporal_coverage_raw[0]
    if not isinstance(first, dict):
        return {}
    return {k: v for k, v in first.items() if v}


def ends_to_dcat(item: Dict, participant_id: str, data_space: str) -> Dict:
    """
    Mapea un objeto CKAN del catálogo ENDS al esquema interno DCAT
    que usan el resto de indexadores.
    Campos extra específicos del ENDS se preservan para el payload de Qdrant.
    """
    return {
        # ── campos estándar del esquema interno ──────────────────
        "@id": item.get("name"),          # slug único y estable
        "@type": "dcat:Dataset",
        "dspace:participantId": participant_id,
        "dataSpace": data_space,
        "dct:title": item.get("title", ""),
        "dct:description": item.get("notes", ""),
        "dct:issued": item.get("issued") or item.get("metadata_created"),
        "dct:modified": item.get("metadata_modified") or item.get("modified"),
        "dct:accrualPeriodicity": item.get("frequency"),
        "dct:temporal": _ends_extract_temporal(item.get("temporal_coverage")),
        "dct:accessRights": item.get("access_rights"),
        "dcat:keyword": _ends_extract_tags(item.get("tags")),
        # ── campos enriquecidos propios del ENDS ─────────────────
        "_ends_id": item.get("id"),                          # UUID interno CKAN
        "_ends_health_category": item.get("health_category", []),
        "_ends_health_theme": item.get("health_theme", []),
        "_ends_theme": item.get("theme", []),
        "_ends_purpose": (item.get("purpose") or [""])[0] if item.get("purpose") else "",
        "_ends_provenance": item.get("provenance", ""),
        "_ends_publisher": (item.get("publisher") or [{}])[0].get("name", ""),
        "_ends_organization": (item.get("organization") or {}).get("title", ""),
        "_ends_language": item.get("language", []),
        "_ends_dcat_type": item.get("dcat_type", ""),
        "_ends_version": item.get("version", ""),
        "_ends_num_records": item.get("number_of_records", ""),
        "_ends_applicable_legislation": item.get("applicable_legislation", []),
    }


def indexar_ends(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE     = "ENDS"
    PARTICIPANT_ID = "ends"

    raw_items = fetch_ends_catalog()
    items = [ends_to_dcat(it, PARTICIPANT_ID, DATA_SPACE) for it in raw_items]
    total_recibidos = len(items)
    print(f"[ENDS] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc = {}, {}

    for item in items:
        asset_id    = item.get("@id")           # slug del dataset
        participant = item.get("dspace:participantId", PARTICIPANT_ID)
        uid         = f"{asset_id}::{participant}"

        # title y notes son strings planos en ENDS, no dicts multilingüe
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
            "identifier": item.get("_ends_id", uid),
            "data_space": DATA_SPACE,
            "title_raw": item.get("dct:title", ""),
            "description_raw": item.get("dct:description", ""),
            "keywords": item.get("dcat:keyword") or [],
            "content_type": item.get("_ends_dcat_type"),
            "in_series": None,
            "issued": item.get("dct:issued"),
            "modified": item.get("dct:modified"),
            "accrual_periodicity": item.get("dct:accrualPeriodicity"),
            "temporal_resolution": None,
            "temporal": item.get("dct:temporal") or {},
            "spatial": None,
            "access_rights": item.get("dct:accessRights"),
            "sample_asset_id": None,
            "resource_paths": f"{ENDS_PORTAL_BASE}/{asset_id}",
            # campos enriquecidos del ENDS
            "health_category": item.get("_ends_health_category"),
            "health_theme": item.get("_ends_health_theme"),
            "theme": item.get("_ends_theme"),
            "purpose": item.get("_ends_purpose"),
            "provenance": item.get("_ends_provenance"),
            "publisher": item.get("_ends_publisher"),
            "organization": item.get("_ends_organization"),
            "language": item.get("_ends_language"),
            "version": item.get("_ends_version"),
            "number_of_records": item.get("_ends_num_records"),
            "applicable_legislation": item.get("_ends_applicable_legislation"),
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[ENDS] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(model, ids, titulos, descripciones, extras_titles, extras_desc, qdrant_url, qdrant_api_key)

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

    clio_qdrant_url = f"http://{clio_qdrant_host}:6333"
    fc_query_url    = f"http://{federated_catalog_host}:39195/api/catalog/v1alpha/catalog/query"

    print("=" * 60)
    print("INDEXACIÓN COMPLETA CLIO")
    print("=" * 60)
    print(f"Qdrant CLIO:            {clio_qdrant_url}")
    print(f"Federated Catalog URL:  {fc_query_url}")
    print(f"Limit:                  {limit}")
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

    # ============================================================
    # COLECCIONES QDRANT
    # ============================================================
    print("\nVerificando colecciones en Qdrant CLIO...")
    for col in (COL_TIT, COL_DESC, COL_CAB, COL_CON):
        ensure_qdrant_collection(col, clio_qdrant_url, clio_qdrant_api_key)

    # ============================================================
    # EJECUCIÓN DE CADA INDEXADOR  (continúa aunque uno falle)
    # ============================================================
    resultados = {}  # data_space -> {"recibidos": int, "indexados": int, "error": str|None}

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
            "ENDS",
            lambda: indexar_ends(model, clio_qdrant_url, clio_qdrant_api_key),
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
    max_active_runs=1,
    tags=["initialization", "clio", "indexer"],
) as dag:

    index_task = PythonOperator(
        task_id="ejecutar_indexacion_clio",
        python_callable=ejecutar_indexacion_clio,
    )