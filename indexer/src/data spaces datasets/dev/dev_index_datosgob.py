import os
import re
import sys
import time
import csv
import json
import traceback
import requests
import numpy as np
from uuid import uuid5, NAMESPACE_DNS
from typing import Any, Dict
from pathlib import Path
from tqdm import tqdm
import torch
from sentence_transformers import SentenceTransformer

# ================================================================
# CONFIG — datos.gob.es (Linked Data API)
# ================================================================
DATOS_GOB_BASE_URL = "http://datos.gob.es/apidata/catalog/dataset"

DATASETS_DATOS_GOB = [
    "e05068001-datos-diarios-de-calidad-del-aire",
    "e05068001-datos-horarios-de-calidad-del-aire",
    "e05068001-emisiones-nacionales-de-gases-de-efecto-invernadero-gei-serie-1990-2023",
]

DATOS_GOB_PORTAL_BASE = "https://datos.gob.es/es/catalogo"

DATA_SPACE = "datos_gob"
PARTICIPANT_ID = "miteco"

QDRANT_URL = "http://qdrant:6333"
QDRANT_API_KEY = None
LIMIT = 1000

# ================================================================
# AJUSTES Y CONSTANTES INTERNAS
# ================================================================
DEBUG = True

SOLO_UN_RECURSO = False
MODEL_TO_16 = True
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_MAX_TOKENS = 512

CHARS_PER_TOKEN = 4
MAX_CELL_CHARS = 50
MAX_CONTENT_TEXT_CHARS = 100_000

BATCH_SIZE = 4
LINES_BATCH_SIZE = 4
MAX_CONTENT_LINES = 25

REQ_VERIFY = True

# Qdrant collections
COL_TIT = "titulos"
COL_DESC = "descripciones"
COL_CAB = "cabeceras"
COL_CON = "contenidos"

