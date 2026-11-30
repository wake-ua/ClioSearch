"""
DAG de indexación completa de datasets de CLIO en Qdrant.
Indexa 13 espacios de datos de forma secuencial:
  1. Heleade      (Federated Catalog)
  2. datos.gob.es (Linked Data API)
  3. VegDS        (API pública)
  4. AgrospAI     (Ocean Node de AgrospAI / Ocean Enterprise)
  5. NEREIDAS     (EDC Catalog API — Espacio de Datos Marinos, UM)
  6. ForestDS     (ArcGIS Hub DCAT-AP 3.0 — CTFC)
  7. EPData       (DCAT-AP/JSON-LD — Europa Press, acceso con Bearer token)
  8. bitDS        (EDC QuerySpec — Balearic Islands Tourism Data Space)
  9. RAISE        (Dataset Marketplace — API pública JSON, sin auth)
 10. EOSC4Cancer  (MOLGENIS Catalogue — GraphQL público: biobancos, registros, cohortes)
 11. LDS          (Language Data Space — EDC Federated Catalog: corpus y recursos léxicos)
 12. CEADS        (Common European Agricultural Data Space — catálogo DCAT-AP público)
 13. Europeana    (Search + Entity API — una entrada por institución titular; requiere API key)

Si uno falla, se loguea el error y se continúa con el resto.
Tras indexar cada espacio, se borran de Qdrant sus datasets que ya no están en
el catálogo (ver LIMPIEZA DE DATASETS OBSOLETOS), salvo caídas bruscas del
catálogo (freno de seguridad) o si el indexador ha fallado.
Al final se muestra un resumen total y por espacio de datos.
"""

import os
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
    "e05068001-emisiones-nacionales-de-gases-de-efecto-invernadero-gei-serie-1990-2024",
]

VEGDS_CATALOG_URL  = "https://api.vegds.celtiberian.es/catalogs"
VEGDS_PORTAL_BASE  = "https://vegds.celtiberian.es/marketplace"
VEGDS_EXPECTED_ORIGIN = "VegDS"

# AgrospAI migró a Ocean Enterprise (nov. 2026): el portal solo acepta DIDs
# "did:ope:" y lee el catálogo de su propio Ocean Node, no del Aquarius de Pontus-X.
AGROSPAI_QUERY_URL    = "https://ocean-node.agrospai.udl.cat/api/aquarius/assets/metadata/query"
AGROSPAI_PORTAL_BASE  = "https://portal.agrospai.udl.cat/asset"
AGROSPAI_TAG          = "agrospai"
AGROSPAI_PAGE_SIZE    = 2000   # el nodo ignora "from": se pide todo de una vez

HELEADE_PORTAL_BASE = "https://dataspace.heleade.iuii.ua.es"
# API pública del portal: da el proveedor real de cada asset ("provider-ebird"...),
# que el enlace /catalog/<id>?provider=<...> necesita. Con "heleade" la página falla.
HELEADE_PORTAL_ASSETS_API = f"{HELEADE_PORTAL_BASE}/api/catalog/assets"

NEREIDAS_CATALOG_URL  = "https://nereidas.um.es/api/v1/edc/public/catalog"
NEREIDAS_PORTAL_BASE  = "https://nereidas.um.es/catalogo"
# El portal no tiene página pública por dataset. La más cercana es el perfil
# público del proveedor, que lista sus datasets: /perfil/<participant_id>.
NEREIDAS_PROFILE_BASE = "https://nereidas.um.es/perfil"

FORESTDS_DCAT_URL    = "https://forestds-ctfc.hub.arcgis.com/api/feed/dcat-ap/3.0.0.json"
FORESTDS_ITEMS_URL   = "https://www.arcgis.com/sharing/rest/content/items/{item_id}"
FORESTDS_PORTAL_BASE = "https://forestds-ctfc.hub.arcgis.com"

EPDATA_API_BASE      = "https://api.epdata.es"
EPDATA_PORTAL_BASE   = "https://www.epdata.es"
EPDATA_USER_AGENT    = "CLIO-Indexer/1.0 (iuii.ua.es)"

BITDS_CATALOG_URL    = "https://www.bitds.eu/api/catalog/query-dcat/datasets"
BITDS_PORTAL_BASE    = "https://www.bitds.eu/"
BITDS_PAGE_SIZE      = 100

RAISE_MARKETPLACE_URL = "https://api.portal.raise-science.eu/dataset/marketplace"
RAISE_PORTAL_BASE     = "https://portal.raise-science.eu/dataset-marketplace"
RAISE_PAGE_SIZE       = 100
RAISE_MIN_DESC_CHARS  = 50

EOSC4CANCER_GRAPHQL_URL = "https://molgeniscatalogue.org/catalogue/graphql"
EOSC4CANCER_PORTAL_BASE = "https://molgeniscatalogue.org/EOSC4Cancer/collections"
EOSC4CANCER_NETWORKS    = ["EOSC4Cancer", "EOSC4Cancer Use Cases"]

LDS_SEARCH_URL   = "https://ldssetup.ilsp.gr/fc/search"
LDS_PORTAL_BASE  = "https://language-data-space.eu/catalogue/view-offer"
LDS_LR_TYPES     = {"corpus", "lexical/conceptual resource"}   # sin modelos ni herramientas
LDS_MAX_PAGES    = 200                                         # 20 ofertas/página (fijo en el servidor)

CEADS_CATALOG_URL = "https://ceads.eu/api/v1/catalog"
CEADS_PORTAL_BASE = "https://ceads.eu/explore/datasets"

# Europeana (una entrada por institución; clave en la Variable EUROPEANA_API_KEY
# o, en local, en la variable de entorno del mismo nombre)
EUROPEANA_SEARCH_URL   = "https://api.europeana.eu/record/v2/search.json"
EUROPEANA_PORTAL_SEARCH = "https://www.europeana.eu/en/search"
EUROPEANA_MIN_OBJECTS  = 10      # instituciones más pequeñas no se indexan
EUROPEANA_MAX_FAIL_RATIO = 0.05  # si fallan más instituciones, se aborta (evita limpiezas parciales)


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

    # Solo se registra si TODO el upsert ha ido bien (si algo falla, salta la
    # excepción antes y ese espacio no se limpia en esta ejecución).
    for uid in ids:
        data_space = (extras_titles.get(uid) or {}).get("data_space")
        if data_space:
            UIDS_INDEXADOS.setdefault(data_space, set()).add(uid)


# ================================================================
# LIMPIEZA DE DATASETS OBSOLETOS
# ================================================================
# Cada ejecución borra de Qdrant los puntos de un espacio de datos que ya no
# aparecen en su catálogo (dataset retirado, o proveedor de un catálogo
# federado que ya no publica la oferta). Así CLIO no enseña enlaces rotos.
#
# Freno de seguridad: si el catálogo devuelve menos del CLEANUP_MIN_RATIO de
# lo que hay en Qdrant, se asume una caída temporal y NO se borra nada.
# Para forzar la limpieza de un espacio concreto (cuando se sabe que la
# bajada es real) se puede poner su nombre en la Variable de Airflow
# CLIO_CLEANUP_FORCE (separados por comas, p.ej. "LDS,RAISE").
CLEANUP_MIN_RATIO = 0.5
CLEANUP_COLLECTIONS = (COL_TIT, COL_DESC)
UIDS_INDEXADOS: Dict[str, set] = {}


