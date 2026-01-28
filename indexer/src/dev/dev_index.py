import os
import re
import sys
import json
import time
import csv
import requests
import numpy as np
from uuid import uuid5, NAMESPACE_DNS
from tqdm import tqdm
import torch
from pathlib import Path
from sentence_transformers import SentenceTransformer

# ==========================================
# CONFIG – TODO VIENE DE config.py
# ==========================================
from shared.config import (
    DATA_DIR,
    METADATA_DIR,
    SAMPLES_DIR,
    FC_QUERY_URL,
    QDRANT_URL,
    QDRANT_API_KEY,
    LIMIT,
    OFFSET,
    WRITE_SAMPLES,
    MODEL_STATS_DIR,
)

# ==========================================
# AJUSTES Y CONSTANTES INTERNAS
# ==========================================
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
MAX_META_FILES = None

REQ_VERIFY = False

# Qdrant collections
COL_TIT = "titulos"
COL_DESC = "descripciones"
COL_CAB = "cabeceras"
COL_CON = "contenidos"


# ================================================================
# PATH NORMALIZATION
# ================================================================

def resolver_ruta_recurso(path_str: str) -> Path:
    """
    Soporta:
      - "samples/foo.csv"      (relativo)
      - "/app/data/samples/foo.csv" (absoluto dentro del contenedor)

    Windows NO se soporta porque TODO corre en Docker Linux.
    """
    p = Path(path_str)

    # Si es absoluto → usar tal cual
    if p.is_absolute():
        return p

    # Si es relativo → asumir que pertenece a SAMPLES_DIR
    return SAMPLES_DIR / p.name


# ============================================================== #
# QDRANT UPSERT
# ============================================================== #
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
        raise RuntimeError(
            f"[QDRANT][ERROR] {name}: {r.status_code} {r.text}"
        )


# ============================================================== #
# TEXTO UTILITIES
# ============================================================== #
def extraer_texto_multilingue(campo, preferidas=("es", "en")):
    # (Se mantiene igual a tu código original)
    if campo is None:
        return ""

    def _first_nonempty(lst):
        for v in lst:
            if isinstance(v, str) and v.strip():
                return v.strip()
            if isinstance(v, dict) and v.get("value"):
                return str(v["value"]).strip()
        return ""

    if isinstance(campo, str):
        return campo.strip()

    if isinstance(campo, dict):
        if "language" in campo and "value" in campo:
            val = str(campo.get("value", "")).strip()
            if val:
                return val

        for lang in preferidas:
            if lang in campo:
                val = campo[lang]
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, list):
                    res = _first_nonempty(val)
                    if res:
                        return res

        for val in campo.values():
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, list):
                res = _first_nonempty(val)
                if res:
                    return res
        return ""

    if isinstance(campo, list):
        for lang in preferidas:
            for it in campo:
                if isinstance(it, dict) and it.get("language") == lang and it.get("value"):
                    val = str(it["value"]).strip()
                    if val:
                        return val
        res = _first_nonempty(campo)
        if res:
            return res
        return ""

    return ""


def normalizar_texto(texto):
    # (Se mantiene igual a tu código original)
    if texto is None:
        return ""
    texto = str(texto).lower()
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def l2_normalize(vec):
    norm = np.linalg.norm(vec)
    return vec if norm == 0 else vec / norm


def clip_for_model(text):
    max_chars = MODEL_MAX_TOKENS * CHARS_PER_TOKEN
    text = text or ""
    return text[:max_chars]


# ============================================================== #
# CARGA DE METADATOS
# ============================================================== #
def listar_meta_archivos():
    files = sorted(f for f in METADATA_DIR.iterdir() if f.name.startswith("meta_"))
    if MAX_META_FILES:
        return files[:MAX_META_FILES]
    return files


def cargar_metadatos():
    ids = []
    titulos = []
    descripciones = []
    extras_titles = {}
    extras_desc = {}

    archivos = listar_meta_archivos()

    for meta_path in tqdm(archivos, desc="Leyendo metadatos"):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception as e:
            if DEBUG:
                print(f"[META ERROR] {meta_path}: {e}")
            continue

        dataset_uid = meta.get("identifier") or meta_path.stem

        title = clip_for_model(normalizar_texto(extraer_texto_multilingue(meta.get("title"))))
        desc = clip_for_model(normalizar_texto(extraer_texto_multilingue(meta.get("description"))))

        if not title and not desc:
            continue

        ids.append(dataset_uid)
        titulos.append(title)
        descripciones.append(desc)

        recursos = meta.get("resources") or []
        res_files = [r.get("path") for r in recursos if r.get("path")]

        # HACK -> Metadatos para la WEB:
        extras_titles[dataset_uid] = {
            # =========================
            # IDENTIDAD
            # =========================
            "dataset_uid": dataset_uid,
            "asset_id": meta.get("asset_id"),
            "participant": meta.get("participant"),
            "identifier": meta.get("identifier"),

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
            # RECURSOS
            # =========================
            "resource_paths": res_files,
        }


        extras_desc[dataset_uid] = {"dataset_uid": dataset_uid}

    return ids, titulos, descripciones, extras_titles, extras_desc


