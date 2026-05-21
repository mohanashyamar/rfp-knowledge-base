import os
import unittest
from unittest.mock import MagicMock, patch

from core.inference import hf_offline


class HfOfflineTestCase(unittest.TestCase):
    _HF_ENV_KEYS = ("HF_OFFLINE", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")

    def _reset_hf_offline_state(self) -> None:
        hf_offline._CONFIGURED = False
        for key in self._HF_ENV_KEYS:
            os.environ.pop(key, None)

    def setUp(self) -> None:
        self._reset_hf_offline_state()

    def tearDown(self) -> None:
        self._reset_hf_offline_state()

    def test_configure_hf_offline_sets_env_when_enabled(self) -> None:
        with patch.object(hf_offline, "is_hf_offline", return_value=True):
            hf_offline.configure_hf_offline()
        self.assertEqual(os.environ.get("HF_HUB_OFFLINE"), "1")
        self.assertEqual(os.environ.get("TRANSFORMERS_OFFLINE"), "1")

    def test_configure_hf_offline_noop_when_disabled(self) -> None:
        with patch.object(hf_offline, "is_hf_offline", return_value=False):
            hf_offline.configure_hf_offline()
        self.assertNotIn("HF_HUB_OFFLINE", os.environ)
        self.assertNotIn("TRANSFORMERS_OFFLINE", os.environ)

    def test_hf_model_kwargs_when_offline(self) -> None:
        with patch.object(hf_offline, "is_hf_offline", return_value=True):
            self.assertEqual(hf_offline.hf_model_kwargs(), {"local_files_only": True})

    def test_hf_model_kwargs_when_online(self) -> None:
        with patch.object(hf_offline, "is_hf_offline", return_value=False):
            self.assertEqual(hf_offline.hf_model_kwargs(), {})

    def test_vectorstore_passes_local_files_only_when_offline(self) -> None:
        with patch.object(hf_offline, "is_hf_offline", return_value=True), patch.object(
            hf_offline, "hf_model_kwargs", return_value={"local_files_only": True}
        ), patch("sentence_transformers.SentenceTransformer") as mock_st:
            mock_st.return_value = MagicMock()
            from core.vectorstore import Qwen3EmbeddingFunction
            Qwen3EmbeddingFunction("BAAI/bge-small-en-v1.5", is_query=False)
        mock_st.assert_called_once()
        self.assertTrue(mock_st.call_args.kwargs.get("local_files_only"))


if __name__ == "__main__":
    unittest.main()
