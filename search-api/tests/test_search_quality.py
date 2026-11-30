"""Tests de calidad de búsqueda que no necesitan Qdrant ni cargar el modelo.

Ejecutar desde search-api/:
    PYTHONPATH=src python -m unittest discover -s tests -v
"""
import unittest
from unittest import mock

import search.semantic as semantic_mod
from search.search import SearchEngine
from search.semantic import SemanticEngine


def make_search_engine():
    """SearchEngine sin ejecutar __init__ (evita cargar clasificador y modelos)."""
    eng = SearchEngine.__new__(SearchEngine)
    eng.min_query_token_length = 3
    eng.min_query_tokens_for_overlap = 2
    eng.min_query_term_overlap = 1
    eng.stopwords = {"los", "las", "del", "que", "para", "con", "por", "datos", "dataset"}
    eng.logger = mock.Mock()
    return eng


class ExtractTokensTest(unittest.TestCase):
    def test_accented_words_are_kept_whole(self):
        eng = make_search_engine()
        self.assertEqual(eng._extract_tokens("cáncer de mama"), {"cancer", "mama"})
        self.assertEqual(eng._extract_tokens("Población por municipio"), {"poblacion", "municipio"})

    def test_accents_match_unaccented_text(self):
        eng = make_search_engine()
        hits = [{"title": "Netherlands Cancer Registry", "description": "breast cancer cases"}]
        self.assertEqual(eng._lexical_overlap_filter("cáncer de mama", hits), hits)

    def test_enye_is_normalized(self):
        eng = make_search_engine()
        self.assertEqual(eng._extract_tokens("España año"), {"espana", "ano"})


class HybridLexicalFilterTest(unittest.TestCase):
    """Opción c: sin solapamiento léxico solo se descarta si además la puntuación
    semántica queda lejos de la del mejor resultado."""

    def make_hits(self):
        return [
            {"title": "precios de mercado del aceite de oliva", "score": 0.479},
            {"title": "olivar por municipios", "score": 0.465},
            {"title": "food production - cerdanya", "score": 0.429},
            {"title": "evolución conafe", "score": 0.426},
        ]

    def test_cross_lingual_hits_near_top_are_kept(self):
        eng = make_search_engine()
        eng.lexical_bypass_score_ratio = 0.95
        kept = [h["title"] for h in eng._lexical_overlap_filter("olive oil production", self.make_hits())]
        self.assertEqual(kept, [
            "precios de mercado del aceite de oliva",
            "olivar por municipios",
            "food production - cerdanya",
        ])

    def test_ratio_zero_restores_pure_lexical_filter(self):
        eng = make_search_engine()
        eng.lexical_bypass_score_ratio = 0.0
        kept = [h["title"] for h in eng._lexical_overlap_filter("olive oil production", self.make_hits())]
        self.assertEqual(kept, ["food production - cerdanya"])


class QueryPromptTest(unittest.TestCase):
    def make_semantic_engine(self):
        sem = SemanticEngine.__new__(SemanticEngine)
        sem.model = mock.Mock()
        sem.model.encode.return_value = [0.0]
        return sem

    def test_query_uses_model_instruction_prompt(self):
        sem = self.make_semantic_engine()
        with mock.patch.object(semantic_mod, "USAR_PROMPT_EMBEDDING", True), \
             mock.patch.object(semantic_mod, "USE_E5_PROMPT", False):
            sem.embed("paro registrado")
        sent = sem.model.encode.call_args[0][0]
        self.assertEqual(
            sent,
            "Instruct: Given a web search query, retrieve relevant passages that answer the query\n"
            "Query: paro registrado",
        )

    def test_prompt_enabled_by_default(self):
        import search.config as config
        with mock.patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("USAR_PROMPT_EMBEDDING", None)
            self.assertTrue(config.getenv_bool("USAR_PROMPT_EMBEDDING", default=config.USAR_PROMPT_EMBEDDING_DEFAULT))


if __name__ == "__main__":
    unittest.main()
