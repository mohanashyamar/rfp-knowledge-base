# Setup and moving the project

For a full walkthrough (terminal → browser UI), see **[FIRST_RUN.md](FIRST_RUN.md)**.

## First-time setup (new clone or new PC)

From the project root:

```bash
python app.py setup
```

This will:

1. Create `.venv` and install Python dependencies
2. Update Claude Desktop MCP paths for **this folder** (Cursor uses `~/.cursor/mcp.json`, not a project `.mcp.json`)
3. Download embedding + reranker models into `models/` (~1.5 GB, needs internet once)
4. Create `.env` from `.env.example`
5. Install UI dependencies (`npm install` in `ui/`)

Then:

```bash
python app.py start
```

Restart **Claude Desktop** after the first setup so it loads the new MCP paths.

## Moved project or changed drive

MCP config uses **absolute** paths (`command`, `args`, `cwd`). After you move or copy the project:

1. Open a terminal in the **new** project folder (where `app.py` is).
2. Run:

```bash
python app.py claude-config
```

or:

```bash
python app.py start
```

3. Restart Claude Desktop.

You do not need to edit `claude_desktop_config.json` by hand — sync rewrites all three paths from the folder you run the command from.

If Claude config is not found automatically (e.g. Microsoft Store install), paste the path when prompted, or use:

```bash
python app.py claude-config -p "C:\Users\YOU\AppData\Local\Packages\Claude_...\Claude\claude_desktop_config.json"
```

Quotes around the path are optional.

## What gets updated

| File | Purpose |
|------|---------|
| Claude Desktop `claude_desktop_config.json` | Claude app MCP server |
| Cursor `~/.cursor/mcp.json` | Cursor IDE MCP servers (edit manually when the project moves) |

`python app.py claude-config` updates Claude Desktop only. Add or update `rfp-knowledge-base` in your user Cursor config with current `python.exe`, `mcp_server/server.py`, and project `cwd`.
