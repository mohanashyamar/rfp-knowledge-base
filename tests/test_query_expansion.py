import os
import unittest
from pathlib import Path
from unittest.mock import patch

from core import config
from core.query_expansion import expand_query


class QueryExpansionTestCase(unittest.TestCase):
    def test_short_cert_query_adds_synonym_variants(self) -> None:
        result = expand_query("security and compliance certifications")
        self.assertGreater(len(result.search_variants), 1)
        joined = " ".join(result.search_variants).lower()
        self.assertIn("security", joined)
        self.assertTrue(
            "iso" in joined or "soc" in joined or "compliance" in joined,
        )
        self.assertEqual(result.rerank_query, result.original)

    def test_long_query_variants_shorter_than_input(self) -> None:
        long_query = (
            "Please describe in detail how your organization manages security requirements "
            "for remote workers including VPN access controls audit logging penetration testing "
            "and compliance with industry standards for offshore delivery teams."
        )
        result = expand_query(long_query)
        self.assertGreater(len(result.search_variants), 1)
        shorter = [v for v in result.search_variants if len(v) < len(long_query)]
        self.assertGreaterEqual(len(shorter), 1)
        self.assertLess(len(result.rerank_query), len(long_query))

    def test_dedupe_preserves_order(self) -> None:
        result = expand_query("security security compliance")
        seen: set[str] = set()
        for variant in result.search_variants:
            key = variant.casefold()
            self.assertNotIn(key, seen)
            seen.add(key)

    def test_active_vector_db_path_local_vs_cloud(self) -> None:
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", False):
            self.assertEqual(config.active_vector_db_path(), config.VECTOR_DB_PATH)
            self.assertEqual(config.active_collection_name(), config.COLLECTION_NAME)
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", True):
            self.assertEqual(config.active_vector_db_path(), config.CLOUD_VECTOR_DB_PATH)
            self.assertEqual(config.active_collection_name(), config.CLOUD_COLLECTION_NAME)

    def test_query_expansion_module_has_no_cloud_imports(self) -> None:
        path = Path(__file__).parent.parent / "core" / "query_expansion.py"
        source = path.read_text(encoding="utf-8")
        self.assertNotIn("httpx", source)
        self.assertNotIn("core.llm", source)
        self.assertNotIn("embeddings.gemini", source)
        self.assertNotIn("rerankers", source)


class MakeQueryVariantsTestCase(unittest.TestCase):
    def test_smart_mode_returns_multiple_variants(self) -> None:
        from core.vectorstore import make_query_variants

        variants = make_query_variants(
            "security and compliance certifications",
            mode="smart",
        )
        self.assertGreater(len(variants), 1)


if __name__ == "__main__":
    unittest.main()
