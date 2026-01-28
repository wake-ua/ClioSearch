import requests
from uuid import uuid5, NAMESPACE_DNS
from typing import Any, Dict
from datetime import datetime, timezone

# ================================================================
# CONFIG
# ================================================================
from shared.config import (
    FC_QUERY_URL,
    QDRANT_URL,
    QDRANT_API_KEY,
)

# ================================================================
# CONSTANTES
# ================================================================
REQ_VERIFY = False

COLLECTIONS = [
    "titulos",
    "descripciones",
    "cabeceras",
    "contenidos",
]

# ================================================================
# HELPERS DE TIPO
# ================================================================
def is_dataset(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "dcat:Dataset"


def is_sample(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "cbm:Sample"


# ================================================================
# FEDERATED CATALOG
# ================================================================
def fetch_catalog_full():
    print("[FC][DIARIO] Obteniendo el catálogo completo...")

    body = {
        "@context": {
            "@vocab": "https://w3id.org/edc/v0.0.1/ns/"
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


def build_dataset_uid(item: Dict[str, Any]) -> str:
    asset_id = item.get("@id") or item.get("id")
    participant = item.get("dspace:participantId", "unknown")
    return f"{asset_id}::{participant}"


# ================================================================
# QDRANT
# ================================================================
def qdrant_all_ids(collection: str) -> set:
    ids = set()
    offset = None

    while True:
        body = {
            "limit": 500,
            "with_payload": False,
            "with_vector": False,
        }
        if offset:
            body["offset"] = offset

        r = requests.post(
            f"{QDRANT_URL}/collections/{collection}/points/scroll",
            headers={
                "Content-Type": "application/json",
                "api-key": QDRANT_API_KEY,
            },
            json=body,
            verify=REQ_VERIFY,
        )
        r.raise_for_status()

        result = r.json().get("result", {})
        points = result.get("points", [])

        for p in points:
            ids.add(p["id"])

        offset = result.get("next_page_offset")
        if not offset:
            break

    return ids


def qdrant_delete_ids(collection: str, ids: list[str]):
    if not ids:
        return

    r = requests.post(
        f"{QDRANT_URL}/collections/{collection}/points/delete?wait=true",
        headers={
            "Content-Type": "application/json",
            "api-key": QDRANT_API_KEY,
        },
        json={
            "points": ids
        },
        verify=REQ_VERIFY,
    )
    r.raise_for_status()


# ================================================================
# MAIN
# ================================================================
def main():

    start_time = datetime.now(timezone.utc)
    print(f"[DIARIO] Limpieza iniciada a las {start_time.isoformat()}")

    # ------------------------------------------------------------
    # IDs del catálogo federado
    # ------------------------------------------------------------
    catalog = fetch_catalog_full()
    catalog_uids = set()

    for item in iter_datasets_from_catalog(catalog):
        if not is_dataset(item) or is_sample(item):
            continue
        catalog_uids.add(build_dataset_uid(item))

    print(f"[FC][DIARIO] Datasets en el catálogo: {len(catalog_uids)}")

    # ------------------------------------------------------------
    # IDs en Qdrant
    # ------------------------------------------------------------
    qdrant_ids = qdrant_all_ids("titulos")
    catalog_qdrant_ids = {
        str(uuid5(NAMESPACE_DNS, uid)) for uid in catalog_uids
    }

    to_delete = qdrant_ids - catalog_qdrant_ids

    print(f"[QDRANT][DIARIO] Datasets huérfanos a eliminar: {len(to_delete)}")

    # ------------------------------------------------------------
    # Eliminación en todas las colecciones
    # ------------------------------------------------------------
    for col in COLLECTIONS:
        print(f"[QDRANT][DIARIO] Limpiando colección: {col}")
        qdrant_delete_ids(col, list(to_delete))

    end_time = datetime.now(timezone.utc)
    print(f"[DIARIO] Limpieza finalizada a las {end_time.isoformat()}")
    print(f"[DIARIO] Total de datasets eliminados: {len(to_delete)}")


if __name__ == "__main__":
    main()