# ============================================================== #
# CABECERAS DE RECURSO
# ============================================================== #
def extraer_cabeceras_de_resource(resource):
    schema = resource.get("schema") or {}
    fields = schema.get("fields") or []
    names = [str(f.get("name", "")).strip() for f in fields if f.get("name")]

    if names:
        return clip_for_model(normalizar_texto(" ".join(names)))

    # Si no hay schema, intentar leer la primera fila del CSV
    ruta = resolver_ruta_recurso(resource.get("path"))
    if not ruta.exists():
        return ""

    try:
        with ruta.open("r", encoding="utf-8", errors="ignore") as fh:
            reader = csv.reader(fh)
            header = next(reader, [])
        header = [h.strip() for h in header]
        return clip_for_model(normalizar_texto(" ".join(header)))
    except:
        return ""


# ============================================================== #
# CONTENIDO DEL CSV → embeddings
# ============================================================== #
def media_embeddings_contenido_csv(resource, model):
    ruta = resolver_ruta_recurso(resource.get("path"))

    if DEBUG:
        print(f"[CSV] Leyendo: {ruta} (exists={ruta.exists()})")

    if not ruta.exists():
        return None, 0, "", False

    total = 0
    sum_vec = None
    content_parts = []
    content_len = 0
    truncated = False

    def _append_txt(line):
        nonlocal content_len, truncated
        if truncated:
            return
        add = line + "\n"
        remaining = MAX_CONTENT_TEXT_CHARS - content_len
        if remaining <= 0:
            truncated = True
        elif len(add) <= remaining:
            content_parts.append(add)
            content_len += len(add)
        else:
            content_parts.append(add[:remaining])
            content_len += remaining
            truncated = True

    buffer = []

    try:
        with ruta.open("r", encoding="utf-8", errors="ignore") as fh:
            sample = fh.read(8192)
            fh.seek(0)

            try:
                dialect = csv.Sniffer().sniff(sample)
            except Exception:
                dialect = csv.get_dialect("excel")

            try:
                has_header = csv.Sniffer().has_header(sample)
            except Exception:
                has_header = True

            reader = csv.reader(fh, dialect)

            if has_header:
                _ = next(reader, None)

            for row in reader:
                row_text = ",".join(str(x)[:MAX_CELL_CHARS] for x in row)
                _append_txt(row_text)

                clean = clip_for_model(normalizar_texto(row_text))
                if clean:
                    buffer.append(clean)

                if len(buffer) >= LINES_BATCH_SIZE:
                    emb = model.encode(buffer, batch_size=LINES_BATCH_SIZE, normalize_embeddings=True)
                    emb = np.asarray(emb)
                    sum_vec = emb.sum(axis=0) if sum_vec is None else sum_vec + emb.sum(axis=0)
                    total += emb.shape[0]
                    buffer = []

                if total >= MAX_CONTENT_LINES:
                    break

            if buffer:
                emb = model.encode(buffer, batch_size=LINES_BATCH_SIZE, normalize_embeddings=True)
                emb = np.asarray(emb)
                sum_vec = emb.sum(axis=0) if sum_vec is None else sum_vec + emb.sum(axis=0)
                total += emb.shape[0]

        if total == 0 or sum_vec is None:
            return None, 0, "".join(content_parts), truncated

        mean_vec = l2_normalize(sum_vec / float(total)).tolist()
        return mean_vec, total, "".join(content_parts), truncated

    except Exception as e:
        print(f"[CSV][ERROR] {ruta}: {e}")
        return None, 0, "", False


# ============================================================== #
# PROCESAR METADATOS PARA QDRANT
# ============================================================== #
def indexar_recursos(model):
    archivos = listar_meta_archivos()

    for meta_path in tqdm(archivos, desc="Indexando recursos"):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except:
            continue

        dataset_uid = meta.get("identifier") or meta_path.stem
        resources = meta.get("resources") or []

        if isinstance(resources, dict):
            resources = list(resources.values())

        cab_ids = []
        cab_texts = []
        cab_extras = []

        con_ids = []
        con_vecs = []
        con_texts = []
        con_extras = []

        procesados = 0

        for res in resources:
            if SOLO_UN_RECURSO and procesados >= 1:
                break

            path = res.get("path")
            if not path:
                continue

            res_uid = f"{dataset_uid}:::{path}"

            # CABECERAS
            cab_text = extraer_cabeceras_de_resource(res)
            cab_text = clip_for_model(cab_text)

            cab_ids.append(res_uid)
            cab_texts.append(cab_text)

            extras = {"dataset_uid": dataset_uid}

            cab_extras.append((res_uid, extras))

            # CONTENIDO
            mean_vec, n_rows, payload, truncated = media_embeddings_contenido_csv(res, model)
            if mean_vec is not None:
                procesados = 1
                con_ids.append(res_uid)
                con_vecs.append(mean_vec)
                con_texts.append(payload)

                e2 = dict(extras)
                e2["num_rows_used"] = n_rows
                e2["payload_truncated"] = truncated
                con_extras.append((res_uid, e2))

        # UPSERTS
        if cab_texts:
            emb = model.encode(cab_texts, batch_size=BATCH_SIZE, normalize_embeddings=True)
            emb = np.asarray(emb).tolist()
            qdrant_upsert(COL_CAB, cab_ids, emb, cab_texts, extras={k: v for k, v in cab_extras})

        if con_vecs:
            qdrant_upsert(COL_CON, con_ids, con_vecs, con_texts, extras={k: v for k, v in con_extras})


