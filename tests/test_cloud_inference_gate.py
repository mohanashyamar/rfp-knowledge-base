import unittest
from unittest.mock import patch

from core import config, vectorstore, reranker
from core.inference.cloud_gate import (
    InferenceStackError,
    assert_llm_provider_allowed,
    normalize_cloud_only_env,
    normalize_local_only_env,
    validate_config_stack,
    is_cloud_inference_enabled,
)


class CloudInferenceGateTestCase(unittest.TestCase):
    def test_is_cloud_inference_disabled_by_default(self) -> None:
        with patch.object(vectorstore.config, "CLOUD_INFERENCE_ENABLED", False):
            self.assertFalse(is_cloud_inference_enabled())

    def test_embedding_provider_local_when_cloud_off_and_tir_set(self) -> None:
        with patch.object(vectorstore.config, "CLOUD_INFERENCE_ENABLED", False), patch.object(
            vectorstore.config, "TIR_ENABLED", True,
        ), patch.object(vectorstore.config, "TIR_EMBED_URL", "https://example.com/v1"), patch.object(
            vectorstore.config, "TIR_API_KEY", "token",
        ), patch.object(vectorstore.config, "EMBEDDING_PROVIDER", "gemini"):
            self.assertEqual(vectorstore._get_selected_embedding_provider(), "local")

    def test_embedding_provider_tir_when_cloud_on(self) -> None:
        with patch.object(vectorstore.config, "CLOUD_INFERENCE_ENABLED", True), patch.object(
            vectorstore.config, "TIR_ENABLED", True,
        ), patch.object(vectorstore.config, "TIR_EMBED_URL", "https://example.com/v1"), patch.object(
            vectorstore.config, "TIR_API_KEY", "token",
        ):
            self.assertEqual(vectorstore._get_selected_embedding_provider(), "tir")

    def test_normalize_local_only_env_clears_cloud_keys_when_disabling(self) -> None:
        updates = normalize_local_only_env({
            "CLOUD_INFERENCE_ENABLED": "false",
            "TIR_ENABLED": "true",
            "EMBEDDING_PROVIDER": "gemini",
            "RERANK_PROVIDER": "jina",
            "LLM_PROVIDER": "openai",
            "LLM_API_KEY": "sk-test",
            "LLM_MODEL": "gpt-4o",
        })
        self.assertEqual(updates["TIR_ENABLED"], "false")
        self.assertEqual(updates["EMBEDDING_PROVIDER"], "local")
        self.assertEqual(updates["RERANK_PROVIDER"], "local")
        self.assertEqual(updates["LLM_PROVIDER"], "")
        self.assertEqual(updates["LLM_API_KEY"], "")
        self.assertEqual(updates["LLM_MODEL"], "")

    def test_normalize_cloud_only_env_clears_ollama_when_enabling(self) -> None:
        updates = normalize_cloud_only_env({
            "CLOUD_INFERENCE_ENABLED": "true",
            "LLM_PROVIDER": "ollama",
            "LLM_MODEL": "llama3.2",
        })
        self.assertEqual(updates["LLM_PROVIDER"], "")
        self.assertEqual(updates["LLM_MODEL"], "")

    def test_normalize_skips_partial_save_without_cloud_key(self) -> None:
        updates = normalize_local_only_env({"QUERY_VARIANT_MODE": "full"})
        self.assertEqual(updates, {"QUERY_VARIANT_MODE": "full"})

    def test_rerank_uses_local_when_cloud_off(self) -> None:
        class DummyResult:
            def __init__(self, doc: str) -> None:
                self.document = doc
                self.rerank_score = 0.0

        results = [DummyResult("a"), DummyResult("b")]
        with patch.object(reranker.config, "CLOUD_INFERENCE_ENABLED", False), patch.object(
            reranker.config, "RERANK_PROVIDER", "gemini",
        ), patch.object(reranker, "_effective_local_rerank", return_value=results) as mock_local:
            reranker.rerank("query", results, top_n=2)
            mock_local.assert_called_once()

    def test_rerank_raises_when_cloud_on_without_provider(self) -> None:
        class DummyResult:
            def __init__(self, doc: str) -> None:
                self.document = doc
                self.rerank_score = 0.0

        results = [DummyResult("a")]
        with patch.object(reranker.config, "CLOUD_INFERENCE_ENABLED", True), patch.object(
            reranker.config, "RERANK_PROVIDER", "local",
        ), patch.object(reranker.config, "TIR_ENABLED", False):
            with self.assertRaises(RuntimeError):
                reranker.rerank("query", results, top_n=1)

    def test_assert_llm_rejects_cloud_provider_in_local_mode(self) -> None:
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", False):
            with self.assertRaises(InferenceStackError):
                assert_llm_provider_allowed("openai")

    def test_assert_llm_rejects_ollama_in_cloud_mode(self) -> None:
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", True):
            with self.assertRaises(InferenceStackError):
                assert_llm_provider_allowed("ollama")

    def test_assert_llm_allows_empty_provider(self) -> None:
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", False):
            assert_llm_provider_allowed("")
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", True):
            assert_llm_provider_allowed("")

    def test_validate_config_rejects_local_rerank_in_cloud_mode(self) -> None:
        with self.assertRaises(InferenceStackError):
            validate_config_stack({
                "CLOUD_INFERENCE_ENABLED": "true",
                "EMBEDDING_PROVIDER": "gemini",
                "GEMINI_API_KEY": "key",
                "RERANK_PROVIDER": "local",
                "TIR_ENABLED": "false",
            })

    def test_validate_config_rejects_tir_when_local_mode(self) -> None:
        with self.assertRaises(InferenceStackError):
            validate_config_stack({
                "CLOUD_INFERENCE_ENABLED": "false",
                "TIR_ENABLED": "true",
                "EMBEDDING_PROVIDER": "local",
                "RERANK_PROVIDER": "local",
            })

    def test_validate_config_rejects_ollama_llm_when_merged_cloud_on(self) -> None:
        with patch.object(config, "CLOUD_INFERENCE_ENABLED", False):
            with self.assertRaises(InferenceStackError):
                validate_config_stack({
                    "CLOUD_INFERENCE_ENABLED": "true",
                    "EMBEDDING_PROVIDER": "gemini",
                    "GEMINI_API_KEY": "key",
                    "RERANK_PROVIDER": "jina",
                    "JINA_API_KEY": "key",
                    "LLM_PROVIDER": "ollama",
                })

    def test_gemini_rerank_raises_without_api_key(self) -> None:
        from core.rerankers import gemini as gemini_reranker

        class DummyResult:
            def __init__(self, doc: str) -> None:
                self.document = doc
                self.rerank_score = 0.0

        results = [DummyResult("a")]
        with patch.object(gemini_reranker.config, "GEMINI_API_KEY", ""):
            with self.assertRaises(InferenceStackError):
                gemini_reranker.gemini_rerank("q", results, top_n=1, instruction="")


if __name__ == "__main__":
    unittest.main()
