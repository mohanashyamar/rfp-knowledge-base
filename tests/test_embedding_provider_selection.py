import unittest
from unittest.mock import patch

from core import vectorstore


class EmbeddingProviderSelectionTestCase(unittest.TestCase):
    def test_get_selected_embedding_model_uses_gemini_when_provider_is_gemini(self) -> None:
        with patch.object(vectorstore.config, "CLOUD_INFERENCE_ENABLED", True), patch.object(vectorstore.config, "TIR_ENABLED", False), patch.object(vectorstore.config, "TIR_EMBED_URL", ""), patch.object(vectorstore.config, "TIR_API_KEY", ""), patch.object(vectorstore.config, "EMBEDDING_PROVIDER", "gemini"), patch.object(vectorstore.config, "GEMINI_EMBEDDING_MODEL", "text-embedding-004"), patch.object(vectorstore.config, "EMBEDDING_MODEL", "Qwen/Qwen3-Embedding-0.6B"):
            self.assertEqual(vectorstore._get_selected_embedding_provider(), "gemini")
            self.assertEqual(vectorstore._get_selected_embedding_model(), "text-embedding-004")

    def test_get_selected_embedding_provider_prefers_tir_when_configured(self) -> None:
        with patch.object(vectorstore.config, "CLOUD_INFERENCE_ENABLED", True), patch.object(vectorstore.config, "TIR_ENABLED", True), patch.object(vectorstore.config, "TIR_EMBED_URL", "https://example.com/v1"), patch.object(vectorstore.config, "TIR_API_KEY", "token"), patch.object(vectorstore.config, "EMBEDDING_PROVIDER", "gemini"):
            self.assertEqual(vectorstore._get_selected_embedding_provider(), "tir")


if __name__ == "__main__":
    unittest.main()
