import os
import re
import requests
import numpy as np
from uuid import uuid5, NAMESPACE_DNS
from typing import Any, Dict
import torch
from sentence_transformers import SentenceTransformer
from datetime import datetime, timezone

# ================================================================
# CONFIG — TODO VIENE DE config.py
# ================================================================
from shared.config import (
    FC_QUERY_URL,
    QDRANT_URL,
    QDRANT_API_KEY,
)

# ================================================================
# AJUSTES Y CONSTANTES INTERNAS
# ================================================================
DEBUG = True

MODEL_TO_16 = True
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_MAX_TOKENS = 512

CHARS_PER_TOKEN = 4

BATCH_SIZE = 4
REQ_VERIFY = False

# Qdrant collections
COL_TIT = "titulos"
COL_DESC = "descripciones"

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
# META
# ================================================================
def build_meta_from_item(item: Dict[str, Any]) -> Dict[str, Any]:
    asset_id = item.get("@id") or item.get("id")
    participant = item.get("dspace:participantId", "unknown")

    return {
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
        "spatial": item.get("dct:spatial"),
        "access_rights": item.get("dct:accessRights"),
        "sample": {
            "sample_asset_id": item.get("cbm:hasSample")
        } if item.get("cbm:hasSample") else None,
    }


# ================================================================
# QDRANT
# ================================================================
def qdrant_upsert(collection, ids, vectors, texts, extras):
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
        f"{QDRANT_URL}/collections/{collection}/points?wait=true",
        headers={
            "Content-Type": "application/json",
            "api-key": QDRANT_API_KEY,
        },
        json={"points": points},
        verify=REQ_VERIFY,
    )
    r.raise_for_status()


# ================================================================
# FEDERATED CATALOG
# ================================================================
def fetch_catalog_full():
    print("[FC][FULL] Obteniendo catálogo completo")

    body = {
        "@context": {
            "@vocab": "https://w3id.org/edc/v0.0.1/ns/",
        },
        "@type": "QuerySpec",
    }

    r = requests.post(
        FC_QUERY_URL,
        headers={"Content-Type": "application/json"},
        json=body,
        timeout=120,
    )
    r.raise_for_status()

    resp = r.json()
    return resp[0] if isinstance(resp, list) and resp else resp


def iter_datasets_from_catalog(catalog_obj):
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

    print("[FULL] Inicializando modelo")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = SentenceTransformer(MODEL_NAME, device=device)

    if MODEL_TO_16:
        model.to(torch.float16)

    catalog = fetch_catalog_full()
    items = list(iter_datasets_from_catalog(catalog))

    print(f"[FC][FULL] Assets recibidos: {len(items)}")

    ids = []
    titulos = []
    descripciones = []
    extras_titles = {}
    extras_desc = {}

    indexed_at_now = datetime.now(timezone.utc).isoformat()
    total_datasets = 0

    for item in items:
        if not is_dataset(item) or is_sample(item):
            continue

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
        total_datasets += 1

        extras_titles[uid] = {
            **meta,
            "dataset_uid": uid,
            "title_raw": meta.get("title"),
            "description_raw": meta.get("description"),
            "indexed_at": indexed_at_now,
        }

        extras_desc[uid] = {
            "dataset_uid": uid,
            "indexed_at": indexed_at_now,
        }

    print(f"[INDEX][FULL] Datasets a indexar: {len(ids)}")

    for i in range(0, len(ids), BATCH_SIZE):
        batch_ids = ids[i:i + BATCH_SIZE]
        batch_tit = titulos[i:i + BATCH_SIZE]
        batch_desc = descripciones[i:i + BATCH_SIZE]

        emb_tit = model.encode(
            batch_tit,
            batch_size=BATCH_SIZE,
            normalize_embeddings=True,
        ).tolist()

        emb_desc = model.encode(
            batch_desc,
            batch_size=BATCH_SIZE,
            normalize_embeddings=True,
        ).tolist()

        qdrant_upsert(COL_TIT, batch_ids, emb_tit, batch_tit, extras_titles)
        qdrant_upsert(COL_DESC, batch_ids, emb_desc, batch_desc, extras_desc)

    print("\n=== RESUMEN INDEXACIÓN FULL ===")
    print(f"Datasets procesados:        {total_datasets}")
    print(f"Datasets indexados Qdrant:  {len(ids)}")
    print("================================\n")


if __name__ == "__main__":
    main()
