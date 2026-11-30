# Script para gestionar la lógica de las búsquedas y accesos a "db" para la recuperación de los datos
import pickle
import re
import time
import unicodedata

from sentence_transformers import SentenceTransformer

# Importación de componentes del buscador (estructura actual: src/search)
from search.config import (
    FLAG_ADICIONAL_GENERATIVO,
    FLAG_NO_RESULTADOS_GENERATIVO,
    QUERY_CLASSIFIER_PATH,
    SCORES_PESOS,
    UMBRAL_SIMILITUD,
    UMBRAL_SIMILITUD_GENERATIVO,
    FINAL_SCORE_CUTOFF,
    RERANK_TOP_N,
    MIN_QUERY_TOKENS_FOR_OVERLAP,
    MIN_QUERY_TERM_OVERLAP,
    MIN_QUERY_TOKEN_LENGTH,
    LEXICAL_BYPASS_SCORE_RATIO,
    INTENT_MAX_KEYWORDS,
    TOP_N,
    K_MAX,
    # ── Nuevas variables para soluciones ──────────────────────────
    SCORES_PESOS_SOLUCIONES,
    UMBRAL_SIMILITUD_SOLUCIONES,
    UMBRAL_SIMILITUD_GENERATIVO_SOLUCIONES,
    FINAL_SCORE_CUTOFF_SOLUCIONES,
    TOP_N_SOLUCIONES,
    K_MAX_SOLUCIONES,
)

from search.db import QdrantAccessException

# ==============================================================================================================================
RESPUESTA_ADICIONAL = (
    ""
)
RESPUESTA_NO_RESULTADOS = "<p>Unfortunately, we do not currently have those data.</p>"
RESPUESTA_NO_RESULTADOS_SOLUCIONES = "No se han encontrado soluciones que coincidan con tu búsqueda."

# Modelo fijo para el clasificador de queries — NO cambiar.
# El pickle fue entrenado con este modelo (384 dims) y no es regenerable.
# Es independiente del modelo principal de embeddings semánticos.
CLASSIFIER_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# ==============================================================================================================================