# ============================================================== #
# ESTADÍSTICAS DEL MODELO
# ============================================================== #
def guardar_estadisticas_modelo(tiempo):
    try:
        # Petición al endpoint /metrics de Qdrant
        url = f"{QDRANT_URL.rstrip('/')}/metrics"
        headers = {"Authorization": f"Bearer {QDRANT_API_KEY}"} if QDRANT_API_KEY else {}
        r = requests.get(url, headers=headers, verify=REQ_VERIFY)
        text = r.text

        # Extraer memoria residente
        match = re.search(r"^memory_resident_bytes\s+(\d+(?:\.\d+)?)$", text, re.M)
        if not match:
            return

        mem_bytes = float(match.group(1))
        espacio_ram = f"{round(mem_bytes / (1024 ** 3), 4)}GiB"

        # Crear JSON final
        stats = {
            "tiempo_indexacion": tiempo,
            "espacio_ram": espacio_ram
        }

        # Nombre del archivo en función del modelo usado
        out_file = MODEL_STATS_DIR / f"{MODEL_NAME.split('/')[-1]}.json"

        out_file.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")

        print(f"[STATS] Estadísticas guardadas en {out_file}")

    except Exception as e:
        print(f"[estadisticas][ERROR] {e}")

# ============================================================== #
# MAIN
# ============================================================== #
def main():

    torch.cuda.empty_cache()

    print("Inicializando modelo…", flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print(f"Usando dispositivo: {device}", flush=True)

    # Heartbeat durante carga
    hb_active = True

    def heartbeat():
        while hb_active:
            print("Cargando modelo… sigue en progreso", flush=True)
            time.sleep(5)

    import threading
    hb_thread = threading.Thread(target=heartbeat, daemon=True)
    hb_thread.start()

    try:
        model = SentenceTransformer(MODEL_NAME, device=device)
    finally:
        hb_active = False

    print("Modelo cargado correctamente.", flush=True)

    if MODEL_TO_16:
        model.to(torch.float16)

    # Determinar tokens máximos del modelo
    try:
        if hasattr(model, "get_max_seq_length"):
            MODEL_MAX_TOKENS = int(model.get_max_seq_length())
        else:
            MODEL_MAX_TOKENS = int(model.tokenizer.model_max_length)
    except:
        MODEL_MAX_TOKENS = 512

    # Cargar metadatos
    ids, titulos, descripciones, extras_titles, extras_desc = cargar_metadatos()

    if not ids:
        print("No hay metadatos para indexar.")
        sys.exit(0)

    print("Indexando títulos y descripciones…", flush=True)

    t0 = time.time()

    titulos_clip = [clip_for_model(t) for t in titulos]
    descripciones_clip = [clip_for_model(d) for d in descripciones]

    # -----------------------------
    # Indexación TITULOS / DESCRIPCIONES
    # -----------------------------
    for i in range(0, len(ids), BATCH_SIZE):
        batch_ids = ids[i : i + BATCH_SIZE]
        batch_tit = titulos_clip[i : i + BATCH_SIZE]
        batch_desc = descripciones_clip[i : i + BATCH_SIZE]

        emb_tit = model.encode(batch_tit, batch_size=BATCH_SIZE, normalize_embeddings=True).tolist()
        emb_desc = model.encode(batch_desc, batch_size=BATCH_SIZE, normalize_embeddings=True).tolist()

        qdrant_upsert(COL_TIT, batch_ids, emb_tit, batch_tit, extras=extras_titles)
        qdrant_upsert(COL_DESC, batch_ids, emb_desc, batch_desc, extras=extras_desc)

    # -----------------------------
    # Indexación CABECERAS + CONTENIDOS
    # -----------------------------
    print("Indexando recursos (cabeceras y contenidos)…", flush=True)
    indexar_recursos(model)

    t1 = time.time() - t0
    print(f"Indexación completada en {t1}s", flush=True)

    guardar_estadisticas_modelo(t1)



if __name__ == "__main__":
    main()