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
# CONFIG — TODO VIENE DE config.py
# ================================================================
from shared.config import (
    FC_QUERY_URL,
    QDRANT_URL,
    QDRANT_API_KEY,
    LIMIT,
)

# ================================================================
# AJUSTES Y CONSTANTES INTERNAS
# ================================================================
DATA_SPACE = "Heleade"
HELEADE_PORTAL_BASE = "https://dataspace.heleade.iuii.ua.es"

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


def l2_normalize(vec):
    norm = np.linalg.norm(vec)
    return vec if norm == 0 else vec / norm


# ================================================================
# META (CANÓNICO, IGUAL QUE dev_clean)
# ================================================================
def build_meta_from_item(item: Dict[str, Any]) -> Dict[str, Any]:
    asset_id = item.get("@id") or item.get("id")
    participant = item.get("dspace:participantId", "unknown")

    meta = {
        # ============================================================
        # IDENTIDAD
        # ============================================================
        "identifier": f"{asset_id}::{participant}",
        "asset_id": asset_id,
        "participant": participant,

        # ============================================================
        # TEXTO PRINCIPAL
        # ============================================================
        "title": extract_text(item.get("dct:title") or item.get("title")),
        "description": extract_text(item.get("dct:description") or item.get("description")),

        # ============================================================
        # CLASIFICACIÓN
        # ============================================================
        "keywords": item.get("dcat:keyword") or [],
        "content_type": item.get("contenttype"),
        "in_series": item.get("dcat:inSeries"),

        # ============================================================
        # FECHAS / TEMPORALIDAD
        # ============================================================
        "issued": item.get("dct:issued"),
        "modified": item.get("dct:modified"),
        "accrual_periodicity": item.get("dct:accrualPeriodicity"),
        "temporal_resolution": item.get("dcat:temporalResolution"),
        "temporal": item.get("dct:temporal") or {},

        # ============================================================
        # ESPACIAL
        # ============================================================
        "spatial": item.get("dct:spatial"),

        # ============================================================
        # ACCESO
        # ============================================================
        "access_rights": item.get("dct:accessRights"),

        # ============================================================
        # RELACIÓN CON SAMPLE
        # ============================================================
        "sample": {
            "sample_asset_id": item.get("cbm:hasSample")
        } if item.get("cbm:hasSample") else None,
    }

    return meta


# ================================================================
# QDRANT COLLECTION SETUP
# ================================================================
def ensure_qdrant_collection(name: str):
    url = f"{QDRANT_URL}/collections/{name}"

    r = requests.get(
        url,
        headers={"api-key": QDRANT_API_KEY},
        verify=REQ_VERIFY,
    )

    if r.status_code == 200:
        if DEBUG:
            print(f"[QDRANT] Colección '{name}' ya existe")
        return

    if r.status_code != 404:
        raise RuntimeError(
            f"[QDRANT][ERROR] No se pudo comprobar colección '{name}': "
            f"{r.status_code} {r.text}"
        )

    print(f"[QDRANT] Creando colección '{name}'…")

    body = {
        "write_consistency_factor": 1,
        "vectors": {
            "size": 384,
            "distance": "Cosine",
        },
    }

    r = requests.put(
        url,
        headers={
            "Content-Type": "application/json",
            "api-key": QDRANT_API_KEY,
        },
        json=body,
        verify=REQ_VERIFY,
    )

    if r.status_code not in (200, 201):
        raise RuntimeError(
            f"[QDRANT][ERROR] Error creando colección '{name}': "
            f"{r.status_code} {r.text}"
        )



# ================================================================
# QDRANT UPSERT
# ================================================================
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

    r = requests.put(
        f"{QDRANT_URL}/collections/{name}/points?wait=true",
        headers={"Content-Type": "application/json", "api-key": QDRANT_API_KEY},
        json={"points": points},
        verify=REQ_VERIFY,
    )

    if r.status_code not in (200, 202):
        raise RuntimeError(f"[QDRANT][ERROR] {name}: {r.status_code} {r.text}")


# ================================================================
# FEDERATED CATALOG
# ================================================================
def fetch_catalog():
    print("[FC] Solicitando catálogo al Federated Catalog...")

    body = {
        "@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"},
        "@type": "QuerySpec",
        "offset": 0,
        "limit": LIMIT,
        "filterExpression": [],
    }

    r = requests.post(
        FC_QUERY_URL,
        headers={"Content-Type": "application/json"},
        json=body,
        timeout=30,
    )
    r.raise_for_status()

    resp = r.json()
    if isinstance(resp, list):
        return resp[0] if resp else {}
    return resp


def iter_datasets_from_catalog(catalog_obj):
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
    # Consulta catálogo
    # ------------------------------------------------------------
    catalog = fetch_catalog()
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

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

        total_datasets += 1

        meta = build_meta_from_item(item)
        uid = meta["identifier"]
        asset_id = meta.get("asset_id")
        participant = meta.get("participant")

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

        # Generamos URL a partir del id + ? + provider
        resource_paths = (
            f"{HELEADE_PORTAL_BASE}/catalog/{asset_id}"
            f"?provider={participant}"
        )

        extras_titles[uid] = {
            # =========================
            # IDENTIDAD
            # =========================
            "dataset_uid": uid,
            "asset_id": meta.get("asset_id"),
            "participant": meta.get("participant"),
            "identifier": meta.get("identifier"),
            "data_space": DATA_SPACE,

            # =========================
            # TEXTO PRINCIPAL
            # =========================
            "title_raw": meta.get("title"),
            "description_raw": meta.get("description"),

            # =========================
            # CLASIFICACIÓN
            # =========================
            "keywords": meta.get("keywords", []),
            "content_type": meta.get("content_type"),
            "in_series": meta.get("in_series"),

            # =========================
            # FECHAS / TEMPORALIDAD
            # =========================
            "issued": meta.get("issued"),
            "modified": meta.get("modified"),
            "accrual_periodicity": meta.get("accrual_periodicity"),
            "temporal_resolution": meta.get("temporal_resolution"),
            "temporal": meta.get("temporal"),

            # =========================
            # ESPACIAL
            # =========================
            "spatial": meta.get("spatial"),

            # =========================
            # ACCESO
            # =========================
            "access_rights": meta.get("access_rights"),

            # =========================
            # SAMPLE
            # =========================
            "sample_asset_id": (
                meta.get("sample", {}).get("sample_asset_id")
                if meta.get("sample")
                else None
            ),

            # =========================
            # RECURSOS (url para CLIO)
            # =========================
            "resource_paths": resource_paths,
        }

        extras_desc[uid] = {
            "dataset_uid": uid, 
            "data_space": DATA_SPACE,
            }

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

        qdrant_upsert(COL_TIT, batch_ids, emb_tit, batch_tit, extras=extras_titles)
        qdrant_upsert(COL_DESC, batch_ids, emb_desc, batch_desc, extras=extras_desc)

    # ------------------------------------------------------------
    # RESUMEN FINAL
    # ------------------------------------------------------------
    print("\n=== RESUMEN INDEXACIÓN ===")
    print(f"Assets recibidos en la query del catálogo: {total_items_query}")
    print(f"Datasets procesables:                     {total_datasets}")
    print(f"Datasets indexados en Qdrant:             {len(ids)}")
    print("==========================\n")


if __name__ == "__main__":
    main()