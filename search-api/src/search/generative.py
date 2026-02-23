import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import Optional


class ResponseSuggestion(BaseModel):
    title: str
    description: str
    query: str


class KeywordsSuggestion(BaseModel):
    intro: str
    keywords: list[ResponseSuggestion]


class AnalysisSuggestion(BaseModel):
    titulo: str
    desc: str


class ResourceAnalyses(BaseModel):
    analyses: list[AnalysisSuggestion]


class AssistantRefinement(BaseModel):
    assistant_message: str
    set_goal: Optional[str] = None
    add_focus_terms: list[str] = Field(default_factory=list)
    add_exclude_terms: list[str] = Field(default_factory=list)
    clear_focus_terms: bool = False
    clear_exclude_terms: bool = False
    set_sort: Optional[str] = None  # relevance | modified_desc | modified_asc
    set_source: Optional[str] = None  # one of available sources, or "all"
    add_formats: list[str] = Field(default_factory=list)
    clear_formats: bool = False
    reset_all: bool = False


class GenerativeEngine:
    MAX_RESOURCES_FOR_ANALYSIS = 5

    def __init__(
        self,
        model_name,
        logger,
        fallback_model_name=None,
        reasoning_effort="low",
        timeout_seconds=8.0,
        cache_ttl_seconds=300,
    ):
        self.api_key = os.getenv("OPENAI_API_KEY", "")
        self.model_name = model_name
        self.fallback_model_name = fallback_model_name or model_name
        self.reasoning_effort = reasoning_effort
        self.timeout_seconds = timeout_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
        self.logger = logger
        self.llm = OpenAI()
        self._reasoning_enabled = True
        self._cache = {}
        self._cache_lock = threading.Lock()
        self.logger.info("Created Generative Engine")

    def _cache_get(self, key):
        with self._cache_lock:
            item = self._cache.get(key)
            if not item:
                return None
            expires_at, value = item
            if expires_at <= time.time():
                self._cache.pop(key, None)
                return None
            return value

    def _cache_set(self, key, value):
        with self._cache_lock:
            self._cache[key] = (time.time() + self.cache_ttl_seconds, value)

    def _responses_parse(self, *, instructions, text_format, input_text, effort=None):
        effort_value = effort or self.reasoning_effort

        def _is_reasoning_effort_unsupported(exc):
            msg = str(exc)
            return "reasoning.effort" in msg and "unsupported" in msg.lower()

        def _parse(model, use_reasoning):
            kwargs = {
                "model": model,
                "instructions": instructions,
                "text_format": text_format,
                "input": input_text,
            }
            if use_reasoning:
                kwargs["reasoning"] = {"effort": effort_value}
            return self.llm.with_options(timeout=self.timeout_seconds).responses.parse(**kwargs)

        try:
            return _parse(self.model_name, self._reasoning_enabled)
        except Exception as e:
            if _is_reasoning_effort_unsupported(e):
                self._reasoning_enabled = False
                self.logger.error("[Generative] reasoning.effort is not supported; disabling reasoning for subsequent requests")
                return _parse(self.model_name, False)
            if self.fallback_model_name == self.model_name:
                raise
            self.logger.exception(f"[Generative fallback] Primary model failed: {e}")
            try:
                return _parse(self.fallback_model_name, self._reasoning_enabled)
            except Exception as fb_exc:
                if _is_reasoning_effort_unsupported(fb_exc):
                    self._reasoning_enabled = False
                    self.logger.error("[Generative fallback] reasoning.effort is not supported; disabling reasoning for subsequent requests")
                    return _parse(self.fallback_model_name, False)
                raise

    def _responses_create(self, *, instructions, input_text, effort="low"):
        def _is_reasoning_effort_unsupported(exc):
            msg = str(exc)
            return "reasoning.effort" in msg and "unsupported" in msg.lower()

        def _create(model, use_reasoning):
            kwargs = {
                "model": model,
                "instructions": instructions,
                "input": input_text,
            }
            if use_reasoning:
                kwargs["reasoning"] = {"effort": effort}
            return self.llm.with_options(timeout=self.timeout_seconds).responses.create(**kwargs)

        try:
            return _create(self.model_name, self._reasoning_enabled)
        except Exception as e:
            if _is_reasoning_effort_unsupported(e):
                self._reasoning_enabled = False
                self.logger.error("[Generative] reasoning.effort is not supported; disabling reasoning for subsequent requests")
                return _create(self.model_name, False)
            if self.fallback_model_name == self.model_name:
                raise
            self.logger.exception(f"[Generative fallback] Primary model failed: {e}")
            try:
                return _create(self.fallback_model_name, self._reasoning_enabled)
            except Exception as fb_exc:
                if _is_reasoning_effort_unsupported(fb_exc):
                    self._reasoning_enabled = False
                    self.logger.error("[Generative fallback] reasoning.effort is not supported; disabling reasoning for subsequent requests")
                    return _create(self.fallback_model_name, False)
                raise

    # ------------------------------------------------------------------
    # Dada una intención, extrae keywords mediante un LLM
    def get_keywords(self, intent):
        cache_key = ("keywords", (intent or "").strip().lower())
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            intent_template = """
            Act as a data analytics expert.
            Provide up to 30 diverse queries you would use in a data repository to solve the task.
            Each query must have between 1 and 5 words and be unique.

            For each query provide:
            - A description (10 to 30 words).
            - A title (3 to 5 words).

            Generate an introduction (max 60 words) explaining why they are useful.
            Do not use bullet lists.

            Be realistic: queries should target data that is commonly available as open data.
            """

            response = self._responses_parse(
                instructions=intent_template,
                text_format=KeywordsSuggestion,
                input_text=intent,
            )
            parsed = response.output_parsed
            self._cache_set(cache_key, parsed)
            return parsed
        except Exception as e:
            self.logger.exception(f"[get_keywords] Error: {e}")
            return KeywordsSuggestion(intro="", keywords=[])

    def _get_resource_analysis(self, title, description, resource_name, header_line, sample_str):
        prompt = f"""
        Act as an expert data analyst.
        Based on dataset "{title}" ({description}), suggest 4 specific analyses for file "{resource_name}".

        File structure:
        - Header: {header_line}
        - Data sample:
        {sample_str}
        """
        response = self._responses_parse(
            instructions=prompt,
            text_format=ResourceAnalyses,
            input_text="",
            effort="low",
        )
        return response.output_parsed

    # ------------------------------------------------------------------
    # Dado un dataset, genera sugerencias de análisis
    def get_suggestions(self, dataset_uid, db):
        try:
            meta = db.get_item(dataset_uid)
            if not meta or not meta.get("hits"):
                return {"response": "Not found"}

            meta_src = meta["hits"][0]["_source"]
            title = meta_src.get("title", "")
            description = meta_src.get("description", "")

            recursos = db.get_all_resources_by_dataset_uid("contenidos", dataset_uid)
            cabeceras = db.get_all_resources_by_dataset_uid("cabeceras", dataset_uid)

            # Optimized header mapping
            headers_map = {
                (cab.get("resource_fileName") or cab.get("resource_path")): cab.get("text", "").split("\n")[0]
                for cab in cabeceras if cab.get("text")
            }

            if not recursos:
                return {"response": "No CSV resources associated with this dataset"}

            resources_to_process = []
            for recurso in recursos:
                resource_name = recurso.get("resource_fileName") or recurso.get("resource_name")
                csv_text = recurso.get("text", "")
                if not resource_name or not csv_text:
                    continue

                header_line = headers_map.get(resource_name, "")
                sample_str = "\n".join(csv_text.splitlines()[:10])
                resources_to_process.append((resource_name, header_line, sample_str))

            resources_to_process = resources_to_process[: self.MAX_RESOURCES_FOR_ANALYSIS]
            analyses = []

            with ThreadPoolExecutor(max_workers=min(4, len(resources_to_process) or 1)) as executor:
                futures = {
                    executor.submit(
                        self._get_resource_analysis,
                        title,
                        description,
                        resource_name,
                        header_line,
                        sample_str,
                    ): resource_name
                    for resource_name, header_line, sample_str in resources_to_process
                }

                for future in as_completed(futures):
                    resource_name = futures[future]
                    try:
                        parsed = future.result()
                        analyses.append(
                            {
                                "resource_name": resource_name,
                                "analysis": [item.model_dump() for item in parsed.analyses],
                            }
                        )
                    except Exception as e:
                        self.logger.exception(f"[get_suggestions] Error for resource {resource_name}: {e}")

            return {
                "dataset_uid": dataset_uid,
                "title": title,
                "description": description,
                "analyses": analyses,
            }

        except Exception as e:
            self.logger.exception(f"[full_dataset_analysis] Error: {e}")
            return {"response": "Error generating analysis"}

    # ------------------------------------------------------------------
    # Generación de fuentes de datos externas
    def get_data_sources_response(self, query):
        cache_key = ("data_sources", (query or "").strip().lower())
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        prompt_instructions = """
        Recommend open portals, APIs, or sources where datasets can be found
        for the given query.
        Focus on Spain unless another territory is specified.

        For each source, provide a valid clickable link (HTML).
        """
        response = self._responses_create(
            instructions=prompt_instructions,
            input_text=query,
            effort="low",
        )
        output = response.output_text.strip()
        self._cache_set(cache_key, output)
        return output

    # ------------------------------------------------------------------
    # Genera un título representativo para un grupo de datasets
    def generate_group_title(self, titles):
        prompt_template = """
        Given the following list of dataset titles, generate a short
        representative title that summarizes their common topic. The title must
        be 3 to 5 words and as descriptive as possible.
        Titles:
        """
        try:
            joined_titles = "\n".join(f"- {t}" for t in titles)

            response = self._responses_create(
                instructions=prompt_template + joined_titles,
                input_text="",
                effort="low",
            )
            return response.output_text.strip()
        except Exception as e:
            self.logger.exception(f"[LLM TITLE] Error generating representative title: {e}")
            return titles[0] if titles else "Untitled group"

    # ------------------------------------------------------------------
    # Refina la estrategia del asistente en base a una instrucción
    def refine_assistant_strategy(self, instruction, state, available_sources, available_formats):
        try:
            prompt = f"""
            You are an open dataset search assistant.
            Convert the user instruction into structured refinement actions.

            Rules:
            - Answer briefly and in English.
            - Use only available sources and formats when provided.
            - If the user asks to reset/start over, set reset_all=true.
            - Use set_goal for a new goal; add_focus_terms to narrow down.
            - Use add_exclude_terms for exclusions.
            - set_sort can only be: relevance, modified_desc, modified_asc.
            - set_source must be "all" or one available source.
            - add_formats can only include available formats.
            - If instruction is ambiguous, apply minimal changes and explain it in assistant_message.
            - assistant_message must be user-facing and non-technical.

            Current assistant state:
            {state}

            Available sources:
            {available_sources}

            Available formats:
            {available_formats}
            """

            parsed = self._responses_parse(
                instructions=prompt,
                text_format=AssistantRefinement,
                input_text=instruction,
                effort="low",
            ).output_parsed

            allowed_sorts = {"relevance", "modified_desc", "modified_asc"}
            if parsed.set_sort and parsed.set_sort not in allowed_sorts:
                parsed.set_sort = None

            source_lookup = {str(s).lower(): s for s in (available_sources or [])}
            if parsed.set_source:
                source_key = str(parsed.set_source).lower()
                if source_key == "all":
                    parsed.set_source = "all"
                else:
                    parsed.set_source = source_lookup.get(source_key)

            format_lookup = {str(f).lower(): f for f in (available_formats or [])}
            parsed.add_formats = [
                format_lookup[str(fmt).lower()]
                for fmt in (parsed.add_formats or [])
                if str(fmt).lower() in format_lookup
            ]
            if not (parsed.assistant_message or "").strip():
                parsed.assistant_message = "I adjusted the search based on your instruction."

            return parsed
        except Exception as e:
            self.logger.exception(f"[assistant_refine] Error: {e}")
            fallback_term = (instruction or "").strip()
            return AssistantRefinement(
                assistant_message="I could not fully interpret all details, but I applied your instruction as a focus term.",
                add_focus_terms=[fallback_term] if fallback_term else [],
            )