# ================================================================
# HELPERS DE TIPO
# ================================================================
def is_dataset(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "dcat:Dataset"


def is_sample(item: Dict[str, Any]) -> bool:
    return False


# ================================================================
# HELPERS DE TEXTO
# ================================================================
def extract_text_es(values):
    """
    Extrae SOLO texto en español desde listas tipo:
    [{_value: ..., _lang: 'es'}, ...]
    """
    if not values:
        return ""
    if isinstance(values, str):
        return values.strip()

    if isinstance(values, list):
        for v in values:
            if isinstance(v, dict) and v.get("_lang") == "es":
                return str(v.get("_value", "")).strip()

    return ""


def normalizar_texto(texto):
    if texto is None:
        return ""
    texto = str(texto).lower()
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def clip_for_model(text):
    max_chars = MODEL_MAX_TOKENS * CHARS_PER_TOKEN
    return (text or "")[:max_chars]


# ================================================================
# FETCH datos.gob.es (Linked Data API)
# ================================================================
def fetch_datos_gob_dataset(dataset_id: str) -> Dict[str, Any]:
    print(f"[datos.gob.es] Solicitando dataset {dataset_id}")

    url = f"{DATOS_GOB_BASE_URL}/{dataset_id}.json"

    r = requests.get(
        url,
        verify=REQ_VERIFY,
        timeout=30,
    )
    r.raise_for_status()

    data = r.json()
    items = data.get("result", {}).get("items", [])

    if not items:
        raise RuntimeError(f"No se encontraron items para {dataset_id}")

    return items[0]


# ================================================================
# ADAPTER datos.gob.es → DCAT-LIKE
# ================================================================
def datos_gob_to_dcat(item: Dict[str, Any]) -> Dict[str, Any]:
    dataset_id = item.get("_about", "").split("/")[-1]

    return {
        "@id": dataset_id,
        "@type": "dcat:Dataset",

        "dspace:participantId": PARTICIPANT_ID,
        "dataSpace": DATA_SPACE,

        "dct:title": extract_text_es(item.get("title")),
        "dct:description": extract_text_es(item.get("description")),

        "dct:issued": item.get("issued"),
        "dct:modified": item.get("modified"),

        "dct:accessRights": item.get("license"),
        "dcat:keyword": [
            k.get("_value")
            for k in item.get("keyword", [])
            if isinstance(k, dict)
        ],

        "landingPage": f"{DATOS_GOB_PORTAL_BASE}/{dataset_id}",
        "publisher": item.get("publisher"),
    }


# ================================================================
# META CANÓNICO
# ================================================================
def build_meta_from_item(item: Dict[str, Any]) -> Dict[str, Any]:
    asset_id = item.get("@id")
    participant = item.get("dspace:participantId", "unknown")

    return {
        "identifier": f"{asset_id}::{participant}",
        "asset_id": asset_id,
        "participant": participant,
        "data_space": item.get("dataSpace"),

        "title": item.get("dct:title"),
        "description": item.get("dct:description"),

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

        "sample": None,
        "provider": item.get("publisher"),
        "resource_paths": item.get("landingPage"),
    }


# ================================================================
# QDRANT
# ================================================================
def ensure_qdrant_collection(name: str):
    url = f"{QDRANT_URL}/collections/{name}"

    r = requests.get(url, headers={"api-key": QDRANT_API_KEY}, verify=REQ_VERIFY)
    if r.status_code == 200:
        return

    body = {
        "write_consistency_factor": 1,
        "vectors": {
            "size": 384,
            "distance": "Cosine",
        },
    }

    requests.put(
        url,
        headers={"Content-Type": "application/json", "api-key": QDRANT_API_KEY},
        json=body,
        verify=REQ_VERIFY,
    ).raise_for_status()


def qdrant_upsert(name, ids, vectors, texts, extras=None):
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

    requests.put(
        f"{QDRANT_URL}/collections/{name}/points?wait=true",
        headers={"Content-Type": "application/json", "api-key": QDRANT_API_KEY},
        json={"points": points},
        verify=REQ_VERIFY,
    ).raise_for_status()


# ================================================================
# MAIN
# ================================================================
def main():

    torch.cuda.empty_cache()

    print("Inicializando modelo…", flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = SentenceTransformer(MODEL_NAME, device=device)

    if MODEL_TO_16:
        model.to(torch.float16)

    try:
        global MODEL_MAX_TOKENS
        MODEL_MAX_TOKENS = int(model.get_max_seq_length())
    except:
        MODEL_MAX_TOKENS = 512

    # ------------------------------------------------------------
    # Ensure Qdrant collections
    # ------------------------------------------------------------
    ensure_qdrant_collection(COL_TIT)
    ensure_qdrant_collection(COL_DESC)
    ensure_qdrant_collection(COL_CAB)
    ensure_qdrant_collection(COL_CON)

    # ------------------------------------------------------------
    # Consulta datasets datos.gob.es
    # ------------------------------------------------------------
    raw_items = []
    for ds_id in DATASETS_DATOS_GOB:
        raw = fetch_datos_gob_dataset(ds_id)
        raw_items.append(raw)

    items = [datos_gob_to_dcat(it) for it in raw_items]
    total_items_query = len(items)

    print(f"[datos.gob.es] Assets recibidos: {total_items_query}")

    # ------------------------------------------------------------
    # Preparación indexado
    # ------------------------------------------------------------
    ids = []
    titulos = []
    descripciones = []
    extras_titles = {}
    extras_desc = {}

    total_datasets = 0

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        total_datasets += 1

        meta = build_meta_from_item(item)
        uid = meta["identifier"]

        meta_with_uid = {
            **meta,
            "dataset_uid": uid,
        }

        title = clip_for_model(
            normalizar_texto(meta.get("title"))
        )
        desc = clip_for_model(
            normalizar_texto(meta.get("description"))
        )

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        extras_titles[uid] = meta_with_uid
        extras_desc[uid]   = meta_with_uid

    # ------------------------------------------------------------
    # Indexación en Qdrant
    # ------------------------------------------------------------
    print(f"[INDEX] Datasets válidos para indexar: {len(ids)}")
    print("[INDEX] Indexando títulos y descripciones…", flush=True)

    for i in range(0, len(ids), BATCH_SIZE):
        batch_ids = ids[i:i + BATCH_SIZE]
        batch_tit = titulos[i:i + BATCH_SIZE]
        batch_desc = descripciones[i:i + BATCH_SIZE]

        emb_tit = model.encode(
            batch_tit, batch_size=BATCH_SIZE, normalize_embeddings=True
        ).tolist()

        emb_desc = model.encode(
            batch_desc, batch_size=BATCH_SIZE, normalize_embeddings=True
        ).tolist()

        qdrant_upsert(COL_TIT, batch_ids, emb_tit, batch_tit, extras_titles)
        qdrant_upsert(COL_DESC, batch_ids, emb_desc, batch_desc, extras_desc)

    # ------------------------------------------------------------
    # RESUMEN FINAL
    # ------------------------------------------------------------
    print("\n=== RESUMEN INDEXACIÓN ===")
    print(f"Assets recibidos en la query:        {total_items_query}")
    print(f"Datasets procesables:               {total_datasets}")
    print(f"Datasets indexados en Qdrant:       {len(ids)}")
    print("==========================\n")


if __name__ == "__main__":
    main()
