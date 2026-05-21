"""
Sync RFP MCP server paths into Claude Desktop's claude_desktop_config.json.

Resolves the config file automatically (platform defaults), optional saved hint,
or an interactive path from the user. Rewrites command/args/cwd on every sync so
moving the project to another drive or machine stays correct.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

CLAUDE_CONFIG_FILENAME = "claude_desktop_config.json"
PROJECT_MCP_JSON = ".mcp.json"
MCP_SERVER_NAME = "rfp-knowledge-base"
STORED_CONFIG_HINT = ".claude_desktop_path"
MAX_PATH_PROMPT_ATTEMPTS = 3


def _allowed_config_roots() -> list[Path]:
    roots = [Path.home().resolve()]
    for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME"):
        value = os.environ.get(key, "")
        if value:
            roots.append(Path(value).resolve())
    return roots


def _is_under_allowed_roots(resolved: Path) -> bool:
    for root in _allowed_config_roots():
        try:
            if resolved == root or root in resolved.parents:
                return True
        except ValueError:
            continue
    return False


def _validate_claude_config_target(path: Path) -> Path:
    """Resolve and reject paths outside trusted user config locations."""
    if ".." in path.parts:
        raise ValueError(f"Invalid config path (path traversal): {path}")
    resolved = path.resolve()
    if resolved.name != CLAUDE_CONFIG_FILENAME:
        raise ValueError(f"Config file must be named {CLAUDE_CONFIG_FILENAME}")
    if not _is_under_allowed_roots(resolved):
        raise ValueError(f"Config path must be under user profile or app data: {resolved}")
    return resolved


def _safe_path_string_for_compare(value: str) -> str:
    text = value.strip()
    if not text or "\0" in text or ".." in Path(text).parts:
        return ""
    return _normalize_path_for_compare(text)


def normalize_user_path(raw: str) -> Path:
    """Accept paths with optional surrounding quotes and env vars (~, %APPDATA%)."""
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1].strip()
    text = os.path.expandvars(text)
    text = os.path.expanduser(text)
    return Path(text)


def _windows_store_claude_config_paths() -> list[Path]:
    """
    Microsoft Store / packaged Claude Desktop (per-user package id varies).

    Example:
      %LOCALAPPDATA%\\Packages\\Claude_pzs8sxrjxfjjc\\LocalCache\\Roaming\\Claude\\
    """
    local = os.environ.get("LOCALAPPDATA", "")
    if not local:
        return []
    packages = Path(local) / "Packages"
    if not packages.is_dir():
        return []
    found: list[Path] = []
    for pkg_dir in sorted(packages.glob("Claude_*"), reverse=True):
        cfg = pkg_dir / "LocalCache" / "Roaming" / "Claude" / CLAUDE_CONFIG_FILENAME
        if cfg.is_file():
            found.append(cfg)
    return found


def candidate_claude_config_files() -> list[Path]:
    """Well-known Claude Desktop config file locations (newest / most common first)."""
    candidates: list[Path] = []
    home = Path.home()
    if sys.platform == "win32":
        candidates.extend(_windows_store_claude_config_paths())
        for base in (
            os.environ.get("APPDATA", ""),
            os.environ.get("LOCALAPPDATA", ""),
            str(home / "AppData" / "Roaming"),
            str(home / "AppData" / "Local"),
        ):
            if base:
                candidates.append(Path(base) / "Claude" / CLAUDE_CONFIG_FILENAME)
    elif sys.platform == "darwin":
        candidates.append(
            home / "Library" / "Application Support" / "Claude" / CLAUDE_CONFIG_FILENAME,
        )
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME", str(home / ".config"))
        candidates.append(Path(xdg) / "Claude" / CLAUDE_CONFIG_FILENAME)
    seen: set[str] = set()
    unique: list[Path] = []
    for path in candidates:
        key = str(path).lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def resolve_config_file_path(
    user_input: str | None,
    *,
    project_root: Path,
    stored_hint_name: str = STORED_CONFIG_HINT,
) -> Path | None:
    """
    Resolve claude_desktop_config.json from user input, saved hint, or auto-discovery.

    user_input may be a file path, a directory (Claude config folder), or empty.
    """
    if user_input and user_input.strip():
        return _path_from_user_input(user_input)
    for candidate in candidate_claude_config_files():
        if candidate.is_file():
            return candidate
    hint_path = project_root / stored_hint_name
    if hint_path.is_file():
        try:
            saved = normalize_user_path(hint_path.read_text(encoding="utf-8").splitlines()[0])
            resolved = _path_from_user_input(str(saved))
            if resolved is not None and resolved.is_file():
                return resolved
        except OSError:
            pass
    return None


def _path_from_user_input(raw: str) -> Path | None:
    path = normalize_user_path(raw)
    if path.is_dir() or path.suffix.lower() != ".json":
        path = path / CLAUDE_CONFIG_FILENAME
    try:
        return _validate_claude_config_target(path)
    except ValueError:
        return None


def _normalize_path_for_compare(value: str) -> str:
    return os.path.normcase(os.path.normpath(value.strip()))


def build_mcp_server_entry(project_root: Path, python_executable: str) -> dict[str, Any]:
    root = project_root.resolve()
    py = Path(python_executable).resolve()
    server_script = (root / "mcp_server" / "server.py").resolve()
    return {
        "type": "stdio",
        "command": str(py),
        "args": [str(server_script)],
        "cwd": str(root),
    }


def is_mcp_entry_stale(
    existing_entry: dict[str, Any] | None,
    expected_entry: dict[str, Any],
) -> bool:
    """True when command, script arg, or cwd differ from the current project layout."""
    if not existing_entry or not isinstance(existing_entry, dict):
        return False
    try:
        old_cmd = _normalize_path_for_compare(str(existing_entry.get("command", "")))
        old_cwd = _normalize_path_for_compare(str(existing_entry.get("cwd", "")))
        old_args = existing_entry.get("args") or []
        old_script = (
            _safe_path_string_for_compare(str(old_args[0]))
            if isinstance(old_args, list) and old_args
            else ""
        )
    except (TypeError, ValueError):
        return True
    new_cmd = _normalize_path_for_compare(str(expected_entry["command"]))
    new_cwd = _normalize_path_for_compare(str(expected_entry["cwd"]))
    new_script = _normalize_path_for_compare(str(expected_entry["args"][0]))
    return old_cmd != new_cmd or old_cwd != new_cwd or old_script != new_script


def _report_stale_paths(
    console: Any,
    existing_entry: dict[str, Any] | None,
    expected_entry: dict[str, Any],
) -> None:
    if not is_mcp_entry_stale(existing_entry, expected_entry):
        return
    old_cwd = (existing_entry or {}).get("cwd", "(none)")
    console.print(
        "[yellow]MCP paths pointed at another folder — updating for this project location.[/yellow]"
    )
    console.print(f"[dim]  Previous cwd : {old_cwd}[/dim]")
    console.print(f"[dim]  New cwd      : {expected_entry['cwd']}[/dim]")


def sync_project_mcp_json(
    project_root: Path,
    python_executable: str,
    *,
    server_name: str = MCP_SERVER_NAME,
) -> Path:
    """Write .mcp.json in the project root (Cursor / workspace MCP config)."""
    mcp_path = project_root.resolve() / PROJECT_MCP_JSON
    entry = build_mcp_server_entry(project_root, python_executable)
    payload: dict[str, Any] = {"mcpServers": {server_name: entry}}
    mcp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return mcp_path


def load_claude_config(config_path: Path) -> dict[str, Any]:
    if not config_path.is_file():
        return {"mcpServers": {}}
    text = config_path.read_text(encoding="utf-8").strip()
    if not text:
        return {"mcpServers": {}}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{config_path} must contain a JSON object.")
    if "mcpServers" not in data or not isinstance(data["mcpServers"], dict):
        data["mcpServers"] = {}
    return data


def _write_claude_config_json(destination: Path, data: dict[str, Any]) -> None:
    """Write only to a path already validated by _validate_claude_config_target."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2) + "\n"
    with destination.open("w", encoding="utf-8") as handle:
        handle.write(payload)


