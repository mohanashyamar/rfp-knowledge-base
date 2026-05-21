# Local model weights (not in Git)

Weight files are **not** stored in the repository (~1.5 GB total).

## First-time download

From the project root, with internet access:

```bash
python app.py setup
```

This downloads into this folder:

| Folder | Hugging Face id | Size (approx.) |
|--------|-----------------|----------------|
| `bge-base-en-v1.5/` | `BAAI/bge-base-en-v1.5` | ~420 MB |
| `bge-reranker-base/` | `BAAI/bge-reranker-base` | ~1.1 GB |

Setup also creates `.env` with paths like `models/bge-base-en-v1.5` and sets `HF_OFFLINE=true` for offline use afterward.

## Another machine

Clone the repo, run `python app.py setup` again — models download locally; they are not pulled from Git.

## Moved folder or new drive

Run `python app.py claude-config` or `python app.py start` from the new location, then restart Claude Desktop. See [docs/SETUP.md](../docs/SETUP.md).