class SearchEngine:
    def __init__(self, db, generative, semantic, logger):
        # Vincular otros componentes del buscador
        self.db = db
        self.generative = generative
        self.semantic = semantic
        self.logger = logger
        self.logger.info("Created Search Engine")

        # Cargamos el clasificador de intención
        self.query_classifier = pickle.load(open(QUERY_CLASSIFIER_PATH, "rb"))

        # Modelo dedicado exclusivamente al clasificador.
        # Debe ser siempre paraphrase-multilingual-MiniLM-L12-v2 (384 dims)
        # para que sea compatible con el pickle. No usar self.semantic.model aquí.
        self.logger.info("[CLASSIFIER] Loading classifier model: %s", CLASSIFIER_MODEL_NAME)
        self.classifier_model = SentenceTransformer(CLASSIFIER_MODEL_NAME)
        self.logger.info("[CLASSIFIER] Classifier model loaded OK")

        # ── Parámetros datasets ────────────────────────────────────
        self.pesos = SCORES_PESOS
        self.umbral_similitud = UMBRAL_SIMILITUD
        self.umbral_similitud_generativo = UMBRAL_SIMILITUD_GENERATIVO
        self.final_score_cutoff = FINAL_SCORE_CUTOFF
        self.rerank_top_n = RERANK_TOP_N
        self.min_query_tokens_for_overlap = MIN_QUERY_TOKENS_FOR_OVERLAP
        self.min_query_term_overlap = MIN_QUERY_TERM_OVERLAP
        self.min_query_token_length = MIN_QUERY_TOKEN_LENGTH
        self.lexical_bypass_score_ratio = LEXICAL_BYPASS_SCORE_RATIO
        self.intent_max_keywords = INTENT_MAX_KEYWORDS
        self.top_n = TOP_N
        self.k = K_MAX

        # ── Parámetros soluciones ──────────────────────────────────
        self.pesos_soluciones = SCORES_PESOS_SOLUCIONES
        self.umbral_similitud_soluciones = UMBRAL_SIMILITUD_SOLUCIONES
        self.umbral_similitud_generativo_soluciones = UMBRAL_SIMILITUD_GENERATIVO_SOLUCIONES
        self.final_score_cutoff_soluciones = FINAL_SCORE_CUTOFF_SOLUCIONES
        self.top_n_soluciones = TOP_N_SOLUCIONES
        self.k_soluciones = K_MAX_SOLUCIONES

        self.stopwords = {
            "the", "and", "for", "with", "from", "into", "that", "this", "are", "was", "were",
            "los", "las", "del", "que", "para", "con", "una", "uno", "unos", "unas", "por", "sobre",
            "entre", "como", "desde", "hasta", "sus", "sin", "más", "menos", "datos", "dataset",
        }

    # ==========================================================================================================================
    def _extract_tokens(self, text):
        # Quitar tildes/diéresis/ñ antes de tokenizar: si no, "cáncer" -> "ncer"
        # y "población" -> "poblaci", y nunca coinciden con nada.
        text = unicodedata.normalize("NFKD", (text or "").lower())
        text = "".join(c for c in text if not unicodedata.combining(c))
        tokens = re.findall(r"[a-z0-9]{2,}", text)
        return {
            tok for tok in tokens
            if len(tok) >= self.min_query_token_length and tok not in self.stopwords
        }

    # ==========================================================================================================================
    def _lexical_overlap_filter(self, query, hits):
        query_tokens = self._extract_tokens(query)
        if len(query_tokens) < self.min_query_tokens_for_overlap:
            return hits

        # Filtro híbrido: un hit sin palabras en común se conserva igualmente si su
        # score está muy cerca del mejor (p.ej. "olive oil production" -> "aceite de
        # oliva"). Sin esto, el filtro léxico elimina todas las coincidencias entre idiomas.
        ratio = getattr(self, "lexical_bypass_score_ratio", 0.0)
        top_score = max((float(h.get("score", 0.0)) for h in hits), default=0.0)
        bypass_score = top_score * ratio if ratio > 0 else float("inf")

        kept = []
        for hit in hits:
            if float(hit.get("score", 0.0)) >= bypass_score:
                kept.append(hit)
                continue
            text = " ".join([
                str(hit.get("title", "")),
                str(hit.get("description", "")),
                " ".join(hit.get("keywords", []) or []),
                str(hit.get("participant", "")),
                str(hit.get("data_space", "")),
                str(hit.get("content_type", "")),
            ])
            hit_tokens = self._extract_tokens(text)
            overlap = len(query_tokens.intersection(hit_tokens))
            if overlap >= min(self.min_query_term_overlap, len(query_tokens)):
                kept.append(hit)

        self.logger.debug(
            "[LEXICAL FILTER] query_tokens=%s hits_before=%s hits_after=%s",
            len(query_tokens),
            len(hits),
            len(kept),
        )
        return kept

    # ==========================================================================================================================
    # Filtro léxico adaptado para soluciones (campos distintos)
    def _lexical_overlap_filter_soluciones(self, query, hits):
        query_tokens = self._extract_tokens(query)
        if len(query_tokens) < self.min_query_tokens_for_overlap:
            return hits

        kept = []
        for hit in hits:
            text = " ".join([
                str(hit.get("nombre", "")),
                str(hit.get("descripcion", "")),
                str(hit.get("entidad", "")),
                str(hit.get("sector", "")),
                str(hit.get("categoria", "")),
                str(hit.get("propuesta_de_valor", "")),
            ])
            hit_tokens = self._extract_tokens(text)
            overlap = len(query_tokens.intersection(hit_tokens))
            if overlap >= min(self.min_query_term_overlap, len(query_tokens)):
                kept.append(hit)

        self.logger.debug(
            "[LEXICAL FILTER SOL] query_tokens=%s hits_before=%s hits_after=%s",
            len(query_tokens),
            len(hits),
            len(kept),
        )
        return kept

    # ==========================================================================================================================
    def _final_relevance_cutoff(self, hits):
        if not self.final_score_cutoff:
            return hits
        filtered = [h for h in hits if float(h.get("score", 0.0)) >= self.final_score_cutoff]
        self.logger.debug(
            "[SCORE FILTER] cutoff=%s hits_before=%s hits_after=%s",
            self.final_score_cutoff,
            len(hits),
            len(filtered),
        )
        return filtered

    def _final_relevance_cutoff_soluciones(self, hits):
        if not self.final_score_cutoff_soluciones:
            return hits
        filtered = [h for h in hits if float(h.get("score", 0.0)) >= self.final_score_cutoff_soluciones]
        self.logger.debug(
            "[SCORE FILTER SOL] cutoff=%s hits_before=%s hits_after=%s",
            self.final_score_cutoff_soluciones,
            len(hits),
            len(filtered),
        )
        return filtered

    # ==========================================================================================================================
    # Función del endpoint "search" para la ejecución de queries — datasets (sin cambios)
    def search(self, text, filters=None):
        self.logger.info("[SEARCH] query=%s", text)
        ini_query = time.time()

        # Usamos classifier_model (384 dims, fijo) en lugar de self.semantic.model
        # para que sea compatible con el pickle del clasificador SVC.
        query_type = self.query_classifier.predict(self.classifier_model.encode([text])).tolist()[0]

        self.logger.info(
            "[SEARCH] query_type=%s classify_duration_s=%.3f",
            "intent" if query_type == 1 else "keyword",
            time.time() - ini_query,
        )

        if query_type == 1:
            ini_get_keywords = time.time()

            keywords = self.generative.get_keywords(text)

            self.logger.debug(
                "[INTENT] keyword_generation_duration_s=%.3f generated_keywords=%s",
                time.time() - ini_get_keywords,
                len(getattr(keywords, "keywords", []) or []),
            )

            return self.get_intent_results(keywords, text, filters)

        return self.get_keyword_results(text, filters)

    # ==========================================================================================================================
    # Nuevo: entrada pública para búsqueda de soluciones
    def search_soluciones(self, text, filters=None):
        """
        Punto de entrada para la búsqueda de soluciones CRED.
        Reutiliza el mismo clasificador keyword/intent que /search,
        pero delega en métodos propios de soluciones.
        """
        self.logger.info("[SEARCH SOL] query=%s", text)
        ini_query = time.time()

        query_type = self.query_classifier.predict(
            self.classifier_model.encode([text])
        ).tolist()[0]

        self.logger.info(
            "[SEARCH SOL] query_type=%s classify_duration_s=%.3f",
            "intent" if query_type == 1 else "keyword",
            time.time() - ini_query,
        )

        if query_type == 1:
            keywords = self.generative.get_keywords(text)
            return self.get_intent_results_soluciones(keywords, text, filters)

        return self.get_keyword_results_soluciones(text, filters)

    # ==========================================================================================================================
    def _dataset_uid_to_resource_id(self, results, payloads):
        ds_map = {}
        for id in results.keys():
            ds = (payloads.get(id) or {}).get("dataset_uid")
            if ds:
                ds_map[ds] = id
        return ds_map

    # ==========================================================================================================================
    def _map_dataset_uid_to_data(self, sims, payloads, sim_field, id_field, cand=None):
        if cand is None:
            cand = {}

        def res_key(pl):
            rp = pl.get("resource_path") or ""
            fn = pl.get("resource_fileName") or ""
            return f"{pl.get('dataset_uid')}:::{rp or fn}"

        for id, sim in sims.items():
            pl = payloads.get(id) or {}
            ds = pl.get("dataset_uid")
            if not ds:
                continue

            key = res_key(pl)

            it = cand.setdefault(
                key,
                {
                    "dataset_uid": ds,
                    "id_cab": None,
                    "sim_header": 0.0,
                    "id_con": None,
                    "sim_rows": 0.0,
                    "resource_path": pl.get("resource_path"),
                    "resource_fileName": pl.get("resource_fileName"),
                },
            )

            if sim > it[sim_field]:
                it[sim_field] = sim
                it[id_field] = id

        return cand

    # ==========================================================================================================================
    def _score_and_hit(
        self,
        key,
        it,
        ds_tit,
        ds_des,
        titulos,
        descripciones,
        p_tit,
        p_des,
        p_cab,
        p_con,
        threshold,
    ):
        ds = it["dataset_uid"]

        id_tit = ds_tit.get(ds)
        id_des = ds_des.get(ds)

        sim_tit = float(titulos.get(id_tit, 0.0)) if id_tit else 0.0
        sim_des = float(descripciones.get(id_des, 0.0)) if id_des else 0.0

        score = (
            self.pesos["title"] * sim_tit
            + self.pesos["description"] * sim_des
            + self.pesos["header"] * it["sim_header"]
            + self.pesos["rows"] * it["sim_rows"]
        )

        if score < (threshold or 0):
            return None

        pl_tit = p_tit.get(id_tit) if id_tit else {}
        pl_des = p_des.get(id_des) if id_des else {}
        pl_cab = p_cab.get(it["id_cab"]) if it["id_cab"] else {}
        pl_con = p_con.get(it["id_con"]) if it["id_con"] else {}

        # Fuente principal de metadatos del dataset
        meta_src = pl_tit or pl_des or {}

        # ------------------------------------------------------------------
        # TEXTO PRINCIPAL (fallback progresivo y robusto)
        # ------------------------------------------------------------------
        title = (
            pl_tit.get("text")
            or meta_src.get("title")
            or ""
        )

        description = (
            pl_des.get("text")
            or meta_src.get("description")
            or ""
        )

        # ------------------------------------------------------------------
        # HACK -> Metadatos para la WEB:
        # El título NO puede depender solo del embedding de "titulos".
        # Algunos espacios (ej. AgrospAI) no garantizan embedding de título.
        # ------------------------------------------------------------------
        return {
            # =========================
            # IDENTIDAD
            # =========================
            "id": key,
            "identifier": meta_src.get("identifier"),
            "asset_id": meta_src.get("asset_id"),
            "participant": meta_src.get("participant"),
            "data_space": meta_src.get("data_space"),

            # =========================
            # TEXTO PRINCIPAL
            # =========================
            "title": title,
            "description": description,

            # =========================
            # CLASIFICACIÓN
            # =========================
            "keywords": meta_src.get("keywords", []),
            "content_type": meta_src.get("content_type"),
            "in_series": meta_src.get("in_series"),

            # =========================
            # FECHAS / TEMPORALIDAD
            # =========================
            "issued": meta_src.get("issued"),
            "modified": meta_src.get("modified"),
            "accrual_periodicity": meta_src.get("accrual_periodicity"),
            "temporal_resolution": meta_src.get("temporal_resolution"),
            "temporal": meta_src.get("temporal"),

            # =========================
            # ESPACIAL
            # =========================
            "spatial": meta_src.get("spatial"),

            # =========================
            # ACCESO
            # =========================
            "access_rights": meta_src.get("access_rights"),

            # =========================
            # SAMPLE
            # =========================
            "sample_asset_id": meta_src.get("sample_asset_id"),

            # =========================
            # RECURSOS
            # =========================
            "resource_paths": meta_src.get("resource_paths", []),

            # =========================
            # SCORING (debug)
            # =========================
            "score": score,
            "sim_title": sim_tit,
            "sim_description": sim_des,
            "sim_header": it["sim_header"],
            "sim_rows": it["sim_rows"],
        }

    # ==========================================================================================================================
    # Nuevo: scoring para una solución individual
    def _score_and_hit_solucion(self, uid, sim_tit, sim_des, pl_tit, pl_des, threshold):
        """
        Calcula el score de una solución y devuelve el hit completo.
        pl_tit tiene el payload completo (viene de soluciones_titulos).
        """
        score = (
            self.pesos_soluciones["title"]       * sim_tit
            + self.pesos_soluciones["description"] * sim_des
        )

        if score < (threshold or 0):
            return None

        meta = pl_tit or pl_des or {}

        return {
            # Identidad
            "id":                uid,
            # Texto principal
            "nombre":            meta.get("nombre", meta.get("text", "")),
            "descripcion":       meta.get("descripcion", pl_des.get("text", "") if pl_des else ""),
            # Metadatos
            "entidad":           meta.get("entidad", ""),
            "sector":            meta.get("sector", ""),
            "categoria":         meta.get("categoria", ""),
            "propuesta_de_valor": meta.get("propuesta_de_valor", ""),
            "sobre_la_entidad":  meta.get("sobre_la_entidad", ""),
            "url_herramienta":   meta.get("url_herramienta", ""),
            "url_detalle":       meta.get("url_detalle", ""),
            "fuente":            meta.get("fuente", "CRED"),
            # Scoring
            "score":             score,
            "sim_title":         sim_tit,
            "sim_description":   sim_des,
        }

    # ========================================================================================================================== #
    # Lógica completa de query → Qdrant → ranking — datasets (sin cambios)
    def search_single_query(self, query, threshold=None, limit=None, filters=None):
        ini_query = time.time()

        try:
            tit, des, cab, con = self.semantic.query_collections(query, k=self.k, filters=filters)
        except QdrantAccessException as e:
            self.logger.exception("[SEARCH] Error querying Qdrant: %s", e)
            raise

        self.logger.debug(
            "[SEARCH] qdrant_query_duration_s=%.3f",
            time.time() - ini_query,
        )

        p_tit = {id_: pl for id_, pl in zip(tit.get("ids", []), tit.get("payloads", []))}
        p_des = {id_: pl for id_, pl in zip(des.get("ids", []), des.get("payloads", []))}
        p_cab = {id_: pl for id_, pl in zip(cab.get("ids", []), cab.get("payloads", []))}
        p_con = {id_: pl for id_, pl in zip(con.get("ids", []), con.get("payloads", []))}

        titulos = dict(zip(tit.get("ids", []), tit.get("similarities", [])))
        descripciones = dict(zip(des.get("ids", []), des.get("similarities", [])))
        cabeceras = dict(zip(cab.get("ids", []), cab.get("similarities", [])))
        contenido = dict(zip(con.get("ids", []), con.get("similarities", [])))

        ds_tit = self._dataset_uid_to_resource_id(titulos, p_tit)
        ds_des = self._dataset_uid_to_resource_id(descripciones, p_des)

        cand = {}
        if cabeceras or contenido:
            cand = self._map_dataset_uid_to_data(cabeceras, p_cab, "sim_header", "id_cab")
            cand = self._map_dataset_uid_to_data(contenido, p_con, "sim_rows", "id_con", cand=cand)
        else:
            all_ds = set(list(ds_tit.keys()) + list(ds_des.keys()))
            for ds in all_ds:
                cand[ds] = {
                    "dataset_uid": ds,
                    "id_cab": None,
                    "sim_header": 0.0,
                    "id_con": None,
                    "sim_rows": 0.0,
                    "resource_path": (p_tit.get(ds_tit.get(ds)) or p_des.get(ds_des.get(ds)) or {}).get("resource_path"),
                    "resource_fileName": (p_tit.get(ds_tit.get(ds)) or p_des.get(ds_des.get(ds)) or {}).get("resource_fileName")
                }

        hits = []
        for key, it in cand.items():
            hit = self._score_and_hit(
                key, it, ds_tit, ds_des,
                titulos, descripciones,
                p_tit, p_des, p_cab, p_con,
                threshold
            )
            if hit:
                hits.append(hit)

        if not hits:
            self.logger.debug(
                "[SIMILARITY FILTER] no_results threshold=%s",
                threshold,
            )
            return []

        hits.sort(key=lambda x: x["score"], reverse=True)

        inicio_rerank = time.time()
        if hasattr(self.semantic, "rerank_results") and getattr(self.semantic, "usar_reranker", False):
            hits = self.semantic.rerank_results(query, hits, top_n=self.rerank_top_n)
        self.logger.debug(
            "[RERANK] duration_s=%.3f",
            time.time() - inicio_rerank,
        )

        hits = self._final_relevance_cutoff(hits)
        hits = self._lexical_overlap_filter(query, hits)

        if limit:
            hits = hits[:limit]

        return hits

    # ==========================================================================================================================
    # Nuevo: lógica query → Qdrant → ranking para soluciones
    def search_single_query_soluciones(self, query, threshold=None, limit=None, filters=None):
        """
        Versión simplificada de search_single_query para soluciones:
        solo 2 colecciones (titulos + descripciones), sin cabeceras ni contenidos.
        El UID de cada solución es solucion_uid en el payload.
        """
        ini_query = time.time()

        try:
            tit, des = self.semantic.query_soluciones_collections(
                query, k=self.k_soluciones, filters=filters
            )
        except QdrantAccessException as e:
            self.logger.exception("[SEARCH SOL] Error querying Qdrant: %s", e)
            raise

        self.logger.debug(
            "[SEARCH SOL] qdrant_query_duration_s=%.3f",
            time.time() - ini_query,
        )

        # Mapear id_qdrant → (similitud, payload)
        tit_sims     = dict(zip(tit.get("ids", []), tit.get("similarities", [])))
        des_sims     = dict(zip(des.get("ids", []), des.get("similarities", [])))
        tit_payloads = dict(zip(tit.get("ids", []), tit.get("payloads", [])))
        des_payloads = dict(zip(des.get("ids", []), des.get("payloads", [])))

        # Agrupar por solucion_uid (clave de negocio estable)
        # Un mismo solucion_uid puede tener un punto en titulos y otro en descripciones
        uid_to_tit = {}  # solucion_uid → (id_qdrant, sim, payload)
        uid_to_des = {}

        for qid, sim in tit_sims.items():
            pl = tit_payloads.get(qid) or {}
            uid = pl.get("solucion_uid")
            if uid and (uid not in uid_to_tit or sim > uid_to_tit[uid][1]):
                uid_to_tit[uid] = (qid, sim, pl)

        for qid, sim in des_sims.items():
            pl = des_payloads.get(qid) or {}
            uid = pl.get("solucion_uid")
            if uid and (uid not in uid_to_des or sim > uid_to_des[uid][1]):
                uid_to_des[uid] = (qid, sim, pl)

        all_uids = set(uid_to_tit.keys()) | set(uid_to_des.keys())

        hits = []
        for uid in all_uids:
            _, sim_tit, pl_tit = uid_to_tit.get(uid, (None, 0.0, {}))
            _, sim_des, pl_des = uid_to_des.get(uid, (None, 0.0, {}))

            hit = self._score_and_hit_solucion(
                uid, sim_tit, sim_des, pl_tit, pl_des, threshold
            )
            if hit:
                hits.append(hit)

        if not hits:
            self.logger.debug("[SEARCH SOL] no_results threshold=%s", threshold)
            return []

        hits.sort(key=lambda x: x["score"], reverse=True)

        hits = self._final_relevance_cutoff_soluciones(hits)
        hits = self._lexical_overlap_filter_soluciones(query, hits)

        if limit:
            hits = hits[:limit]

        return hits

    # ========================================================================================================================== #
    # Búsqueda keyword → Salida API — datasets (sin cambios)
    def get_keyword_results(self, query, filters=None):
        self.logger.info("[KEYWORD] query=%s", query)

        try:
            reranked_hits = self.search_single_query(
                query,
                threshold=self.umbral_similitud,
                limit=self.top_n,
                filters=filters
            )

        except QdrantAccessException as e:
            self.logger.exception("[KEYWORD] Error accessing Qdrant: %s", e)

            return {
                "type": "error",
                "detail": "Error accessing the database. Please try again later.",
                "error": str(e)
            }

        for r in reranked_hits:
            r['json'] = r.get('json', '')
            r['csv'] = r.get('csv', '')

        if FLAG_ADICIONAL_GENERATIVO:
            adaptativo = self.generative.get_data_sources_response(query)
        else:
            adaptativo = RESPUESTA_ADICIONAL

        if not reranked_hits:
            if FLAG_NO_RESULTADOS_GENERATIVO:
                intro = "<p class='font-semibold'>It seems we do not have the information you are looking for in our database, but we found something that might help:</p><br>"
                intro += self.generative.get_data_sources_response(query)
            else:
                intro = RESPUESTA_NO_RESULTADOS

            self.logger.info("[KEYWORD] no_results_for_query=%s", query)

            return {
                "type": "keywords",
                "total": {"value": 0},
                "hits": [],
                "intro": intro,
                "additional": ''
            }

        return {
            "type": "keywords",
            "total": {"value": len(reranked_hits)},
            "hits": reranked_hits,
            "intro": "",
            "additional": adaptativo
        }

    # ==========================================================================================================================
    # Nuevo: búsqueda keyword para soluciones
    def get_keyword_results_soluciones(self, query, filters=None):
        self.logger.info("[KEYWORD SOL] query=%s", query)

        try:
            hits = self.search_single_query_soluciones(
                query,
                threshold=self.umbral_similitud_soluciones,
                limit=self.top_n_soluciones,
                filters=filters,
            )
        except QdrantAccessException as e:
            self.logger.exception("[KEYWORD SOL] Error accessing Qdrant: %s", e)
            return {
                "type": "error",
                "detail": "Error accessing the database. Please try again later.",
                "error": str(e),
            }

        if not hits:
            self.logger.info("[KEYWORD SOL] no_results_for_query=%s", query)
            return {
                "type": "keywords",
                "total": {"value": 0},
                "hits": [],
                "intro": RESPUESTA_NO_RESULTADOS_SOLUCIONES,
                "additional": "",
            }

        return {
            "type": "keywords",
            "total": {"value": len(hits)},
            "hits": hits,
            "intro": "",
            "additional": "",
        }

    # ========================================================================================================================== #
    # Intent search → múltiples keywords — datasets (sin cambios)
    def get_intent_results(self, queries, intent, filters):
        self.logger.info("[INTENT] intent=%s", intent)

        resultados_finales = []
        total_hits = 0
        ya_encontrados = set()
        last_query = intent

        if FLAG_ADICIONAL_GENERATIVO:
            adaptativo = getattr(queries, "extra", RESPUESTA_ADICIONAL)
        else:
            adaptativo = RESPUESTA_ADICIONAL

        self.logger.debug(
            "[INTENT] generated_queries_count=%s",
            len(getattr(queries, "keywords", []) or []),
        )
        seen_queries = set()
        for q in (queries.keywords or [])[:self.intent_max_keywords]:
            query = q.query
            query_key = (query or "").strip().lower()
            if not query_key or query_key in seen_queries:
                continue
            seen_queries.add(query_key)
            last_query = query
            self.logger.debug("[INTENT] running_subquery=%s", query)

            try:
                reranked_hits = self.search_single_query(
                    query,
                    threshold=self.umbral_similitud_generativo,
                    limit=self.top_n,
                    filters=filters
                )
            except QdrantAccessException as e:
                self.logger.exception("[INTENT] Error accessing Qdrant: %s", e)

                return {
                    "type": "error",
                    "detail": "Error accessing the database. Please try again later.",
                    "error": str(e)
                }

            reranked_hits = [r for r in reranked_hits if r["id"] not in ya_encontrados]

            if reranked_hits:
                for r in reranked_hits:
                    ya_encontrados.add(r["id"])
                q_data = q.model_dump()
                q_data["resultados"] = {"hits": reranked_hits}
                total_hits += len(reranked_hits)
                resultados_finales.append(q_data)

        self.logger.info("[INTENT] total_hits=%s", total_hits)

        if total_hits == 0:
            if FLAG_NO_RESULTADOS_GENERATIVO:
                intro = "<p class='font-semibold'>It seems we do not have the information you are looking for in our database, but we found something that might help:</p><br>"
                intro += self.generative.get_data_sources_response(last_query)
            else:
                intro = RESPUESTA_NO_RESULTADOS

            return {
                "type": "intent",
                "total": 0,
                "hits": 0,
                "intro": intro,
                "additional": ""
            }

        return {
            "type": "intent",
            "total": total_hits,
            "hits": resultados_finales,
            "intro": queries.intro,
            "additional": adaptativo
        }

    # ==========================================================================================================================
    # Nuevo: intent search para soluciones
    def get_intent_results_soluciones(self, queries, intent, filters):
        self.logger.info("[INTENT SOL] intent=%s", intent)

        resultados_finales = []
        total_hits = 0
        ya_encontrados = set()

        seen_queries = set()
        for q in (queries.keywords or [])[:self.intent_max_keywords]:
            query = q.query
            query_key = (query or "").strip().lower()
            if not query_key or query_key in seen_queries:
                continue
            seen_queries.add(query_key)
            self.logger.debug("[INTENT SOL] running_subquery=%s", query)

            try:
                hits = self.search_single_query_soluciones(
                    query,
                    threshold=self.umbral_similitud_generativo_soluciones,
                    limit=self.top_n_soluciones,
                    filters=filters,
                )
            except QdrantAccessException as e:
                self.logger.exception("[INTENT SOL] Error accessing Qdrant: %s", e)
                return {
                    "type": "error",
                    "detail": "Error accessing the database. Please try again later.",
                    "error": str(e),
                }

            hits = [r for r in hits if r["id"] not in ya_encontrados]

            if hits:
                for r in hits:
                    ya_encontrados.add(r["id"])
                q_data = q.model_dump()
                q_data["resultados"] = {"hits": hits}
                total_hits += len(hits)
                resultados_finales.append(q_data)

        self.logger.info("[INTENT SOL] total_hits=%s", total_hits)

        if total_hits == 0:
            return {
                "type": "intent",
                "total": 0,
                "hits": [],
                "intro": RESPUESTA_NO_RESULTADOS_SOLUCIONES,
                "additional": "",
            }

        return {
            "type": "intent",
            "total": total_hits,
            "hits": resultados_finales,
            "intro": queries.intro,
            "additional": "",
        }