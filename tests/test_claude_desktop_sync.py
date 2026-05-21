"""Tests for Claude Desktop config path resolution and MCP entry building."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from core.claude_desktop_sync import (
    CLAUDE_CONFIG_FILENAME,
    MCP_SERVER_NAME,
    PROJECT_MCP_JSON,
    _windows_store_claude_config_paths,
    build_mcp_server_entry,
    is_mcp_entry_stale,
    load_claude_config,
    normalize_user_path,
    resolve_config_file_path,
    sync_claude_desktop_config,
    sync_project_mcp_json,
)


class TestNormalizeUserPath(unittest.TestCase):
    def test_strips_double_quotes(self) -> None:
        self.assertEqual(
            normalize_user_path('"C:/Users/me/AppData/Roaming/Claude"'),
            Path("C:/Users/me/AppData/Roaming/Claude"),
        )

    def test_strips_single_quotes(self) -> None:
        self.assertEqual(
            normalize_user_path("'D:/config/claude_desktop_config.json'"),
            Path("D:/config/claude_desktop_config.json"),
        )

    def test_no_quotes(self) -> None:
        self.assertEqual(
            normalize_user_path("D:/config/claude_desktop_config.json"),
            Path("D:/config/claude_desktop_config.json"),
        )


class TestResolveConfigFilePath(unittest.TestCase):
    def test_directory_appends_filename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_dir = root / "Claude"
            claude_dir.mkdir()
            cfg = claude_dir / "claude_desktop_config.json"
            cfg.write_text("{}", encoding="utf-8")
            resolved = resolve_config_file_path(
                str(claude_dir),
                project_root=root,
            )
            self.assertEqual(resolved, cfg.resolve())

    def test_file_path_direct(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "claude_desktop_config.json"
            cfg.write_text("{}", encoding="utf-8")
            resolved = resolve_config_file_path(
                f'"{cfg}"',
                project_root=root,
            )
            self.assertEqual(resolved, cfg.resolve())


class TestSyncClaudeDesktopConfig(unittest.TestCase):
    def test_writes_mcp_server_with_absolute_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py = root / "venv" / "python.exe"
            py.parent.mkdir(parents=True)
            py.write_text("", encoding="utf-8")
            script = root / "mcp_server" / "server.py"
            script.parent.mkdir(parents=True)
            script.write_text("# mcp", encoding="utf-8")
            cfg = root / "claude_desktop_config.json"
            cfg.write_text('{"mcpServers": {"other": {"command": "x"}}}', encoding="utf-8")
            sync_claude_desktop_config(root, str(py), cfg)
            data = json.loads(cfg.read_text(encoding="utf-8"))
            entry = data["mcpServers"][MCP_SERVER_NAME]
            self.assertEqual(entry["command"], str(py.resolve()))
            self.assertEqual(entry["args"], [str(script.resolve())])
            self.assertEqual(entry["cwd"], str(root.resolve()))
            self.assertIn("other", data["mcpServers"])

    def test_load_empty_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "claude_desktop_config.json"
            cfg.write_text("", encoding="utf-8")
            data = load_claude_config(cfg)
            self.assertEqual(data, {"mcpServers": {}})


class TestWindowsStoreDiscovery(unittest.TestCase):
    def test_finds_config_under_claude_packages_glob(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp)
            pkg = local / "Packages" / "Claude_testpkg123"
            cfg_dir = pkg / "LocalCache" / "Roaming" / "Claude"
            cfg_dir.mkdir(parents=True)
            cfg = cfg_dir / CLAUDE_CONFIG_FILENAME
            cfg.write_text("{}", encoding="utf-8")
            import os
            old = os.environ.get("LOCALAPPDATA")
            os.environ["LOCALAPPDATA"] = str(local)
            try:
                found = _windows_store_claude_config_paths()
            finally:
                if old is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = old
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0], cfg)


class TestIsMcpEntryStale(unittest.TestCase):
    def test_stale_when_cwd_differs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py = root / ".venv" / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            py.touch()
            (root / "mcp_server").mkdir()
            (root / "mcp_server" / "server.py").touch()
            expected = build_mcp_server_entry(root, str(py))
            old = dict(expected)
            old["cwd"] = "D:\\OtherDrive\\old-project"
            self.assertTrue(is_mcp_entry_stale(old, expected))

    def test_not_stale_when_matching(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py = root / ".venv" / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            py.touch()
            (root / "mcp_server").mkdir()
            (root / "mcp_server" / "server.py").touch()
            expected = build_mcp_server_entry(root, str(py))
            self.assertFalse(is_mcp_entry_stale(expected, expected))


class TestSyncProjectMcpJson(unittest.TestCase):
    def test_writes_expected_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py = root / ".venv" / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            py.write_text("", encoding="utf-8")
            script = root / "mcp_server" / "server.py"
            script.parent.mkdir(parents=True)
            script.write_text("# mcp", encoding="utf-8")
            out = sync_project_mcp_json(root, str(py))
            self.assertEqual(out.name, PROJECT_MCP_JSON)
            data = json.loads(out.read_text(encoding="utf-8"))
            entry = data["mcpServers"][MCP_SERVER_NAME]
            self.assertEqual(entry["command"], str(py.resolve()))
            self.assertEqual(entry["args"], [str(script.resolve())])
            self.assertEqual(entry["cwd"], str(root.resolve()))


class TestBuildMcpServerEntry(unittest.TestCase):
    def test_entry_shape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            py = root / ".venv" / "Scripts" / "python.exe"
            py.parent.mkdir(parents=True)
            py.touch()
            (root / "mcp_server").mkdir()
            (root / "mcp_server" / "server.py").touch()
            entry = build_mcp_server_entry(root, str(py))
            self.assertEqual(entry["type"], "stdio")
            self.assertTrue(entry["args"][0].endswith("server.py"))
