"""Regression: Chroma may return embeddings as numpy arrays (not falsy-safe with `or []`)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from core.vectorstore_chroma import validate_collection_dimensions


class VectorstoreDimensionValidationTestCase(unittest.TestCase):
    def test_validate_accepts_numpy_embedding_probe(self) -> None:
        collection = MagicMock()
        collection.count.return_value = 1
        collection.get.return_value = {
            "embeddings": np.array([np.zeros(768, dtype=np.float32)]),
        }
        embed_fn_query = MagicMock()
        embed_fn_query.get_embedding_dimension.return_value = 768
        ok, message = validate_collection_dimensions(
            collection, embed_fn_query, "models/bge-base-en-v1.5",
        )
        self.assertTrue(ok)
        self.assertEqual(message, "")

    def test_validate_rejects_dimension_mismatch(self) -> None:
        collection = MagicMock()
        collection.count.return_value = 1
        collection.get.return_value = {
            "embeddings": np.array([np.zeros(384, dtype=np.float32)]),
        }
        embed_fn_query = MagicMock()
        embed_fn_query.get_embedding_dimension.return_value = 768
        with patch("core.vectorstore_chroma.config") as mock_config:
            mock_config.active_collection_name.return_value = "rfp_knowledge"
            ok, message = validate_collection_dimensions(
                collection, embed_fn_query, "models/bge-small-en-v1.5",
            )
        self.assertFalse(ok)
        self.assertIn("dimension mismatch", message.lower())


if __name__ == "__main__":
    unittest.main()