def save_claude_config(config_path: Path, data: dict[str, Any]) -> None:
    destination = _validate_claude_config_target(config_path)
    _write_claude_config_json(destination, data)


def save_config_hint(project_root: Path, config_path: Path) -> None:
    trusted = _validate_claude_config_target(config_path)
    hint_file = project_root / STORED_CONFIG_HINT
    hint_file.write_text(str(trusted) + "\n", encoding="utf-8")


def sync_claude_desktop_config(
    project_root: Path,
    python_executable: str,
    config_path: Path,
    *,
    server_name: str = MCP_SERVER_NAME,
    console: Any | None = None,
) -> dict[str, str]:
    """Merge MCP server entry; returns summary fields for logging."""
    data = load_claude_config(config_path)
    entry = build_mcp_server_entry(project_root, python_executable)
    existing = data.get("mcpServers", {}).get(server_name)
    if console is not None:
        _report_stale_paths(console, existing, entry)
    data["mcpServers"][server_name] = entry
    save_claude_config(config_path, data)
    save_config_hint(project_root, config_path)
    mcp_json_path = sync_project_mcp_json(
        project_root, python_executable, server_name=server_name,
    )
    return {
        "config_path": str(config_path),
        "mcp_json_path": str(mcp_json_path),
        "server_name": server_name,
        "command": entry["command"],
        "server_script": entry["args"][0],
        "cwd": entry["cwd"],
    }