def qdrant_ids_por_data_space(collection: str, data_space: str, qdrant_url: str, qdrant_api_key: str) -> set:
    """Todos los ids de punto de una colección con payload data_space == data_space."""
    ids, offset = set(), None
    while True:
        body = {
            "filter": {"must": [{"key": "data_space", "match": {"value": data_space}}]},
            "limit": 1000,
            "with_payload": False,
            "with_vector": False,
        }
        if offset is not None:
            body["offset"] = offset
        r = requests.post(
            f"{qdrant_url}/collections/{collection}/points/scroll",
            headers={"Content-Type": "application/json", "api-key": qdrant_api_key},
            json=body,
            verify=REQ_VERIFY,
            timeout=120,
        )
        if r.status_code != 200:
            raise RuntimeError(f"[QDRANT][ERROR] scroll {collection}: {r.status_code} {r.text}")
        result = r.json().get("result") or {}
        ids.update(str(p["id"]) for p in result.get("points") or [])
        offset = result.get("next_page_offset")
        if offset is None:
            return ids


def qdrant_delete_ids(collection: str, ids: List[str], qdrant_url: str, qdrant_api_key: str):
    for i in range(0, len(ids), 1000):
        r = requests.post(
            f"{qdrant_url}/collections/{collection}/points/delete?wait=true",
            headers={"Content-Type": "application/json", "api-key": qdrant_api_key},
            json={"points": ids[i:i + 1000]},
            verify=REQ_VERIFY,
            timeout=120,
        )
        if r.status_code not in (200, 202):
            raise RuntimeError(f"[QDRANT][ERROR] delete {collection}: {r.status_code} {r.text}")


def limpiar_obsoletos(
    data_space: str,
    uids_actuales: set,
    qdrant_url: str,
    qdrant_api_key: str,
    forzar: bool = False,
) -> Tuple[int, str]:
    """
    Borra los puntos de `data_space` que no están en `uids_actuales`.
    Devuelve (nº de datasets eliminados, aviso). Si el aviso no está vacío,
    no se ha borrado nada.
    """
    if not uids_actuales:
        return 0, "catálogo vacío: no se limpia"

    esperados = {str(uuid5(NAMESPACE_DNS, uid)) for uid in uids_actuales}
    existentes = qdrant_ids_por_data_space(COL_TIT, data_space, qdrant_url, qdrant_api_key)
    obsoletos_tit = existentes - esperados
    if not obsoletos_tit:
        return 0, ""

    if not forzar and len(esperados) < CLEANUP_MIN_RATIO * len(existentes):
        return 0, (
            f"freno de seguridad: el catálogo trae {len(esperados)} y en Qdrant hay "
            f"{len(existentes)} (< {CLEANUP_MIN_RATIO:.0%}); no se borran "
            f"{len(obsoletos_tit)} obsoletos. Si la bajada es real, añade "
            f"'{data_space}' a la Variable CLIO_CLEANUP_FORCE."
        )

    for collection in CLEANUP_COLLECTIONS:
        if collection == COL_TIT:
            obsoletos = obsoletos_tit
        else:
            obsoletos = qdrant_ids_por_data_space(collection, data_space, qdrant_url, qdrant_api_key) - esperados
        if obsoletos:
            qdrant_delete_ids(collection, sorted(obsoletos), qdrant_url, qdrant_api_key)
            print(f"[LIMPIEZA] {data_space}: {len(obsoletos)} puntos obsoletos eliminados de '{collection}'")

    return len(obsoletos_tit), ""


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


HELEADE_PARTICIPANT_KEYS = ("dspace:participantId", "participantId", "edc:participantId")


def iter_heleade_datasets(catalog_obj, participant: str = None):
    """
    Recorre la respuesta del Federated Catalog y devuelve (dataset, participantId).
    El participantId del proveedor está en el bloque del catálogo, no en cada
    dataset, así que se hereda del catálogo que lo contiene.
    """
    if isinstance(catalog_obj, list):
        for block in catalog_obj:
            yield from iter_heleade_datasets(block, participant)
        return
    if not isinstance(catalog_obj, dict):
        return
    for key in HELEADE_PARTICIPANT_KEYS:
        if catalog_obj.get(key):
            participant = extract_text(catalog_obj[key])
            break
    ds = catalog_obj.get("dcat:dataset")
    for it in (ds if isinstance(ds, list) else [ds] if isinstance(ds, dict) else []):
        yield it, participant
    sub = catalog_obj.get("dcat:catalog")
    if sub:
        yield from iter_heleade_datasets(sub, participant)


def fetch_heleade_portal_providers() -> Dict[str, str]:
    """asset_id -> proveedor según el portal de Heleade (vacío si el portal falla)."""
    try:
        r = requests.post(
            HELEADE_PORTAL_ASSETS_API,
            json={"offset": 0, "limit": 5000, "provider_list": [], "keyword_list": []},
            timeout=60,
            verify=REQ_VERIFY,
        )
        r.raise_for_status()
        assets = r.json().get("assets") or []
        return {a["id"]: a["id_provider_connection"] for a in assets
                if a.get("id") and a.get("id_provider_connection")}
    except Exception as e:
        print(f"[Heleade] AVISO: no se pudo leer el portal para los proveedores: {e}")
        return {}


