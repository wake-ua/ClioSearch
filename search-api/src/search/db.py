# Script para la gestión del acceso a Qdrant
import logging
import requests
from requests.adapters import HTTPAdapter

# Importación del config del servicio (estructura actual: src/search)
from search.config import (
    QDRANT_URL,
    QDRANT_API_KEY,
    CACERT_PATH,
    QDRANT_HTTP_POOL_CONNECTIONS,
    QDRANT_HTTP_POOL_MAXSIZE,
)

# Verificación TLS para requests
VERIFY_TLS = str(CACERT_PATH) if CACERT_PATH.exists() else False
logger = logging.getLogger("clio.db")


# ==========================================================
# Excepción para errores de acceso a Qdrant
# ==========================================================
class QdrantAccessException(Exception):
    def __init__(self, message, status_code=None, response=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


# ==========================================================
# Wrapper de una colección de Qdrant
# ==========================================================
class CollectionWrapper:
    def __init__(self, name, api_url, headers, cacert_path, session):
        self.name = name
        self.api_url = api_url
        self.headers = headers
        self.cacert_path = str(cacert_path) if cacert_path else False
        self.session = session

    # Ejecuta una búsqueda vectorial sobre la colección
    def query(self, query_embeddings, n_results, filters=None, with_payload=False, with_vector=False):
        try:
            vector = query_embeddings[0]
            if hasattr(vector, "tolist"):
                vector = vector.tolist()

            body = {
                "vector": vector,
                "limit": int(n_results),
                "with_payload": with_payload,
                "with_vector": with_vector,
            }

            if filters:
                body["filter"] = filters

            resp = self.session.post(
                f"{self.api_url}/collections/{self.name}/points/search",
                headers=self.headers,
                verify=self.cacert_path,
                json=body,
                timeout=20,
            )

            if resp.status_code != 200:
                raise QdrantAccessException(
                    f"Qdrant query failed (status {resp.status_code}): {resp.text}",
                    status_code=resp.status_code,
                    response=resp.text,
                )

            result = resp.json().get("result", []) or []
            ids = [str(p["id"]) for p in result]
            distances = [1.0 - float(p.get("score", 0.0)) for p in result]
            payloads = [p.get("payload", {}) for p in result] if with_payload else []

            return {
                "ids": ids,
                "distances": distances,
                "payloads": payloads,
            }

        except Exception as e:
            raise QdrantAccessException(
                f"[CollectionWrapper] Error in query for {self.name}: {e}"
            )


# ==========================================================
# Motor de acceso a Qdrant (singleton)
# ==========================================================
class DbEngine:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DbEngine, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self.session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=QDRANT_HTTP_POOL_CONNECTIONS,
            pool_maxsize=QDRANT_HTTP_POOL_MAXSIZE,
            pool_block=True,
        )
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.headers = {
            "Content-Type": "application/json",
            "api-key": QDRANT_API_KEY,
        }

        # ── Colecciones de datasets (sin cambios) ─────────────────
        self.collections = {
            "titulos":      CollectionWrapper("titulos",      QDRANT_URL, self.headers, VERIFY_TLS, self.session),
            "descripciones": CollectionWrapper("descripciones", QDRANT_URL, self.headers, VERIFY_TLS, self.session),
            "cabeceras":    CollectionWrapper("cabeceras",    QDRANT_URL, self.headers, VERIFY_TLS, self.session),
            "contenidos":   CollectionWrapper("contenidos",   QDRANT_URL, self.headers, VERIFY_TLS, self.session),
        }

        # ── Colecciones de soluciones CRED ────────────────────────
        self.collections_soluciones = {
            "soluciones_titulos":      CollectionWrapper("soluciones_titulos",      QDRANT_URL, self.headers, VERIFY_TLS, self.session),
            "soluciones_descripciones": CollectionWrapper("soluciones_descripciones", QDRANT_URL, self.headers, VERIFY_TLS, self.session),
        }

        # Debug inicial — datasets
        for name, wrapper in self.collections.items():
            count = self._count_collection(wrapper.name)
            logger.info("[QDRANT] Collection %s: %s documents", name, count)

        # Debug inicial — soluciones
        for name, wrapper in self.collections_soluciones.items():
            count = self._count_collection(wrapper.name)
            logger.info("[QDRANT] Collection %s: %s documents", name, count)

    def get_collection(self, name):
        return self.collections.get(name)

    def get_all_collections(self):
        return self.collections

    # ── Nuevo: acceso a colecciones de soluciones ─────────────────
    def get_soluciones_collection(self, name):
        return self.collections_soluciones.get(name)

    def get_all_soluciones_collections(self):
        return self.collections_soluciones

    def close(self):
        if getattr(self, "session", None):
            self.session.close()

    # Cuenta los elementos de una colección
    def _count_collection(self, collection_name):
        try:
            resp = self.session.get(
                f"{QDRANT_URL}/collections/{collection_name}",
                headers=self.headers,
                verify=VERIFY_TLS,
                timeout=20,
            )
            if resp.status_code == 200:
                return resp.json().get("result", {}).get("points_count", 0)
        except Exception as e:
            logger.warning("[QDRANT] Error counting collection %s: %s", collection_name, e)
        return 0

    # Devuelve payloads por lista de IDs
    def get_payloads_bulk(self, collection_name, ids):
        if not ids:
            return {}

        try:
            resp = self.session.post(
                f"{QDRANT_URL}/collections/{collection_name}/points",
                headers=self.headers,
                verify=VERIFY_TLS,
                json={"ids": ids, "with_payload": True},
                timeout=20,
            )

            if resp.status_code != 200:
                raise QdrantAccessException(
                    f"Qdrant get_payloads_bulk failed (status {resp.status_code}): {resp.text}",
                    status_code=resp.status_code,
                    response=resp.text,
                )

            return {
                str(p.get("id")): p.get("payload", {}) or {}
                for p in resp.json().get("result", [])
            }

        except Exception as e:
            raise QdrantAccessException(
                f"[DbEngine] Error in get_payloads_bulk({collection_name}): {e}"
            )

    # Devuelve todos los datos de un dataset por su UID
    def get_item(self, dataset_uid):
        try:
            payload_title = self._get_first_payload_by_dataset("titulos", dataset_uid)
            payload_desc = self._get_first_payload_by_dataset("descripciones", dataset_uid)
            payload_head = self._get_first_payload_by_dataset("cabeceras", dataset_uid)
            payload_cont = self._get_first_payload_by_dataset("contenidos", dataset_uid)

            if any([payload_title, payload_desc, payload_head, payload_cont]):
                meta_src = payload_title or payload_desc
                return {
                    "hits": [
                        {
                            "_source": {
                                "title": payload_title.get("text", ""),
                                "description": payload_desc.get("text", ""),
                                "header": payload_head.get("text", ""),
                                "content": payload_cont.get("text", ""),
                                "theme": meta_src.get("theme"),
                                "temporal": meta_src.get("temporal"),
                                "geo": meta_src.get("geo"),
                                "resources": meta_src.get("resources", []),
                                "source": meta_src.get("source", ""),
                            }
                        }
                    ],
                    "total": {"value": 1},
                }

            return {"hits": [], "total": {"value": 0}}

        except Exception as e:
            raise QdrantAccessException(f"[DbEngine] Error in get_item: {e}")

    # Devuelve el primer payload de una colección para un dataset_uid
    def _get_first_payload_by_dataset(self, collection, dataset_uid):
        try:
            body = {
                "filter": {
                    "must": [
                        {"key": "dataset_uid", "match": {"value": dataset_uid}}
                    ]
                },
                "with_payload": True,
                "limit": 1,
            }

            resp = self.session.post(
                f"{QDRANT_URL}/collections/{collection}/points/scroll",
                headers=self.headers,
                verify=VERIFY_TLS,
                json=body,
                timeout=20,
            )

            if resp.status_code != 200:
                raise QdrantAccessException(
                    f"Qdrant _get_first_payload_by_dataset failed (status {resp.status_code}): {resp.text}",
                    status_code=resp.status_code,
                    response=resp.text,
                )

            pts = resp.json().get("result", {}).get("points", [])
            return pts[0].get("payload", {}) or {} if pts else {}

        except Exception as e:
            raise QdrantAccessException(
                f"[DbEngine] Error in _get_first_payload_by_dataset({collection}): {e}"
            )

    # Devuelve todos los payloads de un dataset en una colección
    def get_all_resources_by_dataset_uid(self, collection, dataset_uid):
        try:
            body = {
                "filter": {
                    "must": [
                        {"key": "dataset_uid", "match": {"value": dataset_uid}}
                    ]
                },
                "with_payload": True,
                "limit": 1000,
            }

            resp = self.session.post(
                f"{QDRANT_URL}/collections/{collection}/points/scroll",
                headers=self.headers,
                verify=VERIFY_TLS,
                json=body,
                timeout=20,
            )

            if resp.status_code != 200:
                raise QdrantAccessException(
                    f"Qdrant get_all_resources_by_dataset_uid failed (status {resp.status_code}): {resp.text}",
                    status_code=resp.status_code,
                    response=resp.text,
                )

            pts = resp.json().get("result", {}).get("points", [])
            return [pt.get("payload", {}) or {} for pt in pts]

        except Exception as e:
            raise QdrantAccessException(
                f"[DbEngine] Error in get_all_resources_by_dataset_uid({collection}): {e}"
            )

    # Búsqueda filtrada sin query — datasets (sin cambios)
    def get_filtered_items(self, filters, limit=None, page_size=1000):
        items = []
        offset = None

        try:
            while True:
                if limit is None:
                    batch_limit = page_size
                else:
                    remaining = limit - len(items)
                    if remaining <= 0:
                        break
                    batch_limit = min(page_size, remaining)

                body = {
                    "filter": filters,
                    "with_payload": True,
                    "limit": batch_limit,
                }
                if offset is not None:
                    body["offset"] = offset

                resp = self.session.post(
                    f"{QDRANT_URL}/collections/titulos/points/scroll",
                    headers=self.headers,
                    verify=VERIFY_TLS,
                    json=body,
                    timeout=20,
                )

                if resp.status_code != 200:
                    raise QdrantAccessException(
                        f"Qdrant get_filtered_items failed ({resp.status_code}): {resp.text}"
                    )

                result = resp.json().get("result", {}) or {}
                pts = result.get("points", []) or []

                for pt in pts:
                    payload = pt.get("payload", {}) or {}
                    items.append({
                        "id": payload.get("dataset_uid"),
                        "data_space": payload.get("data_space"),
                        "identifier": payload.get("identifier"),
                        "asset_id": payload.get("asset_id"),
                        "participant": payload.get("participant"),
                        "title": payload.get("text", ""),
                        "description": payload.get("description", ""),
                        "keywords": payload.get("keywords", []),
                        "content_type": payload.get("content_type"),
                        "in_series": payload.get("in_series"),
                        "issued": payload.get("issued"),
                        "modified": payload.get("modified"),
                        "accrual_periodicity": payload.get("accrual_periodicity"),
                        "temporal_resolution": payload.get("temporal_resolution"),
                        "temporal": payload.get("temporal"),
                        "spatial": payload.get("spatial"),
                        "access_rights": payload.get("access_rights"),
                        "sample_asset_id": payload.get("sample_asset_id"),
                        "resource_paths": payload.get("resource_paths", []),
                    })

                next_offset = result.get("next_page_offset")
                if next_offset is None or not pts:
                    break
                offset = next_offset

            return items

        except Exception as e:
            raise QdrantAccessException(f"[DbEngine] Error in get_filtered_items: {e}")

    # ── Nuevo: búsqueda filtrada sin query — soluciones CRED ──────
    def get_filtered_soluciones(self, filters, limit=None, page_size=500):
        """
        Equivalente a get_filtered_items pero para soluciones_titulos.
        Mapea los campos del payload de soluciones.
        """
        items = []
        offset = None

        try:
            while True:
                if limit is None:
                    batch_limit = page_size
                else:
                    remaining = limit - len(items)
                    if remaining <= 0:
                        break
                    batch_limit = min(page_size, remaining)

                body = {
                    "filter": filters,
                    "with_payload": True,
                    "limit": batch_limit,
                }
                if offset is not None:
                    body["offset"] = offset

                resp = self.session.post(
                    f"{QDRANT_URL}/collections/soluciones_titulos/points/scroll",
                    headers=self.headers,
                    verify=VERIFY_TLS,
                    json=body,
                    timeout=20,
                )

                if resp.status_code != 200:
                    raise QdrantAccessException(
                        f"Qdrant get_filtered_soluciones failed ({resp.status_code}): {resp.text}"
                    )

                result = resp.json().get("result", {}) or {}
                pts = result.get("points", []) or []

                for pt in pts:
                    payload = pt.get("payload", {}) or {}
                    items.append({
                        "id":                payload.get("solucion_uid"),
                        "nombre":            payload.get("nombre", ""),
                        "descripcion":       payload.get("descripcion", ""),
                        "entidad":           payload.get("entidad", ""),
                        "sector":            payload.get("sector", ""),
                        "categoria":         payload.get("categoria", ""),
                        "propuesta_de_valor": payload.get("propuesta_de_valor", ""),
                        "sobre_la_entidad":  payload.get("sobre_la_entidad", ""),
                        "url_herramienta":   payload.get("url_herramienta", ""),
                        "url_detalle":       payload.get("url_detalle", ""),
                        "fuente":            payload.get("fuente", "CRED"),
                    })

                next_offset = result.get("next_page_offset")
                if next_offset is None or not pts:
                    break
                offset = next_offset

            return items

        except Exception as e:
            raise QdrantAccessException(f"[DbEngine] Error in get_filtered_soluciones: {e}")

    # Recupera un payload individual por ID
    def _get_payload(self, collection, id):
        try:
            resp = self.session.post(
                f"{QDRANT_URL}/collections/{collection}/points",
                headers=self.headers,
                verify=VERIFY_TLS,
                json={"ids": [id], "with_payload": True},
                timeout=20,
            )

            if resp.status_code != 200:
                raise QdrantAccessException(
                    f"Qdrant _get_payload failed (status {resp.status_code}): {resp.text}",
                    status_code=resp.status_code,
                    response=resp.text,
                )

            results = resp.json().get("result", [])
            return results[0].get("payload", {}) or {} if results else {}

        except Exception as e:
            raise QdrantAccessException(
                f"[DbEngine] Error in _get_payload({collection}): {e}"
            )