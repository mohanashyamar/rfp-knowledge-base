"""Tests for local model path resolution and presence checks."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core.model_setup import (
    bootstrap_env_file,
    is_model_present,
    model_dir,
    resolve_model_path,
)


class TestResolveModelPath(unittest.TestCase):
    def test_relative_models_path_becomes_absolute(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw = "models/bge-base-en-v1.5"
            resolved = resolve_model_path(root, raw)
            self.assertEqual(resolved, str((root / raw).resolve()))

    def test_hub_id_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                resolve_model_path(root, "BAAI/bge-base-en-v1.5"),
                "BAAI/bge-base-en-v1.5",
            )


class TestIsModelPresent(unittest.TestCase):
    def test_false_when_weights_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            self.assertFalse(is_model_present(path))

    def test_true_when_config_and_weights_exist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "config.json").write_text("{}", encoding="utf-8")
            (path / "model.safetensors").write_text("", encoding="utf-8")
            self.assertTrue(is_model_present(path))


class TestBootstrapEnvFile(unittest.TestCase):
    def test_writes_relative_model_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env.example").write_text(
                "EMBEDDING_MODEL=old\nRERANKER_MODEL=old\n",
                encoding="utf-8",
            )
            class _Console:
                def print(self, *_args, **_kwargs) -> None:
                    """No-op Rich console stub for bootstrap_env_file tests."""
                    pass
            bootstrap_env_file(root, _Console())
            text = (root / ".env").read_text(encoding="utf-8")
            self.assertIn("EMBEDDING_MODEL=models/bge-base-en-v1.5", text)
            self.assertIn("RERANKER_MODEL=models/bge-reranker-base", text)
            self.assertIn("HF_OFFLINE=true", text)


class TestModelDir(unittest.TestCase):
    def test_under_project_models(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = root / "models" / "bge-reranker-base"
            self.assertEqual(model_dir(root, "bge-reranker-base"), expected.resolve())