def indexar_heleade(model, qdrant_url: str, qdrant_api_key: str, fc_query_url: str, limit: int) -> Tuple[int, int]:
    DATA_SPACE = "Heleade"
    PARTICIPANT_ID = "heleade"

    catalog = fetch_heleade_catalog(fc_query_url, limit)
    pares = list(iter_heleade_datasets(catalog))
    items = [it for it, _ in pares]
    participante_catalogo = {id(it): p for it, p in pares}
    proveedores_portal = fetch_heleade_portal_providers()
    total_recibidos = len(items)
    print(f"[Heleade] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc = {}, {}

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        asset_id    = item.get("@id") or item.get("id")
        participant = (proveedores_portal.get(asset_id)
                       or item.get("dspace:participantId")
                       or participante_catalogo.get(id(item))
                       or PARTICIPANT_ID)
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
            if participant != PARTICIPANT_ID
            else f"{HELEADE_PORTAL_BASE}/catalog"   # sin proveedor la ficha no carga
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

    sin_proveedor = sum(1 for u in ids if u.endswith(f"::{PARTICIPANT_ID}"))
    print(f"[Heleade] Datasets válidos: {len(ids)} (sin proveedor conocido: {sin_proveedor})")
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
        try:
            raw_items.append(fetch_datos_gob_dataset(ds_id))
        except Exception as e:
            # Un dataset renombrado/retirado no debe tumbar todo el espacio
            print(f"[datos.gob.es] ⚠ Se omite {ds_id}: {e}")
    if not raw_items:
        raise RuntimeError("[datos.gob.es] No se pudo obtener ningún dataset")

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
    """
    Datasets de AgrospAI en su Ocean Node (DDO v5, ids "did:ope:").
    Devuelve los DDO tal cual. Los campos útiles están en credentialSubject.
    """
    print("[AgrospAI] Solicitando catálogo al Ocean Node de AgrospAI...")
    body = {
        "size": AGROSPAI_PAGE_SIZE,
        "query": {
            "bool": {
                "must": [
                    {"term": {"credentialSubject.metadata.type": "dataset"}},
                    {"term": {"credentialSubject.metadata.tags": AGROSPAI_TAG}},
                ],
                "filter": [{"term": {"indexedMetadata.purgatory.state": False}}],
            }
        },
    }
    r = requests.post(AGROSPAI_QUERY_URL, json=body, verify=REQ_VERIFY, timeout=60)
    r.raise_for_status()
    data = r.json()
    ddos = data[0].get("results", []) if isinstance(data, list) and data else []

    if len(ddos) >= AGROSPAI_PAGE_SIZE:
        raise RuntimeError(
            f"[AgrospAI] El nodo devolvió {len(ddos)} assets (= AGROSPAI_PAGE_SIZE). "
            "Puede haber más: sube AGROSPAI_PAGE_SIZE."
        )

    validos = []
    for d in ddos:
        did = d.get("id") or ""
        nft_state = (d.get("indexedMetadata") or {}).get("nft", {}).get("state", 0)
        if not did.startswith("did:ope:") or nft_state != 0:
            continue   # formato antiguo o NFT desactivado: el portal no lo muestra
        validos.append(d)

    print(f"[AgrospAI] TOTAL datasets obtenidos: {len(validos)} (de {len(ddos)})")
    return validos


def _ocean_text(x: Any) -> str:
    """En DDO v5 los textos pueden venir como {"@value": ..., "@language": ...}."""
    if isinstance(x, dict):
        return str(x.get("@value") or x.get("value") or "").strip()
    return extract_text(x)


def agrospai_to_dcat(ddo: Dict, participant_id: str, data_space: str) -> Dict:
    meta = (ddo.get("credentialSubject") or {}).get("metadata") or {}
    lic = meta.get("license")
    if isinstance(lic, dict):
        lic = lic.get("name")
    return {
        "@id": ddo.get("id"),
        "@type": "dcat:Dataset",
        "dspace:participantId": participant_id,
        "dataSpace": data_space,
        "dct:title": meta.get("name"),
        "dct:description": _ocean_text(meta.get("description")),
        "dct:issued": meta.get("created"),
        "dct:modified": meta.get("updated"),
        "dct:accrualPeriodicity": None,
        "dct:temporal": None,
        "dct:accessRights": lic,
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
            "resource_paths":      (f"{NEREIDAS_PROFILE_BASE}/{participant}"
                                    if str(participant).startswith("did:")
                                    else NEREIDAS_PORTAL_BASE),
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
# ── INDEXADOR 9: RAISE (Dataset Marketplace — API pública JSON)
# ================================================================
# API no documentada: es la que usa el propio portal (Angular) para el
# marketplace público. Si cambia, este indexador fallará y el resto seguirá.
RAISE_JUNK_TITLE = re.compile(r"\b(test\w*|demo|dummy|trial|prova|try)\b", re.I)
RAISE_JUNK_DESC  = re.compile(r"lore[mr] ipsum", re.I)


def fetch_raise_catalog() -> List[Dict]:
    """
    Recorre el marketplace público de RAISE paginando con skip/take.
    Detiene cuando la página llega vacía, incompleta o repetida.
    """
    print("[RAISE] Solicitando catálogo...")
    all_items: List[Dict] = []
    seen_ids = set()
    skip = 0

    while True:
        r = requests.get(
            RAISE_MARKETPLACE_URL,
            params={"searchQuery": "", "skip": skip, "take": RAISE_PAGE_SIZE},
            verify=REQ_VERIFY,
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        if not data.get("success", True):
            raise RuntimeError(f"RAISE API error: {data.get('error')}")

        page_items = data.get("successObject") or []
        if not isinstance(page_items, list) or not page_items:
            break

        new_items = [it for it in page_items if it.get("id") not in seen_ids]
        if not new_items:
            break
        seen_ids.update(it.get("id") for it in new_items)
        all_items.extend(new_items)
        print(f"[RAISE] Página skip={skip}: {len(page_items)} datasets")

        if len(page_items) < RAISE_PAGE_SIZE:
            break

        skip += RAISE_PAGE_SIZE

    print(f"[RAISE] TOTAL datasets obtenidos: {len(all_items)}")
    return all_items


def raise_is_junk(title: str, desc: str) -> bool:
    """Descarta datasets de prueba (test/demo/lorem ipsum) y sin descripción útil."""
    return bool(
        RAISE_JUNK_TITLE.search(title)
        or RAISE_JUNK_DESC.search(desc)
        or len(desc) < RAISE_MIN_DESC_CHARS
    )


def raise_name(value: Any) -> Any:
    """{'id': 1, 'name': 'HealthSciences'} -> 'HealthSciences'"""
    if isinstance(value, dict):
        return value.get("name")
    return value or None


def indexar_raise(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE = "RAISE"

    items = fetch_raise_catalog()
    total_recibidos = len(items)
    print(f"[RAISE] Assets recibidos: {total_recibidos}")

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}
    descartados = 0

    for item in items:
        asset_id = item.get("id")
        if not asset_id:
            continue

        title_raw = (item.get("title") or "").strip()
        desc_raw  = (item.get("description") or "").strip()

        if raise_is_junk(title_raw, desc_raw):
            descartados += 1
            continue

        title = clip_for_model(normalizar_texto(title_raw))
        desc  = clip_for_model(normalizar_texto(desc_raw))
        if not title and not desc:
            continue

        participant = (item.get("creator") or "").strip() or "raise"
        uid = f"{asset_id}::raise"
        category = raise_name(item.get("category"))
        access = "Access request required" if item.get("isAccessRequestRequired") else "Login required"

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            asset_id,
            "participant":         participant,
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           title_raw,
            "description_raw":     desc_raw,
            "keywords":            [category] if category else [],
            "content_type":        item.get("extension") or None,
            "in_series":           None,
            "issued":              item.get("uploaded"),
            "modified":            item.get("uploaded"),
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {},
            "spatial":             None,
            "access_rights":       access,
            "license":             item.get("license"),
            "language":            item.get("language"),
            "sample_asset_id":     None,
            "resource_paths":      f"{RAISE_PORTAL_BASE}/{quote(str(asset_id), safe='')}",
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[RAISE] Descartados (prueba/sin descripción): {descartados}")
    print(f"[RAISE] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 10: EOSC4Cancer (MOLGENIS Catalogue — GraphQL público)
# ================================================================
# Los recursos son biobancos, registros y cohortes (colecciones), no ficheros
# descargables: el acceso a los datos se solicita a cada recurso.
EOSC4CANCER_QUERY = """
query ($networks: [String]) {
  Networks(filter: {id: {equals: $networks}}) {
    id
    dataResources {
      id name acronym website description keywords issued mg_updatedOn
      type { name }
      countries { name }
      accessRights { name }
      publisher { id }
    }
  }
}
"""


def fetch_eosc4cancer_catalog() -> List[Dict]:
    """Recursos de las redes EOSC4Cancer en el catálogo MOLGENIS (sin duplicados)."""
    print("[EOSC4Cancer] Solicitando catálogo...")
    r = requests.post(
        EOSC4CANCER_GRAPHQL_URL,
        json={"query": EOSC4CANCER_QUERY, "variables": {"networks": EOSC4CANCER_NETWORKS}},
        verify=REQ_VERIFY,
        timeout=120,
    )
    r.raise_for_status()
    data = r.json()
    if data.get("errors"):
        raise RuntimeError(f"EOSC4Cancer GraphQL error: {data['errors'][:2]}")

    resources: Dict[str, Dict] = {}
    for network in (data.get("data") or {}).get("Networks") or []:
        items = network.get("dataResources") or []
        print(f"[EOSC4Cancer] Red '{network.get('id')}': {len(items)} recursos")
        for item in items:
            if item.get("id"):
                resources.setdefault(item["id"], item)

    print(f"[EOSC4Cancer] TOTAL recursos obtenidos: {len(resources)}")
    return list(resources.values())


def eosc4cancer_names(values: Any) -> List[str]:
    """[{'name': 'Biobank'}, ...] -> ['Biobank', ...]"""
    if isinstance(values, dict):
        values = [values]
    return [v["name"] for v in values or [] if isinstance(v, dict) and v.get("name")]


def eosc4cancer_country(name: str) -> str:
    """'Netherlands (the)' -> 'Netherlands'"""
    if name.startswith("United Kingdom"):
        return "United Kingdom"
    return re.sub(r"\s*\(the\)$", "", name)


def indexar_eosc4cancer(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE = "EOSC4Cancer"

    items = fetch_eosc4cancer_catalog()
    total_recibidos = len(items)

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for item in items:
        asset_id  = item["id"]
        title_raw = (item.get("name") or asset_id).strip()
        acronym   = (item.get("acronym") or "").strip()
        if acronym and acronym.lower() not in title_raw.lower():
            title_raw = f"{title_raw} ({acronym})"
        desc_raw  = (item.get("description") or "").strip()

        title = clip_for_model(normalizar_texto(title_raw))
        desc  = clip_for_model(normalizar_texto(desc_raw))
        if not title and not desc:
            continue

        countries = [eosc4cancer_country(c) for c in eosc4cancer_names(item.get("countries"))]
        types     = eosc4cancer_names(item.get("type"))
        raw_kw    = item.get("keywords") or []
        if isinstance(raw_kw, str):
            raw_kw = re.split(r"[;,]", raw_kw)
        keywords  = types + [str(k).strip() for k in raw_kw if str(k).strip()]
        publisher = (item.get("publisher") or {}).get("id")
        access    = eosc4cancer_names(item.get("accessRights"))

        uid = f"{asset_id}::eosc4cancer"
        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            asset_id,
            "participant":         publisher or (", ".join(countries) if countries else "EOSC4Cancer"),
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           title_raw,
            "description_raw":     desc_raw,
            "keywords":            keywords,
            "content_type":        types[0] if types else None,
            "in_series":           None,
            "issued":              item.get("issued"),
            "modified":            item.get("mg_updatedOn"),
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {},
            "spatial":             countries or None,
            "access_rights":       access[0] if access else None,
            "license":             None,
            "website":             item.get("website"),
            "sample_asset_id":     None,
            "resource_paths":      f"{EOSC4CANCER_PORTAL_BASE}/{quote(asset_id, safe='')}",
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[EOSC4Cancer] Recursos válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 11: Language Data Space (EDC Federated Catalog — búsqueda pública)
# ================================================================
# Es la API que usa el "LDS Central Catalogue" (language-data-space.eu/catalogue).
# Solo se indexan corpus y recursos léxicos (no modelos ni herramientas).
LDS_JUNK_DESC  = re.compile(r"^\s*(test\b|demo\s*$)|lore[mr] ipsum", re.I)
# "Test Set" es un conjunto de evaluación legítimo, no un registro de prueba
LDS_JUNK_TITLE = re.compile(r"\b(demo|dummy)\b|\btest\b(?!\s+set)", re.I)


def fetch_lds_catalog() -> List[Dict]:
    """Recorre el buscador del Federated Catalog del LDS (page=1,2,...; 20 por página)."""
    print("[LDS] Solicitando catálogo...")
    all_items: List[Dict] = []
    seen_ids = set()
    total = None

    for page in range(1, LDS_MAX_PAGES + 1):
        r = requests.get(LDS_SEARCH_URL, params={"page": page}, verify=REQ_VERIFY, timeout=60)
        r.raise_for_status()
        hits = (r.json().get("hits") or {})
        if total is None:
            total = (hits.get("total") or {}).get("value")
        page_items = [h.get("_source") or {} for h in hits.get("hits") or []]

        new_items = [it for it in page_items if it.get("id") and it["id"] not in seen_ids]
        if not new_items:
            break
        seen_ids.update(it["id"] for it in new_items)
        all_items.extend(new_items)
        print(f"[LDS] Página {page}: {len(page_items)} ofertas")

        if total is not None and len(all_items) >= total:
            break

    print(f"[LDS] TOTAL ofertas obtenidas: {len(all_items)} (el servidor declara {total})")
    return all_items


def lds_text(values: Any, preferidas=("en", "es")) -> str:
    """[{'value': '...', 'language': 'en'}, ...] -> texto en el idioma preferido."""
    if isinstance(values, str):
        return values.strip()
    if not isinstance(values, list):
        return ""
    textos = {
        (v.get("language") or ""): str(v.get("value") or "").strip()
        for v in values if isinstance(v, dict)
    }
    for lang in preferidas:
        if textos.get(lang):
            return textos[lang]
    return next((t for t in textos.values() if t), "")


def lds_keywords(values: Any) -> List[str]:
    out = []
    for v in values or []:
        kw = v.get("value") if isinstance(v, dict) else v
        if kw and str(kw).strip() and str(kw).strip() not in out:
            out.append(str(kw).strip())
    return out


def indexar_lds(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE = "LDS"

    items = fetch_lds_catalog()
    total_recibidos = len(items)

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}
    otros_tipos = descartados = 0

    for item in items:
        lr_type = (item.get("lrType") or "").strip().lower()
        if lr_type not in LDS_LR_TYPES:
            otros_tipos += 1
            continue

        offer_id  = item["id"]
        title_raw = lds_text(item.get("name"))
        desc_raw  = lds_text(item.get("description"))
        if LDS_JUNK_DESC.search(desc_raw) or LDS_JUNK_TITLE.search(title_raw):
            descartados += 1
            continue

        title = clip_for_model(normalizar_texto(title_raw))
        desc  = clip_for_model(normalizar_texto(desc_raw))
        if not title and not desc:
            continue

        languages = [l for l in item.get("dctLanguage") or [] if isinstance(l, str)]
        keywords  = list(dict.fromkeys([lr_type] + languages + lds_keywords(item.get("keyword"))))
        media     = [m for m in item.get("mediaType") or [] if isinstance(m, str)]
        created   = _epoch_ms_to_iso(item.get("createdAt"))

        uid = f"{offer_id}::lds"
        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            item.get("assetId") or offer_id,
            "participant":         "Language Data Space",
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           title_raw,
            "description_raw":     desc_raw,
            "keywords":            keywords,
            "content_type":        ", ".join(media) or None,
            "in_series":           None,
            "issued":              created,
            "modified":            created,
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {},
            "spatial":             None,
            "access_rights":       item.get("accessPolicyTitle"),
            "license":             item.get("contractPolicyTitle"),
            "language":            languages or None,
            "lr_type":             lr_type,
            "sample_asset_id":     None,
            "resource_paths":      f"{LDS_PORTAL_BASE}/{quote(offer_id, safe='')}",
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[LDS] Omitidos por tipo (modelos/herramientas): {otros_tipos}")
    print(f"[LDS] Descartados (prueba): {descartados}")
    print(f"[LDS] Recursos válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)


# ================================================================
# ── INDEXADOR 12: CEADS (Common European Agricultural Data Space — DCAT-AP)
# ================================================================
# Catálogo DCAT-AP (JSON-LD) en una sola petición. CEADS no guarda los datos:
# la ficha remite al proveedor / iniciativa. Como dct:description repite el
# título, se compone una descripción con sector, proveedor y país para que la
# búsqueda semántica tenga algo más de contexto.
EU_COUNTRY_NAMES = {
    "AUT": "Austria", "BEL": "Belgium", "BGR": "Bulgaria", "HRV": "Croatia", "CYP": "Cyprus",
    "CZE": "Czechia", "DNK": "Denmark", "EST": "Estonia", "FIN": "Finland", "FRA": "France",
    "DEU": "Germany", "GRC": "Greece", "HUN": "Hungary", "IRL": "Ireland", "ITA": "Italy",
    "LVA": "Latvia", "LTU": "Lithuania", "LUX": "Luxembourg", "MLT": "Malta", "NLD": "Netherlands",
    "POL": "Poland", "PRT": "Portugal", "ROU": "Romania", "SVK": "Slovakia", "SVN": "Slovenia",
    "ESP": "Spain", "SWE": "Sweden", "NOR": "Norway", "CHE": "Switzerland", "GBR": "United Kingdom",
}
HVD_REGULATION = "http://data.europa.eu/eli/reg_impl/2023/138/oj"   # High-value datasets


def fetch_ceads_catalog() -> List[Dict]:
    print("[CEADS] Solicitando catálogo DCAT-AP...")
    r = requests.get(
        CEADS_CATALOG_URL,
        headers={"Accept": "application/ld+json"},
        verify=REQ_VERIFY,
        timeout=60,
    )
    r.raise_for_status()
    items = r.json().get("dcat:dataset") or []
    if isinstance(items, dict):
        items = [items]
    print(f"[CEADS] TOTAL datasets obtenidos: {len(items)}")
    return items


def jsonld_value(v: Any) -> str:
    """{'@value': 'x'} | [{'@value': 'x'}] | 'x' -> 'x'"""
    if isinstance(v, list):
        v = v[0] if v else None
    if isinstance(v, dict):
        v = v.get("@value") or v.get("@id")
    return str(v).strip() if v else ""


def jsonld_list(v: Any) -> List[Any]:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def indexar_ceads(model, qdrant_url: str, qdrant_api_key: str) -> Tuple[int, int]:
    DATA_SPACE = "CEADS"

    items = fetch_ceads_catalog()
    total_recibidos = len(items)

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for item in items:
        slug      = jsonld_value(item.get("dct:identifier"))
        page_url  = item.get("@id") or (f"{CEADS_PORTAL_BASE}/{quote(slug, safe='')}" if slug else "")
        if not slug and not page_url:
            continue
        slug = slug or page_url.rstrip("/").rsplit("/", 1)[-1]

        title_raw = jsonld_value(item.get("dct:title"))
        desc_raw  = jsonld_value(item.get("dct:description"))
        publisher = jsonld_value((item.get("dct:publisher") or {}).get("foaf:name")) if isinstance(item.get("dct:publisher"), dict) else ""
        sectors   = [jsonld_value(k) for k in jsonld_list(item.get("dcat:keyword")) if jsonld_value(k)]
        countries = [
            EU_COUNTRY_NAMES.get(c.rsplit("/", 1)[-1], c.rsplit("/", 1)[-1])
            for c in (jsonld_value(s) for s in jsonld_list(item.get("dct:spatial"))) if c
        ]
        legislation = [jsonld_value(l) for l in jsonld_list(item.get("dcatap:applicableLegislation"))]
        high_value  = HVD_REGULATION in legislation

        # Descripción compuesta si la original solo repite el título
        if not desc_raw or desc_raw.lower() == title_raw.lower():
            partes = [f"{title_raw}: agricultural dataset listed in the Common European Agricultural Data Space (CEADS)"]
            if sectors:
                partes.append(f"Sector: {', '.join(sectors)}")
            if publisher:
                partes.append(f"Provider: {publisher}")
            if countries:
                partes.append(f"Country: {', '.join(countries)}")
            if high_value:
                partes.append("High-value dataset")
            desc_index = ". ".join(partes) + "."
        else:
            desc_index = desc_raw

        title = clip_for_model(normalizar_texto(title_raw))
        desc  = clip_for_model(normalizar_texto(desc_index))
        if not title and not desc:
            continue

        uid = f"{slug}::ceads"
        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            slug,
            "participant":         publisher or "CEADS",
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           title_raw,
            "description_raw":     desc_index,
            "keywords":            sectors + (["High-value"] if high_value else []),
            "content_type":        None,
            "in_series":           None,
            "issued":              None,
            "modified":            jsonld_value(item.get("dct:modified")) or None,
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {},
            "spatial":             countries or None,
            "access_rights":       None,
            "license":             None,
            "applicable_legislation": legislation or None,
            "sample_asset_id":     None,
            "resource_paths":      page_url,
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[CEADS] Datasets válidos: {len(ids)}")
    indexar_en_qdrant(
        model, ids, titulos, descripciones,
        extras_titles, extras_desc,
        qdrant_url, qdrant_api_key,
    )

    return total_recibidos, len(ids)

# ================================================================
# 13. EUROPEANA  (una entrada por institución)
# ================================================================
# Europeana agrega ~63 M de fichas de objetos (cuadros, fotos, libros…) de
# museos, bibliotecas y archivos. Indexarlos uno a uno ahogaría al resto de
# espacios, así que se indexa una entrada por INSTITUCIÓN titular
# (DATA_PROVIDER), p. ej. "Museo Galileo – Istituto e Museo di Storia della
# Scienza": "esta institución tiene material sobre X".
#   - Lista de instituciones: faceta DATA_PROVIDER (1 petición). Solo cuenta
#     los objetos de los que la institución es titular, así que los
#     agregadores puros (Hispana, Deutsche Digitale Bibliothek…) no aparecen.
#   - Fichas de organización (Entity API, ~56 peticiones): nombre original,
#     descripción y la página de la institución en Europeana.
#   - 1 petición por institución: facetas (tipo, país, licencia, idioma,
#     años) + títulos de ejemplo para componer la descripción.
# "View dataset" abre la página de la institución en Europeana.
EUROPEANA_ENTITY_SEARCH_URL = "https://api.europeana.eu/entity/search"
EUROPEANA_ORG_PAGE = "https://www.europeana.eu/en/collections/organisation"
EUROPEANA_TYPE_LABELS = {
    "IMAGE": "images", "TEXT": "texts", "SOUND": "sound recordings",
    "VIDEO": "videos", "3D": "3D objects",
}
EUROPEANA_LANG_NAMES = {
    "bg": "Bulgarian", "ca": "Catalan", "cs": "Czech", "da": "Danish", "de": "German",
    "el": "Greek", "en": "English", "es": "Spanish", "et": "Estonian", "eu": "Basque",
    "fi": "Finnish", "fr": "French", "ga": "Irish", "gl": "Galician", "hr": "Croatian",
    "hu": "Hungarian", "is": "Icelandic", "it": "Italian", "la": "Latin", "lt": "Lithuanian",
    "lv": "Latvian", "mt": "Maltese", "nl": "Dutch", "no": "Norwegian", "pl": "Polish",
    "pt": "Portuguese", "ro": "Romanian", "ru": "Russian", "sk": "Slovak", "sl": "Slovenian",
    "sr": "Serbian", "sv": "Swedish", "tr": "Turkish", "uk": "Ukrainian", "cy": "Welsh",
}
EUROPEANA_RS_LABELS = {
    "InC": "In copyright", "InC-EDU": "In copyright, educational use permitted",
    "InC-OW-EU": "In copyright, EU orphan work", "NoC-NC": "No copyright, non-commercial use only",
    "NoC-OKLR": "No copyright, other known legal restrictions", "CNE": "Copyright not evaluated",
}
EUROPEANA_UNTITLED = re.compile(
    r"^\W*(untitled|no title|sin t[ií]tulo|sans titre|ohne titel|senza titolo|bez tytu[lł]u|"
    r"zonder titel|χωρίς τίτλο|utan titel|uden titel|nimetu|bez n[aá]zvu|n/?a|\?+|-+)\W*$",
    re.I,
)
EUROPEANA_FACETS = ["TYPE", "COUNTRY", "PROVIDER", "RIGHTS", "proxy_dc_type.en",
                    "LANGUAGE", "YEAR", "foaf_organization"]


def europeana_get(session: requests.Session, url: str, params: List[Tuple[str, Any]], intentos: int = 4) -> Dict:
    for i in range(intentos):
        try:
            r = session.get(url, params=params, verify=REQ_VERIFY, timeout=90)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            data = r.json()
            if data.get("success") is False:
                raise RuntimeError(data.get("error") or "respuesta success=false")
            return data
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(2 ** i)
    return {}


def _norm_label(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def fetch_europeana_data_providers(session: requests.Session, api_key: str) -> List[Tuple[str, int]]:
    print("[Europeana] Solicitando lista de instituciones (DATA_PROVIDER)...")
    data = europeana_get(session, EUROPEANA_SEARCH_URL, [
        ("wskey", api_key), ("query", "*"), ("rows", "0"), ("profile", "facets"),
        ("facet", "DATA_PROVIDER"), ("f.DATA_PROVIDER.facet.limit", "50000"),
    ])
    for f in data.get("facets") or []:
        if f.get("name") == "DATA_PROVIDER":
            provs = [(x["label"], int(x["count"])) for x in f.get("fields") or []]
            print(f"[Europeana] {len(provs)} instituciones, {data.get('totalResults')} objetos en total")
            return provs
    return []


def fetch_europeana_organizations(session: requests.Session, api_key: str) -> Dict[str, Dict]:
    """Todas las fichas de organización de la Entity API: {id_numérico: entidad}."""
    print("[Europeana] Descargando fichas de organizaciones (Entity API)...")
    orgs, page = {}, 1
    while page <= 500:
        data = europeana_get(session, EUROPEANA_ENTITY_SEARCH_URL, [
            ("wskey", api_key), ("query", "*"), ("type", "organization"),
            ("pageSize", "100"), ("page", str(page)),
        ])
        items = data.get("items") or []
        for e in items:
            oid = str(e.get("id", "")).rsplit("/", 1)[-1]
            if oid:
                orgs[oid] = e
        if not items or not data.get("next"):
            break
        page += 1
    print(f"[Europeana] {len(orgs)} fichas de organización")
    return orgs


def fetch_europeana_institution_summary(session: requests.Session, api_key: str, label: str) -> Dict:
    params = [
        ("wskey", api_key), ("query", "*"),
        ("qf", 'DATA_PROVIDER:"' + label.replace('"', '\\"') + '"'),
        ("rows", "20"), ("profile", "minimal facets"),
        ("f.DEFAULT.facet.limit", "6"), ("f.YEAR.facet.limit", "1000"),
    ] + [("facet", f) for f in EUROPEANA_FACETS]
    data = europeana_get(session, EUROPEANA_SEARCH_URL, params)
    facetas = {
        f["name"]: [(x["label"], int(x["count"])) for x in f.get("fields") or []]
        for f in data.get("facets") or []
    }
    return {"total": data.get("totalResults") or 0, "facets": facetas, "items": data.get("items") or []}


def europeana_rights_label(url: str) -> str:
    u = (url or "").rstrip("/")
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)", u)
    if m:
        return "CC " + m.group(1).upper()
    if "publicdomain/zero" in u:
        return "CC0"
    if "publicdomain/mark" in u:
        return "Public domain"
    m = re.search(r"rightsstatements\.org/vocab/([A-Za-z-]+)", u)
    if m:
        return EUROPEANA_RS_LABELS.get(m.group(1), m.group(1))
    return ""


def europeana_year_range(years: List[Tuple[str, int]]) -> str:
    """Rango de años descartando el 2 % de cada extremo (fechas erróneas sueltas)."""
    vals = sorted((int(y), c) for y, c in years if str(y).isdigit() and 0 < int(y) <= datetime.now().year)
    total = sum(c for _, c in vals)
    if not total:
        return ""
    lo = hi = None
    acc = 0
    for y, c in vals:
        acc += c
        if lo is None and acc >= total * 0.02:
            lo = y
        if acc >= total * 0.98:
            hi = y
            break
    return str(lo) if lo == hi else f"{lo}–{hi}"


def europeana_examples(items: List[Dict], n: int = 5) -> List[str]:
    vistos, ejemplos = set(), []
    for it in items:
        t = ((it.get("title") or [""])[0] or "").strip()
        k = t.lower()
        if len(t) < 4 or k in vistos or EUROPEANA_UNTITLED.match(t):
            continue
        vistos.add(k)
        ejemplos.append(t[:120])
        if len(ejemplos) >= n:
            break
    return ejemplos


def europeana_org_names(entity: Dict) -> Tuple[str, str]:
    """(nombre en inglés, nombre original si es distinto)"""
    pl = entity.get("prefLabel") or {}
    en = (pl.get("en") or "").strip()
    original = next((str(v).strip() for k, v in pl.items() if k != "en" and v and _norm_label(v) != _norm_label(en)), "")
    return en, original


def europeana_is_aggregator(entity: Dict) -> bool:
    roles = [str(r.get("id", r) if isinstance(r, dict) else r) for r in entity.get("europeanaRole") or []]
    return entity.get("type") == "Aggregator" or any(r.endswith("/Aggregator") for r in roles)


def europeana_resolve_org(label: str, summary: Dict, orgs: Dict[str, Dict],
                          label_index: Dict[str, List[str]]) -> Tuple[str, str]:
    """(id de la organización titular, método: 'nombre' | 'faceta' | '')."""
    total = summary["total"] or 0
    en_facet = [(o.rsplit("/", 1)[-1], c) for o, c in summary["facets"].get("foaf_organization", [])]
    candidatos = [oid for oid, c in en_facet if total and c >= total * 0.95]
    # 1) por nombre
    por_nombre = label_index.get(_norm_label(label), [])
    if len(por_nombre) == 1:
        return por_nombre[0], "nombre"
    if len(por_nombre) > 1:
        comunes = [o for o in por_nombre if o in candidatos]
        if len(comunes) == 1:
            return comunes[0], "nombre"
    # 2) por la faceta de organizaciones, descartando agregadores
    agregadores = {_norm_label(p) for p, _ in summary["facets"].get("PROVIDER", [])}
    restantes = [
        oid for oid in candidatos
        if oid in orgs
        and not europeana_is_aggregator(orgs[oid])
        and _norm_label((orgs[oid].get("prefLabel") or {}).get("en", "")) not in agregadores
    ]
    return (restantes[0], "faceta") if len(restantes) == 1 else ("", "")


def indexar_europeana(model, qdrant_url: str, qdrant_api_key: str, api_key: str = None) -> Tuple[int, int]:
    DATA_SPACE = "Europeana"
    api_key = api_key or os.environ.get("EUROPEANA_API_KEY", "")
    if not api_key:
        raise RuntimeError("Falta la API key de Europeana (Variable/entorno EUROPEANA_API_KEY)")

    session = requests.Session()
    proveedores = fetch_europeana_data_providers(session, api_key)
    total_recibidos = len(proveedores)
    candidatas = [(l, c) for l, c in proveedores if c >= EUROPEANA_MIN_OBJECTS]
    print(f"[Europeana] {len(candidatas)} instituciones con >= {EUROPEANA_MIN_OBJECTS} objetos")

    orgs = fetch_europeana_organizations(session, api_key)
    label_index: Dict[str, List[str]] = {}
    for oid, e in orgs.items():
        nombres = list((e.get("prefLabel") or {}).values())
        for vs in (e.get("altLabel") or {}).values():
            nombres += vs if isinstance(vs, list) else [vs]
        for n in {_norm_label(x) for x in nombres if x}:
            label_index.setdefault(n, []).append(oid)

    # 1) Resumen de cada institución
    resumenes, fallos = [], 0
    for i, (label, count) in enumerate(candidatas, 1):
        try:
            r = fetch_europeana_institution_summary(session, api_key, label)
            oid, metodo = europeana_resolve_org(label, r, orgs, label_index)
            resumenes.append([label, count, r, oid, metodo])
        except Exception as e:
            fallos += 1
            print(f"[Europeana] ✗ {label}: {type(e).__name__}: {e}")
        if i % 200 == 0:
            print(f"[Europeana] Resúmenes {i}/{len(candidatas)} (fallos: {fallos})", flush=True)
    if candidatas and fallos / len(candidatas) > EUROPEANA_MAX_FAIL_RATIO:
        raise RuntimeError(f"Fallaron {fallos}/{len(candidatas)} instituciones; se aborta para no limpiar de más")
    # Si la faceta asigna la misma organización a varias instituciones, es un
    # intermediario y no la titular: esas instituciones se quedan sin ficha.
    por_faceta: Dict[str, int] = {}
    for res in resumenes:
        if res[4] == "faceta":
            por_faceta[res[3]] = por_faceta.get(res[3], 0) + 1
    for res in resumenes:
        if res[4] == "faceta" and por_faceta[res[3]] > 1:
            res[3], res[4] = "", ""
    sin_ficha = sum(1 for res in resumenes if not res[3])
    print(f"[Europeana] Instituciones sin ficha de organización (enlace de búsqueda): {sin_ficha}")

    # 2) Una institución puede aparecer con varias grafías en DATA_PROVIDER:
    #    se agrupan por organización y se suman sus facetas.
    grupos: Dict[str, List[Tuple[str, int, Dict]]] = {}
    for label, count, r, oid, _ in resumenes:
        grupos.setdefault(oid or f"dp:{_norm_label(label)}", []).append((label, count, r))

    def top(fac: Dict, key: str) -> List[Tuple[str, int]]:
        return fac.get(key) or []

    def sumar_facetas(miembros) -> Dict[str, List[Tuple[str, int]]]:
        acc: Dict[str, Dict[str, int]] = {}
        for _, _, r in miembros:
            for fname, vals in r["facets"].items():
                d = acc.setdefault(fname, {})
                for lab, c in vals:
                    d[lab] = d.get(lab, 0) + c
        return {f: sorted(v.items(), key=lambda x: -x[1]) for f, v in acc.items()}

    ids, titulos, descripciones = [], [], []
    extras_titles, extras_desc  = {}, {}

    for clave, miembros in grupos.items():
        miembros.sort(key=lambda m: -m[1])
        label   = re.sub(r"\s+", " ", miembros[0][0]).strip()
        fac     = sumar_facetas(miembros) if len(miembros) > 1 else miembros[0][2]["facets"]
        total   = sum((m[2]["total"] or m[1]) for m in miembros)
        oid     = "" if clave.startswith("dp:") else clave
        entidad = orgs.get(oid, {})

        nombre_en, nombre_orig = europeana_org_names(entidad) if entidad else ("", "")
        nombre_en = nombre_en or label
        if _norm_label(nombre_orig) == _norm_label(nombre_en):
            nombre_orig = ""
        if nombre_orig:
            title_raw = f"{nombre_orig} ({nombre_en})"
        else:
            title_raw = nombre_en
        desc_entidad = ((entidad.get("description") or {}).get("en") or "").strip()
        siglas = [a for vs in (entidad.get("acronym") or {}).values() for a in (vs if isinstance(vs, list) else [vs])]

        def principales(key: str, minimo: float = 0.10) -> List[str]:
            """Valores de la faceta con al menos el 10 % de los objetos."""
            return [v for v, c in top(fac, key) if total and c >= total * minimo]

        provs     = top(fac, "PROVIDER")
        agregador = provs[0][0] if provs and provs[0][1] >= total * 0.5 else ""
        if _norm_label(agregador) in (_norm_label(nombre_en), _norm_label(nombre_orig), _norm_label(label)):
            agregador = ""
        paises  = [p for p in principales("COUNTRY") if p != "Europe"][:3]
        tipos   = [EUROPEANA_TYPE_LABELS.get(t, t.lower()) for t, _ in top(fac, "TYPE")][:3]
        clases  = [t for t, _ in top(fac, "proxy_dc_type.en")
                   if t and t.upper() not in EUROPEANA_TYPE_LABELS and not t.startswith("http")][:4]
        idiomas = [EUROPEANA_LANG_NAMES.get(l, l) for l in principales("LANGUAGE") if l not in ("mul", "zxx", "und")][:3]
        licencias = list(dict.fromkeys(filter(None, (europeana_rights_label(u) for u in principales("RIGHTS")))))[:2]
        anios   = europeana_year_range(top(fac, "YEAR"))
        ejemplos = europeana_examples([it for m in miembros for it in m[2]["items"]])

        cabecera = nombre_en + (f" ({', '.join(siglas[:1])})" if siglas else "")
        if nombre_orig:
            cabecera += f" — {nombre_orig}"
        if desc_entidad:
            cabecera += f": {desc_entidad}"
        if paises:
            cabecera += f" ({', '.join(paises)})"
        partes = [cabecera, f"{total:,} digitised cultural heritage objects published on Europeana"]
        if tipos:
            partes.append("Content: " + ", ".join(tipos) + (f" ({', '.join(clases)})" if clases else ""))
        if anios:
            partes.append(f"Dates: {anios}")
        if idiomas:
            partes.append("Language: " + ", ".join(idiomas))
        if licencias:
            partes.append("Rights: " + "; ".join(licencias))
        if agregador:
            partes.append(f"Aggregated by {agregador}")
        if ejemplos:
            partes.append("Examples: " + "; ".join(f'"{e}"' for e in ejemplos))
        desc_raw = ". ".join(partes) + "."

        title = clip_for_model(normalizar_texto(title_raw))
        desc  = clip_for_model(normalizar_texto(desc_raw))
        if not title:
            continue

        if oid:
            page_url = f"{EUROPEANA_ORG_PAGE}/{oid}"
        else:
            page_url = (f"{EUROPEANA_PORTAL_SEARCH}?query=&qf="
                        + quote('DATA_PROVIDER:"' + miembros[0][0] + '"', safe=""))

        uid = f"{oid or _norm_label(label)}::europeana"
        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = {
            "dataset_uid":         uid,
            "asset_id":            oid or label,
            "participant":         nombre_en,
            "identifier":          uid,
            "data_space":          DATA_SPACE,
            "title_raw":           title_raw,
            "description_raw":     desc_raw,
            "keywords":            list(dict.fromkeys(tipos + clases[:2] + paises[:1])),
            "content_type":        None,
            "in_series":           None,
            "issued":              None,
            "modified":            None,
            "accrual_periodicity": None,
            "temporal_resolution": None,
            "temporal":            {"range": anios} if anios else {},
            "spatial":             paises or None,
            "access_rights":       None,
            "license":             "; ".join(licencias) or None,
            "applicable_legislation": None,
            "sample_asset_id":     None,
            "n_objects":           total,
            "europeana_data_providers": [m[0] for m in miembros],
            "resource_paths":      page_url,
        }
        extras_desc[uid] = {"dataset_uid": uid, "data_space": DATA_SPACE}

    print(f"[Europeana] Instituciones válidas: {len(ids)}")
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
    cleanup_force = {
        s.strip() for s in (Variable.get("CLIO_CLEANUP_FORCE", default="") or "").split(",") if s.strip()
    }

    epdata_email         = Variable.get("EPDATA_EMAIL")
    epdata_password      = Variable.get("EPDATA_PSW")
    epdata_refresh_token = Variable.get("EPDATA_REFRESH_TOKEN")
    europeana_api_key    = Variable.get("EUROPEANA_API_KEY", default="")

    clio_qdrant_url = f"http://{clio_qdrant_host}:6333"
    fc_query_url    = f"http://{federated_catalog_host}:39195/api/catalog/v1alpha/catalog/query"

    print("=" * 60)
    print("INDEXACIÓN COMPLETA CLIO")
    print("=" * 60)
    print(f"Qdrant CLIO:            {clio_qdrant_url}")
    print(f"Federated Catalog URL:  {fc_query_url}")
    print(f"Limit:                  {limit}")
    print(f"Limpieza forzada en:    {', '.join(sorted(cleanup_force)) or '(ninguno)'}")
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
        (
            "RAISE",
            lambda: indexar_raise(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "EOSC4Cancer",
            lambda: indexar_eosc4cancer(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "LDS",
            lambda: indexar_lds(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "CEADS",
            lambda: indexar_ceads(model, clio_qdrant_url, clio_qdrant_api_key),
        ),
        (
            "Europeana",
            lambda: indexar_europeana(model, clio_qdrant_url, clio_qdrant_api_key, europeana_api_key),
        ),
    ]

    for nombre, fn in indexadores:
        print(f"\n{'=' * 60}")
        print(f"  INICIANDO INDEXACIÓN: {nombre}")
        print(f"{'=' * 60}")
        UIDS_INDEXADOS.clear()
        try:
            recibidos, indexados = fn()
            resultados[nombre] = {
                "recibidos": recibidos, "indexados": indexados,
                "eliminados": 0, "aviso": None, "error": None,
            }
            print(f"[{nombre}] ✓ OK — recibidos: {recibidos}, indexados: {indexados}")
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            print(f"\n[{nombre}] ✗ ERROR — {msg}")
            traceback.print_exc()
            resultados[nombre] = {
                "recibidos": 0, "indexados": 0,
                "eliminados": 0, "aviso": None, "error": msg,
            }
            continue  # si el indexador falla, no se limpia nada de ese espacio

        # Limpieza de obsoletos (solo si el indexador terminó bien)
        for data_space, uids in UIDS_INDEXADOS.items():
            try:
                eliminados, aviso = limpiar_obsoletos(
                    data_space, uids, clio_qdrant_url, clio_qdrant_api_key,
                    forzar=data_space in cleanup_force or nombre in cleanup_force,
                )
                resultados[nombre]["eliminados"] += eliminados
                if aviso:
                    resultados[nombre]["aviso"] = aviso
                    print(f"[{nombre}] ⚠ LIMPIEZA OMITIDA — {aviso}")
                elif eliminados:
                    print(f"[{nombre}] 🧹 {eliminados} datasets obsoletos eliminados")
            except Exception as e:
                msg = f"limpieza fallida: {type(e).__name__}: {e}"
                resultados[nombre]["aviso"] = msg
                print(f"[{nombre}] ⚠ {msg}")
                traceback.print_exc()

    # ============================================================
    # RESUMEN FINAL
    # ============================================================
    total_recibidos = sum(v["recibidos"] for v in resultados.values())
    total_indexados = sum(v["indexados"] for v in resultados.values())
    espacios_con_error = [k for k, v in resultados.items() if v["error"]]

    print("\n" + "=" * 60)
    print("  RESUMEN FINAL — INDEXACIÓN CLIO")
    print("=" * 60)
    total_eliminados = sum(v["eliminados"] for v in resultados.values())
    espacios_con_aviso = [k for k, v in resultados.items() if v["aviso"]]

    print(f"{'Espacio de datos':<20} {'Recibidos':>10} {'Indexados':>10} {'Eliminados':>11}  {'Estado'}")
    print("-" * 72)
    for nombre, res in resultados.items():
        if res["error"]:
            estado = f"✗ ERROR: {res['error']}"
        elif res["aviso"]:
            estado = "⚠ OK (limpieza omitida)"
        else:
            estado = "✓ OK"
        print(f"{nombre:<20} {res['recibidos']:>10} {res['indexados']:>10} {res['eliminados']:>11}  {estado}")
    print("-" * 72)
    print(f"{'TOTAL':<20} {total_recibidos:>10} {total_indexados:>10} {total_eliminados:>11}")
    print("=" * 72)

    if espacios_con_error:
        print(f"\n⚠ Espacios con error: {', '.join(espacios_con_error)}")
    else:
        print("\n✓ Todos los espacios de datos indexados correctamente.")
    for nombre in espacios_con_aviso:
        print(f"⚠ {nombre}: {resultados[nombre]['aviso']}")

    return {
        "status": "partial_error" if espacios_con_error else "success",
        "timestamp": str(datetime.utcnow()),
        "total_recibidos": total_recibidos,
        "total_indexados": total_indexados,
        "total_eliminados": total_eliminados,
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