def prompt_for_config_path(console: Any) -> str:
    """Ask the user for Claude Desktop config path (file or folder)."""
    console.print(
        "[yellow]Could not find Claude Desktop config automatically.[/yellow]"
    )
    console.print("[dim]Typical locations (yours may differ on another PC):[/dim]")
    for candidate in candidate_claude_config_files()[:6]:
        console.print(f"  [dim]•[/dim] {candidate}")
    if sys.platform == "win32":
        console.print(
            "  [dim]•[/dim] %LOCALAPPDATA%\\Packages\\Claude_*\\LocalCache\\Roaming\\Claude\\"
            f"{CLAUDE_CONFIG_FILENAME}  [dim](Microsoft Store install)[/dim]"
        )
    console.print(
        "[dim]In Claude Desktop: Settings → Developer → Edit Config (opens the JSON file).[/dim]"
    )
    return console.input(
        "[bold]Paste path to claude_desktop_config.json or its folder[/bold] "
        "(quotes optional, Enter to skip): "
    ).strip()


def _prompt_for_config_path_with_retry(console: Any) -> "Path | None":
    """Ask the user up to MAX_PATH_PROMPT_ATTEMPTS times; return a valid path or None."""
    for attempt in range(1, MAX_PATH_PROMPT_ATTEMPTS + 1):
        entered = prompt_for_config_path(console)
        if not entered:
            console.print("[dim]Skipped Claude Desktop config update.[/dim]")
            return None
        config_path = None
        try:
            config_path = _path_from_user_input(entered)
        except OSError as exc:
            console.print(f"[red]Invalid path:[/red] {exc}")
        if config_path is not None and not config_path.is_file():
            console.print(
                f"[red]File not found:[/red] {config_path} "
                f"(attempt {attempt}/{MAX_PATH_PROMPT_ATTEMPTS})"
            )
            config_path = None
        if config_path is not None:
            return config_path
        if attempt < MAX_PATH_PROMPT_ATTEMPTS:
            console.print("[yellow]Try again or press Enter to skip.[/yellow]")
        else:
            console.print("[red]Could not resolve a valid config path.[/red]")
    return None


def ensure_claude_desktop_config(
    project_root: Path,
    python_executable: str,
    *,
    console: Any | None = None,
    prompt_if_missing: bool = True,
    user_path: str | None = None,
) -> bool:
    """
    Locate (or prompt for) Claude Desktop config and write current project paths.

    Returns True if config was updated, False if skipped or failed.
    """
    config_path = resolve_config_file_path(user_path, project_root=project_root)
    if config_path is None and prompt_if_missing and console is not None:
        config_path = _prompt_for_config_path_with_retry(console)
    if config_path is None:
        return False
    try:
        summary = sync_claude_desktop_config(
            project_root,
            python_executable,
            config_path,
            console=console,
        )
    except (OSError, ValueError) as exc:
        if console is not None:
            console.print(f"[red]Failed to update Claude Desktop config:[/red] {exc}")
        return False
    if console is not None:
        console.print("[green]OK[/green] MCP paths updated for this project folder")
        console.print(f"[dim]  Claude config : {summary['config_path']}[/dim]")
        console.print(f"[dim]  Project MCP   : {summary['mcp_json_path']}[/dim]")
        console.print(f"[dim]  Server        : {summary['server_name']}[/dim]")
        console.print(f"[dim]  Python        : {summary['command']}[/dim]")
        console.print(f"[dim]  Script        : {summary['server_script']}[/dim]")
        console.print(f"[dim]  cwd           : {summary['cwd']}[/dim]")
        console.print(
            "[dim]  Restart Claude Desktop if it was already open.[/dim]"
        )
    return True
