import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api.routes import config as config_route


class DummyBody:
    def __init__(self, updates: dict[str, str]) -> None:
        self.updates = updates


class ConfigUpdateContractTestCase(unittest.TestCase):
    def test_update_config_marks_restart_required_when_cold_value_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            env_path = Path(temporary_dir) / ".env"
            env_path.write_text(
                "CLOUD_INFERENCE_ENABLED=true\n"
                "EMBEDDING_PROVIDER=local\n"
                "RERANK_PROVIDER=gemini\n"
                "GEMINI_API_KEY=test-key\n",
                encoding="utf-8",
            )
            with patch.object(config_route, "_ENV_PATH", env_path), patch.object(
                config_route, "_reload_config_only", return_value=None
            ):
                result = config_route.update_config(DummyBody({"EMBEDDING_PROVIDER": "gemini"}))
            self.assertEqual(result["status"], "saved")
            self.assertTrue(result["restart_required"])
            self.assertIn("EMBEDDING_PROVIDER", result["restart_required_keys"])
            self.assertFalse(result["applied_live"])

    def test_update_config_no_restart_when_cold_key_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            env_path = Path(temporary_dir) / ".env"
            env_path.write_text(
                "EMBEDDING_PROVIDER=local\n"
                "EMBEDDING_MODEL=BAAI/bge-small-en-v1.5\n"
                "RETRIEVAL_CONFIDENCE_THRESHOLD=0.55\n",
                encoding="utf-8",
            )
            with patch.object(config_route, "_ENV_PATH", env_path), patch.object(
                config_route, "_reload_config_only", return_value=None
            ) as mocked_reload:
                result = config_route.update_config(
                    DummyBody(
                        {
                            "EMBEDDING_PROVIDER": "local",
                            "EMBEDDING_MODEL": "BAAI/bge-small-en-v1.5",
                            "RETRIEVAL_CONFIDENCE_THRESHOLD": "0.65",
                        }
                    )
                )
            self.assertFalse(result["restart_required"])
            self.assertEqual(result["restart_required_keys"], [])
            self.assertTrue(result["applied_live"])
            self.assertIn("RETRIEVAL_CONFIDENCE_THRESHOLD", result["changed_keys"])
            self.assertTrue(mocked_reload.called)

    def test_update_config_applies_live_for_safe_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            env_path = Path(temporary_dir) / ".env"
            env_path.write_text("QUERY_VARIANT_MODE=minimal\n", encoding="utf-8")
            with patch.object(config_route, "_ENV_PATH", env_path), patch.object(
                config_route, "_reload_config_only", return_value=None
            ) as mocked_reload:
                result = config_route.update_config(DummyBody({"QUERY_VARIANT_MODE": "full"}))
            self.assertEqual(result["status"], "saved")
            self.assertFalse(result["restart_required"])
            self.assertTrue(result["applied_live"])
            self.assertTrue(mocked_reload.called)
            self.assertIn("QUERY_VARIANT_MODE", result["applied_live_keys"])

    def test_update_config_flags_reingest_for_chunk_keys(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            env_path = Path(temporary_dir) / ".env"
            env_path.write_text("INGEST_CHUNK_SIZE_TOKENS=512\n", encoding="utf-8")
            with patch.object(config_route, "_ENV_PATH", env_path), patch.object(
                config_route, "_reload_config_only", return_value=None
            ):
                result = config_route.update_config(DummyBody({"INGEST_CHUNK_SIZE_TOKENS": "256"}))
            self.assertTrue(result["reingest_recommended"])
            self.assertIn("INGEST_CHUNK_SIZE_TOKENS", result["reingest_recommended_keys"])
            self.assertFalse(result["restart_required"])

    def test_update_config_skips_write_when_values_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            env_path = Path(temporary_dir) / ".env"
            env_path.write_text("QUERY_VARIANT_MODE=minimal\n", encoding="utf-8")
            with patch.object(config_route, "_ENV_PATH", env_path), patch.object(
                config_route, "_reload_config_only", return_value=None
            ) as mocked_reload:
                result = config_route.update_config(DummyBody({"QUERY_VARIANT_MODE": "minimal"}))
            self.assertEqual(result["changed_keys"], [])
            self.assertFalse(mocked_reload.called)


if __name__ == "__main__":
    unittest.main()
