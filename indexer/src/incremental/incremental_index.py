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
from datetime import datetime, timedelta, timezone

# ================================================================
# CONFIG — TODO VIENE DE config.py
# ================================================================
from shared.config import (
    DATA_DIR,
    SAMPLES_DIR,
    FC_QUERY_URL,
    QDRANT_URL,
    QDRANT_API_KEY,
    LIMIT,
    MODEL_STATS_DIR,
    FC_INCREMENTAL_LOOKBACK_MINUTES,
)

# ================================================================
# AJUSTES Y CONSTANTES INTERNAS
# ================================================================
DEBUG = True

SOLO_UN_RECURSO = True
MODEL_TO_16 = True
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_MAX_TOKENS = 512

CHARS_PER_TOKEN = 4
MAX_CELL_CHARS = 50
MAX_CONTENT_TEXT_CHARS = 100_000

BATCH_SIZE = 4
LINES_BATCH_SIZE = 4
MAX_CONTENT_LINES = 25

REQ_VERIFY = False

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
    return item.get("@type") == "cbm:Sample"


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


def extraer_texto_multilingue(campo, preferidas=("es", "en")):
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
# META (CANÓNICO)
# ================================================================
def build_meta_from_item(item: Dict[str, Any]) -> Dict[str, Any]:
    asset_id = item.get("@id") or item.get("id")
    participant = item.get("dspace:participantId", "unknown")

    meta = {
        "identifier": f"{asset_id}::{participant}",
        "asset_id": asset_id,
        "participant": participant,
        "title": extract_text(item.get("dct:title") or item.get("title")),
        "description": extract_text(item.get("dct:description") or item.get("description")),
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
        "sample": {
            "sample_asset_id": item.get("cbm:hasSample")
        } if item.get("cbm:hasSample") else None,
    }

    return meta


# ================================================================
# QDRANT HELPERS
# ================================================================
def qdrant_existing_ids(collection: str, uids: list[str]) -> set:
    """
    Returns the set of Qdrant point IDs that already exist in the collection.
    Uses points/scroll for compatibility with the current Qdrant setup.
    """
    if not uids:
        return set()

    qdrant_ids = [str(uuid5(NAMESPACE_DNS, uid)) for uid in uids]

    r = requests.post(
        f"{QDRANT_URL}/collections/{collection}/points/scroll",
        headers={
            "Content-Type": "application/json",
            "api-key": QDRANT_API_KEY,
        },
        json={
            "filter": {
                "must": [
                    {
                        "key": "id",
                        "match": {
                            "any": qdrant_ids
                        }
                    }
                ]
            },
            "limit": len(qdrant_ids),
            "with_payload": False,
            "with_vector": False,
        },
        verify=REQ_VERIFY,
    )

    r.raise_for_status()

    points = r.json().get("result", {}).get("points", [])
    return {p["id"] for p in points}



def qdrant_upsert(name, ids, vectors, texts, extras):
    points = []
    for uid, vec, txt in zip(ids, vectors, texts):
        payload = {"text": txt}
        payload.update(extras[uid])

        points.append(
            {
                "id": str(uuid5(NAMESPACE_DNS, uid)),
                "vector": vec,
                "payload": payload,
            }
        )

    r = requests.put(
        f"{QDRANT_URL}/collections/{name}/points?wait=true",
        headers={"Content-Type": "application/json", "api-key": QDRANT_API_KEY},
        json={"points": points},
        verify=REQ_VERIFY,
    )
    r.raise_for_status()


