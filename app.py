"""
app.py — RFP Knowledge Base CLI
--------------------------------
Single entry-point for all project commands.

Usage:
  python app.py setup       First-time install (venv, Claude Desktop MCP paths, then deps)
  python app.py ingest      Index documents from knowledge_base/
  python app.py start       Start API + UI (Claude MCP sync first, then API/MCP/UI)
  python app.py start --api Start only the FastAPI server
  python app.py start --ui  Start only the React UI panel
  python app.py start --claude-config-path "C:\\...\\claude_desktop_config.json"
                            Claude config file/folder if auto-find fails (quotes optional)
  python app.py start --api-port 8001 --ui-port 3001   Custom ports (Vite proxy follows API port)
  python app.py start --install-ui-deps                Run npm install in ui/ if node_modules missing
  python app.py claude-config                          Update Claude Desktop MCP paths only
  python app.py status      Show live health of all services
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table


def _bootstrap_stdio() -> None:
    """Reduce UnicodeEncodeError on legacy Windows consoles when Rich prints."""
    if sys.platform == "win32":
        os.environ.setdefault("PYTHONUTF8", "1")
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass


_bootstrap_stdio()

# ── Globals ──────────────────────────────────────────────────────────────────

app     = typer.Typer(no_args_is_help=True, add_completion=False)
console = Console()

ROOT   = Path(__file__).parent.resolve()
UI_DIR = ROOT / "ui"
LOGS   = ROOT / "logs"

DEFAULT_API_PORT = 8000
DEFAULT_UI_PORT  = 3000
_RESTART_CODE    = 3       # sentinel: app.py relaunches API when it exits with this code
_RESTART_ALL_CODE = 4      # sentinel: app.py relaunches API + MCP when possible


# ── Helpers ───────────────────────────────────────────────────────────────────

def _python() -> str:
    """Resolve the virtual-environment Python (falls back to sys.executable)."""
    for venv in (".venv", "venv"):
        for scripts_bin in ("Scripts", "bin"):
            for exe in ("python.exe", "python"):
                p = ROOT / venv / scripts_bin / exe
                if p.exists():
                    return str(p)
    return sys.executable


def _npm() -> list[str]:
    """Return npm command list, handling Windows .cmd extension."""
    cmd = "npm.cmd" if sys.platform == "win32" else "npm"
    return [cmd]


def _tcp_port_free(port: int) -> bool:
    """True if nothing is listening on port (connect-probe, works on Windows)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        try:
            s.connect(("127.0.0.1", port))
            return False  # connected → something is listening
        except OSError:
            return True   # refused → port is free


def _kill_port_psutil(port: int) -> bool:
    """Use psutil to find and kill the process on *port*. Returns True if port is freed."""
    import psutil
    for conn in psutil.net_connections(kind="tcp"):
        if conn.laddr.port == port and conn.pid:
            try:
                psutil.Process(conn.pid).kill()
                time.sleep(0.6)
                return _tcp_port_free(port)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    return False


def _kill_port_win32(port: int) -> bool:
    """Use netstat + taskkill to free *port* on Windows. Returns True if port is freed."""
    result = subprocess.run(["netstat", "-ano"], capture_output=True, text=True)
    for line in result.stdout.splitlines():
        if f":{port} " in line and "LISTENING" in line:
            pid = line.split()[-1]
            subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
            time.sleep(0.6)
            return _tcp_port_free(port)
    return False


def _kill_port(port: int) -> bool:
    """Kill the process occupying *port*. Returns True if the port was freed."""
    try:
        return _kill_port_psutil(port)
    except ImportError:
        pass
    if sys.platform == "win32":
        try:
            return _kill_port_win32(port)
        except (subprocess.SubprocessError, OSError):
            pass
    return False


