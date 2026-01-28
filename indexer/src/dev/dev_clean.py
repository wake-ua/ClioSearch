import json
import requests
import traceback
import shutil
from typing import Any, Dict
from pathlib import Path

# ================================================================
# CONFIG — se importa TODO desde config.py
# ================================================================
from shared.config import (
    DATA_DIR,
    METADATA_DIR,
    SAMPLES_DIR,
    TMP_DIR,
    FC_QUERY_URL,
    LIMIT,
)


# ================================================================
# HELPERS DE TIPO
# ================================================================
def is_dataset(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "dcat:Dataset"


def is_sample(item: Dict[str, Any]) -> bool:
    return item.get("@type") == "cbm:Sample"


# ================================================================
# LIMPIEZA DE DIRECTORIOS
# ================================================================
def limpiar_directorio(path: Path):
    print(f"[CLEAN] Limpiando {path} ...")
    if path.exists():
        for f in path.iterdir():
            try:
                if f.is_file():
                    f.unlink()
                else:
                    shutil.rmtree(f)
            except Exception as e:
                print(f"[CLEAN][ERROR] {f}: {e}")
    else:
        path.mkdir(parents=True, exist_ok=True)


def init_clean_directories():
    print(f"[INIT] METADATA_DIR = {METADATA_DIR}")
    print(f"[INIT] TMP_DIR      = {TMP_DIR}")

    limpiar_directorio(METADATA_DIR)
    limpiar_directorio(TMP_DIR)

    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)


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
                    if isinstance(it, str):
                        return it
                    if isinstance(it, dict) and "value" in it:
                        return str(it["value"]).strip()
        for v in x.values():
            if isinstance(v, str):
                return v.strip()
    return ""


def iter_datasets_from_catalog(catalog_obj: Any):
    if not isinstance(catalog_obj, dict):
        return []
    ds = catalog_obj.get("dcat:dataset")
    if isinstance(ds, list):
        for it in ds:
            if isinstance(it, dict):
                yield it
    elif isinstance(ds, dict):
        yield ds


# ================================================================
# META JSON (SOLO DATASETS)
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
        # RELACIÓN CON SAMPLE (CLAVE)
        # ============================================================
        "sample": {
            "sample_asset_id": item.get("cbm:hasSample")
        } if item.get("cbm:hasSample") else None,

    }

    return meta


# ================================================================
# GUARDAR META
# ================================================================
def save_meta(meta: Dict[str, Any]) -> Path:
    safe = meta["identifier"].replace("/", "_").replace(":", "_")
    path = METADATA_DIR / f"meta_{safe}.json"
    path.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    print(f"[SAVE] meta guardado: {path}")
    return path


# ================================================================
# CONSULTA AL CATALOGO FEDERADO (REST)
# ================================================================
def fetch_catalog():
    print("[FC] Solicitando catálogo al Federated Catalog...")

    body = {
        "@context": {
            "@vocab": "https://w3id.org/edc/v0.0.1/ns/"
        },
        "@type": "QuerySpec",
        "offset": 0,
        "limit": LIMIT,
        "filterExpression": []
    }

    r = requests.post(
        FC_QUERY_URL,
        headers={"Content-Type": "application/json"},
        json=body,
        timeout=30
    )
    r.raise_for_status()

    resp = r.json()

    if isinstance(resp, list):
        return resp[0] if resp else {"dcat:dataset": []}

    return resp


# ================================================================
# MAIN
# ================================================================
def main():
    print("\n=== dev_clean.py → SOLO DATASETS (sin samples) ===\n")

    init_clean_directories()

    catalog = fetch_catalog()
    items = list(iter_datasets_from_catalog(catalog))

    print(f"[INFO] Assets totales en catálogo: {len(items)}")

    total = 0
    skipped_samples = 0

    for item in items:
        try:
            if is_sample(item):
                skipped_samples += 1
                continue

            if not is_dataset(item):
                continue

            meta = build_meta_from_item(item)
            save_meta(meta)
            total += 1

        except Exception:
            traceback.print_exc()

    print("\n=== FINISHED ===")
    print(f"Datasets guardados: {total}")
    print(f"Samples ignorados: {skipped_samples}\n")


if __name__ == "__main__":
    main()