# ================================================================
# FEDERATED CATALOG
# ================================================================
def fetch_catalog_incremental():
    now_utc = datetime.now(timezone.utc)
    modified_since = (
        now_utc - timedelta(minutes=FC_INCREMENTAL_LOOKBACK_MINUTES)
    ).isoformat()

    print(
        f"[FC][INCREMENTAL] Buscando assets modificados desde "
        f"{modified_since} (últimos {FC_INCREMENTAL_LOOKBACK_MINUTES} minutos)"
    )

    body = {
        "@context": {
            "@vocab": "https://w3id.org/edc/v0.0.1/ns/",
            "dct": "http://purl.org/dc/terms/",
        },
        "@type": "QuerySpec",
        "offset": 0,
        "limit": LIMIT,
        "filterExpression": [
            {
                "@type": "Criterion",
                "operandLeft": "dct:modified",
                "operator": ">=",
                "operandRight": modified_since,
            }
        ],
    }

    r = requests.post(
        FC_QUERY_URL,
        headers={"Content-Type": "application/json"},
        json=body,
        timeout=30,
    )
    r.raise_for_status()

    resp = r.json()
    return resp[0] if isinstance(resp, list) and resp else resp


def iter_datasets_from_catalog(catalog_obj):
    """
    Iterates over datasets regardless of whether the catalog
    response is a dict or a list of dicts.
    """
    if isinstance(catalog_obj, list):
        for block in catalog_obj:
            yield from iter_datasets_from_catalog(block)
        return

    if not isinstance(catalog_obj, dict):
        return

    ds = catalog_obj.get("dcat:dataset")

    if isinstance(ds, list):
        for it in ds:
            yield it
    elif isinstance(ds, dict):
        yield ds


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

    # ------------------------------------------------------------
    # Consulta catálogo
    # ------------------------------------------------------------
    catalog = fetch_catalog_incremental()
    items = list(iter_datasets_from_catalog(catalog))

    total_items_query = len(items)
    print(f"[FC] Assets recibidos en la query del catálogo: {total_items_query}")

    # ------------------------------------------------------------
    # Preparación indexado
    # ------------------------------------------------------------
    ids = []
    titulos = []
    descripciones = []
    extras_titles = {}
    extras_desc = {}

    total_datasets = 0
    indexed_at_now = datetime.now(timezone.utc).isoformat()

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        total_datasets += 1

        meta = build_meta_from_item(item)
        uid = meta["identifier"]

        title = clip_for_model(
            normalizar_texto(extraer_texto_multilingue(meta.get("title")))
        )
        desc = clip_for_model(
            normalizar_texto(extraer_texto_multilingue(meta.get("description")))
        )

        if not title and not desc:
            continue

        ids.append(uid)
        titulos.append(title)
        descripciones.append(desc)

        recursos = item.get("dcat:distribution") or []
        res_files = [
            r.get("path") for r in recursos
            if isinstance(r, dict) and r.get("path")
        ]

        extras_titles[uid] = {
            **meta,
            "dataset_uid": uid,
            "title_raw": meta.get("title"),
            "description_raw": meta.get("description"),
            "resource_paths": res_files,
            "indexed_at": indexed_at_now,
        }

        extras_desc[uid] = {
            "dataset_uid": uid,
            "indexed_at": indexed_at_now,
        }

    # ------------------------------------------------------------
    # NEW vs UPDATED
    # ------------------------------------------------------------
    existing_ids = qdrant_existing_ids(COL_TIT, ids)

    new_count = 0
    updated_count = 0

    for uid in ids:
        qid = str(uuid5(NAMESPACE_DNS, uid))
        if qid in existing_ids:
            updated_count += 1
        else:
            new_count += 1

    print("[INDEX][INCREMENTAL] Clasificación:")
    print(f"  Nuevos datasets:       {new_count}")
    print(f"  Datasets actualizados: {updated_count}")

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
    print("\n=== RESUMEN INDEXACIÓN INCREMENTAL ===")
    print(f"Ventana temporal (min):               {FC_INCREMENTAL_LOOKBACK_MINUTES}")
    print(f"Assets recibidos en la query:         {total_items_query}")
    print(f"Datasets procesables:                {total_datasets}")
    print(f"Datasets nuevos insertados:           {new_count}")
    print(f"Datasets actualizados:                {updated_count}")
    print(f"Datasets indexados en Qdrant (total): {len(ids)}")
    print("=====================================\n")


if __name__ == "__main__":
    main()