def _uvicorn_import_ok() -> bool:
    probe = subprocess.run(
        [_python(), "-c", "import uvicorn"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    return probe.returncode == 0


def _ensure_ui_node_modules(install_ui_deps: bool) -> None:
    if (UI_DIR / "node_modules").is_dir():
        return
    hint = "Run [bold]python app.py setup[/bold] or [bold]npm install[/bold] in [bold]ui/[/bold]"
    if install_ui_deps:
        console.print("[yellow]>[/yellow] [bold]Installing UI dependencies[/bold] (npm install)…")
        result = subprocess.run(_npm() + ["install"], cwd=str(UI_DIR))
        if result.returncode != 0:
            console.print("[red]npm install failed.[/red] Install Node.js from https://nodejs.org")
            raise typer.Exit(1)
        console.print("[green]OK[/green] UI dependencies installed.")
        return
    console.print("[red]UI dependencies missing[/red] (no ui/node_modules). " + hint + ".")
    console.print("[dim]Tip: add flag [bold]--install-ui-deps[/bold] to install automatically.[/dim]")
    raise typer.Exit(1)


def _wait_api_models_loaded(api_port: int, timeout_s: float = 600.0) -> None:
    """
    Block until the API process has finished lifespan startup (embedding + reranker loaded).

    Uvicorn does not serve HTTP until FastAPI lifespan completes, so connection refused / errors are expected until then.
    """
    url = f"http://127.0.0.1:{api_port}/api/health"
    deadline = time.monotonic() + timeout_s
    console.print(
        "[yellow]>[/yellow] Waiting for embedding + reranker — API stays offline until load completes "
        f"(timeout {timeout_s:.0f}s)…"
    )
    last_err: str | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3.0) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            if payload.get("db_ready") is True:
                console.print("[green]OK[/green] Models loaded — API is accepting requests.")
                return
            last_err = f"health db_ready={payload.get('db_ready')!r}"
        except (urllib.error.URLError, json.JSONDecodeError) as err:
            last_err = str(err)
        time.sleep(0.45)
    console.print(
        f"[red]Timed out waiting for API after model load ({timeout_s:.0f}s).[/red] Last: {last_err}"
    )
    raise typer.Exit(1)


def _launch_api_proc(api_port: int) -> subprocess.Popen:
    """Start the uvicorn API subprocess and return the Popen handle."""
    return subprocess.Popen(
        [_python(), "-m", "uvicorn", "api.main:app",
         "--host", "0.0.0.0", "--port", str(api_port)],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )


def _launch_mcp_proc() -> subprocess.Popen:
    """Start the MCP bridge subprocess and return the Popen handle."""
    return subprocess.Popen(
        [_python(), "mcp_server/server.py"],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )


def _drain_subprocess_log(proc: subprocess.Popen, label: str, style: str, max_lines: int = 48) -> None:
    """After early exit, print tail of captured stdout (call before any thread reads stdout)."""
    if proc.stdout is None:
        return
    try:
        out, _ = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        return
    if not out:
        return
    lines = [ln.rstrip() for ln in out.splitlines() if ln.strip()]
    tail = lines[-max_lines:]
    if not tail:
        return
    console.print(f"[{style}]--- Last lines from {label} ---[/{style}]")
    for line in tail:
        console.print(f"[dim][{label}][/dim] {line}")


def _stream(proc: subprocess.Popen, label: str, style: str) -> None:
    """Thread target: read subprocess stdout line by line and print labeled."""
    try:
        for raw in proc.stdout:                          # type: ignore[union-attr]
            line = raw.rstrip()
            if line:
                console.print(f"[{style}][{label}][/{style}] {line}")
    except OSError:
        pass


def _banner() -> None:
    console.print(
        Panel(
            "[bold]RFP Knowledge Base[/bold]\n"
            "[dim]Proposal automation - knowledge retrieval and answer generation[/dim]",
            border_style="blue",
            padding=(0, 2),
        )
    )


# ── Commands ──────────────────────────────────────────────────────────────────

@app.command()
def setup() -> None:
    """
    First-time setup: virtualenv, Claude Desktop MCP paths, Python/Node deps,
    download local models into models/, and bootstrap .env.
    """
    _banner()
    console.rule("[bold]Setup[/bold]")

    # 1. Virtual environment
    venv_dir = ROOT / ".venv"
    if not venv_dir.exists():
        console.print("[blue]>[/blue] Creating Python virtual environment (.venv)…")
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
        console.print("[green]OK[/green] Virtual environment created")
    else:
        console.print("[green]OK[/green] Virtual environment already exists")

    console.print()
    console.print("[blue]>[/blue] Syncing Claude Desktop MCP config…")
    _sync_claude_desktop(prompt_if_missing=True)

    # 3. Python dependencies
    console.print("[blue]>[/blue] Installing Python dependencies…")
    subprocess.run(
        [_python(), "-m", "pip", "install", "--upgrade", "pip", "-q"],
        check=True,
    )
    subprocess.run(
        [_python(), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")],
        check=True,
    )
    console.print("[green]OK[/green] Python dependencies installed")

    # 4. Project directories
    for folder in ("knowledge_base", "vector_db", "logs", "models"):
        (ROOT / folder).mkdir(exist_ok=True)
    console.print("[green]OK[/green] Project folders ready (knowledge_base, vector_db, logs, models)")

    sys.path.insert(0, str(ROOT))
    from core.model_setup import bootstrap_env_file, ensure_local_models
    console.print("[blue]>[/blue] Downloading local embedding + reranker models (first run, ~1.5 GB)…")
    ensure_local_models(ROOT, console)
    bootstrap_env_file(ROOT, console)

    # 5. Node.js dependencies for UI
    if not (UI_DIR / "node_modules").exists():
        console.print("[blue]>[/blue] Installing Node.js dependencies for UI…")
        result = subprocess.run(_npm() + ["install"], cwd=str(UI_DIR))
        if result.returncode != 0:
            console.print(
                "[yellow]![/yellow]  npm install failed - make sure Node.js is installed "
                "(https://nodejs.org). UI will not work without it."
            )
        else:
            console.print("[green]OK[/green] Node.js dependencies installed")
    else:
        console.print("[green]OK[/green] Node.js dependencies already installed")

    console.print()
    console.print("[bold green]Setup complete![/bold green]")
    console.print(
        "  Next: add documents to [bold]knowledge_base/[/bold] or use the UI upload, "
        "then run [bold]python app.py start[/bold]"
    )


@app.command()
def ingest() -> None:
    """Deprecated in strict mode: use UI upload + Ingest from Knowledge Base page."""
    _banner()
    console.rule("[bold]Ingesting Documents[/bold]")
    console.print(
        "[yellow]![/yellow] Local folder ingestion is disabled.\n"
        "  Use [bold]UI -> Knowledge Base[/bold]: upload files to staging, then click [bold]Ingest[/bold]."
    )
    raise typer.Exit(1)


def _configure_hf_offline_for_cli() -> None:
    """Ensure HF offline env is set before any child API/MCP/ingest process."""
    sys.path.insert(0, str(ROOT))
    from core.inference.hf_offline import configure_hf_offline
    configure_hf_offline()


def _sync_claude_desktop(
    *,
    prompt_if_missing: bool = True,
    user_path: str | None = None,
) -> bool:
    """Write current project paths into Claude Desktop MCP config."""
    sys.path.insert(0, str(ROOT))
    from core.claude_desktop_sync import ensure_claude_desktop_config
    return ensure_claude_desktop_config(
        ROOT,
        _python(),
        console=console,
        prompt_if_missing=prompt_if_missing,
        user_path=user_path,
    )


@app.command("claude-config")
def claude_config(
    path: str = typer.Option(
        "",
        "--path",
        "-p",
        help="Claude Desktop config file or folder (quotes optional). Prompts if omitted and not auto-found.",
    ),
    no_prompt: bool = typer.Option(
        False,
        "--no-prompt",
        help="Do not ask for a path when auto-discovery fails.",
    ),
) -> None:
    """Update Claude Desktop + .mcp.json MCP paths for this project folder (run after clone or move)."""
    _banner()
    console.rule("[bold]Claude Desktop config[/bold]")
    updated = _sync_claude_desktop(
        prompt_if_missing=not no_prompt,
        user_path=path.strip() or None,
    )
    if not updated:
        raise typer.Exit(1)


def _wait_for_port_free(port: int) -> None:
    """Poll up to 5 s for the port to free, then force-kill if still occupied."""
    for _ in range(20):
        if _tcp_port_free(port):
            return
        time.sleep(0.25)
    _kill_port(port)


def _precheck_api(api_port: int) -> None:
    if not _uvicorn_import_ok():
        console.print(
            "[red]Cannot import uvicorn.[/red] Use project venv Python: "
            "[bold]python app.py setup[/bold] then run this command again "
            "(do not use bare [bold]py[/bold] if it points outside .venv)."
        )
        raise typer.Exit(1)
    if not _tcp_port_free(api_port):
        console.print(f"[yellow]>[/yellow] Port {api_port} is in use — killing occupying process…")
        if _kill_port(api_port):
            console.print(f"[green]OK[/green] Port {api_port} freed.")
        else:
            console.print(
                f"[red]Could not free port {api_port}.[/red] "
                f"Stop the process manually or use [bold]--api-port {api_port + 1}[/bold]"
            )
            raise typer.Exit(1)


def _precheck_ui(ui_port: int, install_ui_deps: bool) -> None:
    _ensure_ui_node_modules(install_ui_deps)
    if not _tcp_port_free(ui_port):
        console.print(f"[yellow]>[/yellow] Port {ui_port} is in use — killing occupying process…")
        if _kill_port(ui_port):
            console.print(f"[green]OK[/green] Port {ui_port} freed.")
        else:
            console.print(
                f"[red]Could not free port {ui_port}.[/red] "
                f"Stop the process manually or use [bold]--ui-port {ui_port + 1}[/bold]"
            )
            raise typer.Exit(1)


def _check_mcp_after_api_start(procs: list) -> None:
    for name, proc in procs:
        if name == "MCP" and proc.poll() is not None:
            console.print(
                f"[red]MCP exited during API startup (code {proc.returncode}).[/red] "
                "Check MCP logs — model preload may have failed."
            )
            _drain_subprocess_log(proc, name, "red")
            raise typer.Exit(1)


def _check_immediate_exits(procs: list, start_api: bool) -> None:
    if not start_api:
        time.sleep(1.2)
    for name, proc in procs:
        if proc.poll() is not None:
            console.print(f"[red]{name} exited immediately (exit code {proc.returncode}).[/red]")
            _drain_subprocess_log(proc, name, "red")
            raise typer.Exit(1)


def _launch_services(
    start_api: bool,
    start_mcp: bool,
    start_ui: bool,
    api_port: int,
    ui_port: int,
) -> list:
    LOGS.mkdir(exist_ok=True)
    procs: list = []

    if start_api:
        api_url = f"http://127.0.0.1:{api_port}"
        console.print(f"[blue]>[/blue] Launching API process → [bold]{api_url}[/bold]")
        console.print(
            "[dim]  Models load inside this process first; the port opens only after that finishes.[/dim]"
        )
        procs.append(("API", _launch_api_proc(api_port)))

    if start_mcp:
        console.print("[blue]>[/blue] Launching MCP process")
        console.print(
            "[dim]  Loads embedding + reranker before the MCP stdio session handles requests.[/dim]"
        )
        procs.append(("MCP", _launch_mcp_proc()))

    if start_api:
        _wait_api_models_loaded(api_port)
        _check_mcp_after_api_start(procs)

    if start_ui:
        ui_url = f"http://127.0.0.1:{ui_port}"
        console.print(f"[blue]>[/blue] Starting UI panel on [bold]{ui_url}[/bold]")
        ui_env = os.environ.copy()
        ui_env["RFP_API_PORT"] = str(api_port)
        ui_proc = subprocess.Popen(
            _npm() + ["run", "dev", "--", "--port", str(ui_port)],
            cwd=str(UI_DIR),
            env=ui_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        procs.append(("UI", ui_proc))

    if not procs:
        console.print("[red]Nothing to start.[/red]")
        raise typer.Exit(1)

    _check_immediate_exits(procs, start_api)
    return procs


def _start_log_threads(procs: list) -> None:
    for name, proc in procs:
        if name == "API":
            style = "blue"
        elif name == "MCP":
            style = "magenta"
        else:
            style = "green"
        threading.Thread(target=_stream, args=(proc, name, style), daemon=True).start()


def _restart_mcp_in_procs(procs: list) -> None:
    mcp_proc = next((p for n, p in procs if n == "MCP"), None)
    if mcp_proc is None:
        console.print("[yellow]![/yellow] MCP is not managed by this app.py session.")
        return
    try:
        mcp_proc.terminate()
        mcp_proc.wait(timeout=5)
    except (subprocess.TimeoutExpired, OSError):
        mcp_proc.kill()
    new_mcp = _launch_mcp_proc()
    updated = [(n, p) for n, p in procs if n != "MCP"] + [("MCP", new_mcp)]
    procs.clear()
    procs.extend(updated)
    threading.Thread(target=_stream, args=(new_mcp, "MCP", "magenta"), daemon=True).start()


def _handle_dead_proc(
    name: str,
    old_proc: subprocess.Popen,
    procs: list,
    start_api: bool,
    api_port: int,
) -> bool:
    """Handle one dead process entry. Updates *procs* in-place. Returns True if loop should stop."""
    if name == "API" and old_proc.returncode == _RESTART_CODE and start_api:
        console.print("[yellow]>[/yellow] API restarting with updated config…")
        _wait_for_port_free(api_port)
        new_proc = _launch_api_proc(api_port)
        updated = [(n, p) for n, p in procs if n != "API"] + [("API", new_proc)]
        procs.clear()
        procs.extend(updated)
        threading.Thread(target=_stream, args=(new_proc, "API", "blue"), daemon=True).start()
        console.print("[green]OK[/green] API process restarted — models loading…")
        return False
    if name == "API" and old_proc.returncode == _RESTART_ALL_CODE and start_api:
        console.print("[yellow]>[/yellow] API requested full restart (API + MCP)…")
        _wait_for_port_free(api_port)
        new_api = _launch_api_proc(api_port)
        updated = [(n, p) for n, p in procs if n != "API"] + [("API", new_api)]
        procs.clear()
        procs.extend(updated)
        threading.Thread(target=_stream, args=(new_api, "API", "blue"), daemon=True).start()
        _restart_mcp_in_procs(procs)
        console.print("[green]OK[/green] API and MCP restarted.")
        return False
    console.print(f"[red]{name} exited unexpectedly (code {old_proc.returncode}).[/red]")
    return True


def _run_monitor_loop(procs: list, start_api: bool, api_port: int) -> None:
    try:
        while True:
            time.sleep(0.5)
            dead = [(n, p) for n, p in procs if p.poll() is not None]
            if not dead:
                continue
            should_stop = False
            for name, old_proc in dead:
                if _handle_dead_proc(name, old_proc, procs, start_api, api_port):
                    should_stop = True
            if should_stop:
                break
    except KeyboardInterrupt:
        console.print()


def _stop_services(procs: list) -> None:
    if not procs:
        return
    console.print("[yellow]>[/yellow] Stopping services…")
    for name, proc in procs:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except (subprocess.TimeoutExpired, OSError):
            proc.kill()
        console.print(f"  [dim]Stopped {name}[/dim]")


@app.command()
def start(
    api: bool = typer.Option(False, "--api", help="Start only the FastAPI server"),
    ui:  bool = typer.Option(False, "--ui",  help="Start only the React UI panel"),
    mcp: bool = typer.Option(True, "--mcp/--no-mcp", help="Start MCP server alongside API."),
    api_port: int = typer.Option(
        DEFAULT_API_PORT,
        "--api-port",
        help="Port for the FastAPI server (Vite dev proxy uses this via RFP_API_PORT).",
    ),
    ui_port: int = typer.Option(
        DEFAULT_UI_PORT,
        "--ui-port",
        help="Port for the Vite dev server.",
    ),
    install_ui_deps: bool = typer.Option(
        False,
        "--install-ui-deps",
        help="If ui/node_modules is missing, run npm install automatically.",
    ),
    claude_sync: bool = typer.Option(
        True,
        "--claude-sync/--no-claude-sync",
        help="Update Claude Desktop MCP config with this project's paths.",
    ),
    claude_config_path: str = typer.Option(
        "",
        "--claude-config-path",
        help="Claude Desktop config file or folder (quotes optional). Prompted at start if auto-find fails.",
    ),
) -> None:
    """
    Start services. Syncs Claude Desktop MCP paths first (when API/MCP start),
    then launches API + MCP + UI. Use --claude-config-path if auto-find fails.
    """
    start_api = not ui
    start_ui  = not api
    start_mcp = start_api and mcp

    _banner()

    if claude_sync and (start_mcp or start_api):
        console.print("[blue]>[/blue] Syncing Claude Desktop MCP config for this project…")
        _sync_claude_desktop(
            prompt_if_missing=True,
            user_path=claude_config_path.strip() or None,
        )

    _configure_hf_offline_for_cli()

    if start_api:
        _precheck_api(api_port)

    if start_ui:
        _precheck_ui(ui_port, install_ui_deps)

    procs: list = []
    try:
        procs = _launch_services(start_api, start_mcp, start_ui, api_port, ui_port)
        _start_log_threads(procs)
        console.print()
        console.print("[dim]Press Ctrl+C to stop all services.[/dim]")
        console.print()
        _run_monitor_loop(procs, start_api, api_port)
    finally:
        _stop_services(procs)


def _get_json(url: str, timeout: float = 3.0):
    import httpx
    try:
        r = httpx.get(url, timeout=timeout)
        if not r.headers.get("content-type", "").startswith("application/json"):
            return None
        return r.json()
    except (httpx.HTTPError, json.JSONDecodeError, OSError):
        return None


def _http_ok(url: str, timeout: float = 3.0) -> bool:
    import httpx
    try:
        r = httpx.get(url, timeout=timeout)
        return r.status_code < 500
    except (httpx.HTTPError, OSError):
        return False


def _api_detail(api_data: dict) -> str:
    chunks = api_data.get("chunk_count")
    model = api_data.get("embedding_model") or ""
    detail = f"db_ready={bool(api_data.get('db_ready'))}"
    if chunks is not None:
        detail += f", chunks={chunks}"
    if model:
        detail += f", model={model}"
    return detail


def _add_kb_row(table, api_base: str) -> None:
    stat = _get_json(f"{api_base}/api/status")
    if stat:
        chunks = stat.get("chunk_count", 0)
        sources = stat.get("source_files") or []
        n_sources = len(sources) if isinstance(sources, list) else 0
        status_text = "[green]indexed[/green]" if chunks else "[yellow]empty[/yellow]"
        table.add_row("Knowledge Base", "", status_text, f"{chunks:,} chunks - {n_sources} files")


@app.command()
def status(
    api_port: int = typer.Option(DEFAULT_API_PORT, "--api-port", help="API port to probe."),
    ui_port: int = typer.Option(DEFAULT_UI_PORT, "--ui-port", help="UI port to probe."),
) -> None:
    """Show the live health status of all services."""
    _banner()
    console.rule("[bold]Status[/bold]")

    api_base = f"http://127.0.0.1:{api_port}"
    ui_base = f"http://127.0.0.1:{ui_port}"

    api_data = _get_json(f"{api_base}/api/health")
    ui_ok = _http_ok(ui_base)

    table = Table(show_header=True, header_style="bold", box=None, padding=(0, 2))
    table.add_column("Service", style="bold")
    table.add_column("URL")
    table.add_column("Status", min_width=14)
    table.add_column("Detail")

    if api_data is not None:
        table.add_row("API", api_base, "[green]running[/green]", _api_detail(api_data))
    else:
        table.add_row(
            "API",
            api_base,
            "[red]offline[/red]",
            f"run: python app.py start --api --api-port {api_port}",
        )

    if ui_ok:
        table.add_row("UI", ui_base, "[green]running[/green]", "Config panel")
    else:
        table.add_row(
            "UI",
            ui_base,
            "[red]offline[/red]",
            f"run: python app.py start --ui --ui-port {ui_port}",
        )

    if api_data is not None:
        _add_kb_row(table, api_base)

    console.print()
    console.print(table)
    console.print()


@app.command()
def bridge() -> None:
    """
    Start the MCP server for Claude Desktop integration.
    Keep this running while using Claude Desktop with RFP context.
    """
    _banner()
    _sync_claude_desktop(prompt_if_missing=True)
    console.print("[blue]>[/blue] Starting MCP bridge for Claude Desktop…")
    console.print("[dim]Keep this window open while using Claude Desktop.[/dim]")
    console.print()

    result = subprocess.run(
        [_python(), "mcp_server/server.py"],
        cwd=str(ROOT),
    )
    if result.returncode != 0:
        console.print("[red]MCP bridge exited with an error.[/red]")
        raise typer.Exit(result.returncode)


# ── Entry-point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app()
