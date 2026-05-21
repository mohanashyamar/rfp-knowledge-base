# First run

**Prerequisites:** Python 3.10+, Node.js 18+, internet once (~3 GB download).

Open a terminal in the project folder (where `app.py` is).

---

**Step 1 — One-time setup**

```powershell
python app.py setup
```

Creates `.venv`, installs Python + npm packages, downloads models into `models/`, creates `.env`, updates Claude MCP paths.  
Run once per machine (or after a fresh clone).

---

**Step 2 — Start the app**

```powershell
python app.py start
```

Starts API, MCP, and UI. Loads embedding + reranker models (wait for `OK Models loaded`).  
Keep this terminal open.

---

**Step 3 — Open the UI**

In your browser: **http://127.0.0.1:3000**

---

**Step 4 — Add your documents**

In the UI: **Knowledge Base** → upload files → **Ingest**.

---

**Step 5 — Search**

In the UI: **Search** → enter a question.

---

**Stop:** `Ctrl+C` in the terminal from Step 2.

**Next time:** Step 2 and Step 3 only (`python app.py start` → browser).

---

**Optional**

| Step | Command / action |
|------|------------------|
| Check services | `python app.py status` |
| Claude Desktop | Restart Claude after Step 1; use MCP `rfp-knowledge-base` |
| Moved the folder | `python app.py claude-config`, then restart Claude |

**Ports in use:** `python app.py start --api-port 8001 --ui-port 3001`
