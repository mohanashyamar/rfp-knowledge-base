"""Regression: Chroma may return embeddings as numpy arrays (not falsy-safe with `or []`)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from core.vectorstore import VectorStoreManager


class VectorstoreDimensionValidationTestCase(unittest.TestCase):
    def test_validate_accepts_numpy_embedding_probe(self) -> None:
        mgr = VectorStoreManager()
        mgr._collection = MagicMock()
        mgr._collection.count.return_value = 1
        mgr._collection.get.return_value = {
            "embeddings": np.array([np.zeros(768, dtype=np.float32)]),
        }
        mgr._embed_fn_query = MagicMock()
        mgr._embed_fn_query.get_embedding_dimension.return_value = 768
        self.assertTrue(mgr._validate_collection_dimensions("models/bge-base-en-v1.5"))

    def test_validate_rejects_dimension_mismatch(self) -> None:
        mgr = VectorStoreManager()
        mgr._collection = MagicMock()
        mgr._collection.count.return_value = 1
        mgr._collection.get.return_value = {
            "embeddings": np.array([np.zeros(384, dtype=np.float32)]),
        }
        mgr._embed_fn_query = MagicMock()
        mgr._embed_fn_query.get_embedding_dimension.return_value = 768
        with patch("core.vectorstore.config") as mock_config:
            mock_config.active_collection_name.return_value = "rfp_knowledge"
            self.assertFalse(mgr._validate_collection_dimensions("models/bge-small-en-v1.5"))


if __name__ == "__main__":
    unittest.main()
