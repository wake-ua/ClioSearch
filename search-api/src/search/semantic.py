# Script intermedio entre search y db para gestionar las tareas semánticas
import json
import os
import pandas as pd
import torch
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from dateutil.parser import parse
from sentence_transformers import SentenceTransformer
from sklearn.cluster import DBSCAN, OPTICS

# Importación de componentes del buscador (rutas corregidas)
from search.utils import normalizar_texto, traducir_fecha_es
from search.config import USE_E5_PROMPT, USAR_PROMPT_EMBEDDING, MODEL_TO_16

# ============================================================================================================================== #
os.environ["TOKENIZERS_PARALLELISM"] = "true"  # Activar paralelismo
# ============================================================================================================================== #

class SemanticEngine:
    def __init__(self, model_name, db, generative, logger):
        self.logger = logger
        self.logger.info("Created Semantic Engine")

        # Seleccionar GPU o CPU y cargar modelo de SentenceTransformer
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = SentenceTransformer(model_name, trust_remote_code=True, device=device)
        if MODEL_TO_16:
            self.model.to(torch.float16)

        # Vincular otros componentes del buscador
        self.db = db
        self.generative = generative

        # Recuperar colecciones de datasets (sin cambios)
        self.col_titulo = db.get_collection("titulos")
        self.col_desc = db.get_collection("descripciones")
        self.col_headers = db.get_collection("cabeceras")
        self.col_data = db.get_collection("contenido")

        # Recuperar colecciones de soluciones CRED
        self.col_sol_titulo = db.get_soluciones_collection("soluciones_titulos")
        self.col_sol_desc   = db.get_soluciones_collection("soluciones_descripciones")

    # -----------------------------------------------------------------------------------------------------------
    # Función del endpoint "similar"
    def similar_items(self, query, k=10):
        emb = self.model.encode(query, normalize_embeddings=True).tolist()

        res = self.col_titulo.query(query_embeddings=[emb], n_results=k, with_payload=True)

        ids = res.get('ids', [])
        dists = res.get('distances', [])
        payloads = res.get('payloads', [])

        if ids and isinstance(ids[0], list):
            ids = ids[0]
        if dists and isinstance(dists[0], list):
            dists = dists[0]
        if payloads and isinstance(payloads[0], list):
            payloads = payloads[0]

        resultados = []
        for i, id_ in enumerate(ids):
            score = 1 - float(dists[i]) if i < len(dists) else None
            title = payloads[i].get("text", "") if i < len(payloads) else ""
            resultados.append({
                "id": id_,
                "score": score,
                "title": title,
                "payload": payloads[i] if i < len(payloads) else {}
            })

        return {
            "query": query,
            "results": resultados
        }

    # -----------------------------------------------------------------------------------------------------------
    def embed(self, text):
        text = normalizar_texto(text)

        if USE_E5_PROMPT:
            text = f"query: {text}"

        if USAR_PROMPT_EMBEDDING:
            task = "Given a user query about open data, retrieve relevant entries that best match the information need."
            text = f"Instruct: {task}\nQuery: {text}"

        return self.model.encode(text, normalize_embeddings=True)

    # -----------------------------------------------------------------------------------------------------------
    def _filter_results_by_allowed_ds(self, results, allowed_ds):
        for key in ("descripciones", "cabeceras", "contenidos"):
            data = results.get(key)
            if not data:
                continue
            triples = [
                (id_, sim, payload)
                for id_, sim, payload in zip(
                    data.get("ids", []),
                    data.get("similarities", []),
                    data.get("payloads", []),
                )
                if (payload or {}).get("dataset_uid") in allowed_ds
            ]
            results[key] = {
                "ids": [t[0] for t in triples],
                "similarities": [t[1] for t in triples],
                "payloads": [t[2] for t in triples],
            }

    # -----------------------------------------------------------------------------------------------------------
    # Consulta las 4 colecciones de datasets en paralelo (sin cambios)
    def query_collections(self, query, k=None, filters=None):
        emb = self.embed(query)
        collections = self.db.get_all_collections()
        results = {}
        allowed_ds = set()

        def run_query(name, collection):
            use_filters = None
            return name, collection.query(
                query_embeddings=[emb],
                n_results=k,
                filters=use_filters,
                with_payload=True,
            )

        with ThreadPoolExecutor(max_workers=len(collections)) as executor:
            futures = [
                executor.submit(run_query, name, collection)
                for name, collection in collections.items()
            ]

            for future in futures:
                name, data = future.result()
                ids = data["ids"]
                dists = data["distances"]
                payloads = data["payloads"]

                similarities = [1.0 - d for d in dists] if dists else []

                results[name] = {
                    "ids": ids,
                    "similarities": similarities,
                    "payloads": payloads,
                }

                if name == "titulos" and filters:
                    allowed_ds = {(payloads[i] or {}).get("dataset_uid") for i in range(len(ids))}
                    allowed_ds.discard(None)

        if allowed_ds:
            self._filter_results_by_allowed_ds(results, allowed_ds)

        return (
            results.get("titulos", {}),
            results.get("descripciones", {}),
            results.get("cabeceras", {}),
            results.get("contenidos", {}),
        )

    # -----------------------------------------------------------------------------------------------------------
    # Nuevo: consulta las 2 colecciones de soluciones en paralelo
    def query_soluciones_collections(self, query, k=None, filters=None):
        """
        Consulta soluciones_titulos y soluciones_descripciones en paralelo.
        Devuelve (tit, des) con la misma estructura que query_collections.
        Los filtros se pasan directamente a Qdrant (se aplican en la búsqueda vectorial).
        """
        emb = self.embed(query)
        collections = self.db.get_all_soluciones_collections()
        results = {}

        def run_query(name, collection):
            return name, collection.query(
                query_embeddings=[emb],
                n_results=k,
                filters=filters,
                with_payload=True,
            )

        with ThreadPoolExecutor(max_workers=len(collections)) as executor:
            futures = [
                executor.submit(run_query, name, collection)
                for name, collection in collections.items()
            ]
            for future in futures:
                name, data = future.result()
                similarities = [1.0 - d for d in data["distances"]] if data["distances"] else []
                results[name] = {
                    "ids":          data["ids"],
                    "similarities": similarities,
                    "payloads":     data["payloads"],
                }

        return (
            results.get("soluciones_titulos", {}),
            results.get("soluciones_descripciones", {}),
        )

    # ========================================================================================================================== #
    # CLUSTERING (NO DEFINITIVO)
    def group_by_similar_titles(self, items, eps=0.20, min_samples=2):
        if not items:
            self.logger.debug("[CLUSTER] empty_items")
            return []

        self.logger.debug("[CLUSTER] grouping_size=%s", len(items))

        titulos = [normalizar_texto(item["title"]) for item in items]

        embeddings = self.model.encode(titulos, normalize_embeddings=True)

        clustering = DBSCAN(eps=eps, min_samples=min_samples, metric='cosine')
        labels = clustering.fit_predict(embeddings)

        n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
        n_outliers = list(labels).count(-1)

        self.logger.debug("[CLUSTER] labels=%s", labels)
        self.logger.debug(
            "[CLUSTER] clusters=%s outliers=%s",
            n_clusters,
            n_outliers,
        )

        grupos = defaultdict(list)
        for label, item in zip(labels, items):
            grupos[label].append(item)

        agrupado = []
        for label, grupo in grupos.items():
            titulos_grupo = [item["title"] for item in grupo]

            # título representativo
            titulo_representativo = titulos_grupo[0]

            self.logger.debug(
                "[CLUSTER] group=%s size=%s representative_title=%s",
                label,
                len(grupo),
                titulo_representativo,
            )

            fechas = []
            geos = []

            for item in grupo:
                json_object = json.loads(item["json"])
                temporal = json_object.get("temporal")
                geo = json_object.get("geo")

                if geo:
                    geos.append(geo)

                # Normalizar temporal
                if isinstance(temporal, dict):
                    temporal = [temporal]
                elif not isinstance(temporal, list):
                    temporal = []

                for t in temporal:
                    if not isinstance(t, dict):
                        continue

                    start = t.get("startDate")
                    end = t.get("endDate")

                    try:
                        if start:
                            fechas.append(parse(traducir_fecha_es(start)))
                        if end:
                            fechas.append(parse(traducir_fecha_es(end)))
                    except Exception as e:
                        self.logger.exception(
                            "[CLUSTER] error_parsing_dates start=%s end=%s err=%s",
                            start,
                            end,
                            e,
                        )

                fecha_min = min(fechas).strftime("%Y-%m-%d") if fechas else None
                fecha_max = max(fechas).strftime("%Y-%m-%d") if fechas else None

            self.logger.debug(
                "[CLUSTER] temporal_range=[%s -> %s]",
                fecha_min,
                fecha_max,
            )

            if len(geos) > 0:
                comun_set = set()
                prov_set = set()
                muni_set = set()

                for geo in geos:
                    geo_str = str(geo).strip()
                    matches = self.df_jerarquia[
                        (self.df_jerarquia["municipio"] == geo_str) |
                        (self.df_jerarquia["provincia"] == geo_str) |
                        (self.df_jerarquia["comunidad_au"] == geo_str)
                    ]
                    if not matches.empty:
                        comun_set.update(matches["comunidad_au"].unique())
                        prov_set.update(matches["provincia"].unique())
                        muni_set.update(matches["municipio"].unique())
                    else:
                        self.logger.debug("[GEO] not_found_in_hierarchy=%s", geo_str)

                geo_final = (
                    list(comun_set)[0].title() if len(comun_set) == 1 else
                    list(prov_set)[0].title() if len(prov_set) == 1 else
                    list(muni_set)[0].title() if len(muni_set) == 1 else
                    "España"
                )

                self.logger.debug("[CLUSTER] geo=%s", geo_final)

            agrupado.append({
                "representative_title": titulo_representativo,
                "items": grupo
            })

            self.logger.debug("[CLUSTER] group_end")

        return agrupado