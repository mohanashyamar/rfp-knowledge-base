# System Architecture

Enterprise RFP Knowledge Base is a local retrieval-augmented generation support system. It does not generate final proposal answers by itself. Instead, it retrieves, reranks, and formats source-grounded context that an LLM, agent, or user interface can use to draft answers.

## Design Goals

- Keep source documents and local indexes on the user's machine.
- Support exact keyword retrieval and semantic retrieval.
- Return traceable chunks with source metadata.
- Share the same retrieval behavior across REST and MCP.
- Keep application logging centralized and MCP-safe.

## Components

```text
knowledge_base/ -> ingestor/ -> vector_db/
                         |
                         v
                    core retrieval
                         |
              +----------+----------+
              v                     v
          FastAPI API            MCP server
```

## Ingestion Pipeline

The ingestion pipeline lives in `ingestor/`.

### 1. Document Discovery

`ingestor/build_db.py` scans `knowledge_base/` recursively for supported document types.

Supported extensions are defined in `ingestor/parse_files.py` and include PDF, DOCX, XLSX, PPTX, TXT, CSV, HTML, Markdown, and XML.

### 2. Parsing and Chunking

Ingestion follows **tabular (CSV/Excel)** and **Markdown prose** tracks (`ingestor/parse_files.py`, chunked in `ingestor/build_db.py`).

**Tabular (.csv, .xlsx, .xls):** Default **`INGEST_EXCEL_MARKDOWN_MODE=tabular`**. Per sheet: one **P1 summary** chunk plus one **P0 key-value row** chunk (`Header: value` pairs, optional **`INGEST_ANCHOR_COLUMN`** prefix). Row chunks include an abbreviated inline copy of the sheet summary for keyword recall. Optional **`INGEST_EXCEL_FLATTEN_MERGES`** expands merged cells for `.xlsx` before chunking. **`MarkdownHeaderTextSplitter` and token splitting are skipped** so each row stays self-contained for BGE.

Legacy Excel modes **`pandas_gfm`** / **`markitdown`** still emit sheet-level Markdown and use the prose splitter pipeline below (deprecated for retrieval).

**Prose (PDF, DOCX, PPTX, TXT, MD, HTML, XML, etc.):** MarkItDown converts to Markdown (sections split on `\n---\n` when present).

**Re-ingest required** after switching Excel from legacy markdown to tabular (or vice versa): existing Chroma/BM25 chunks do not match new boundaries.

**Shared prose-like pipeline** (prose documents and legacy Excel markdown modes):

1. **`MarkdownHeaderTextSplitter`** — splits at `#` / `##` / `###`, preserves heading metadata, avoids splitting inside a Markdown table row where possible.
2. **`SentenceTransformersTokenTextSplitter`** — sub-chunks oversized sections using the **configured embedding model’s tokenizer** (`EMBEDDING_MODEL`), with overlap. If that tokenizer cannot be loaded, **`sentence-transformers/all-MiniLM-L6-v2`** is used only for counting tokens (same limits).

**Chunk sizing** (environment overrides in `core/config.py`, defaults shown):

| Variable | Default | Role |
|----------|---------|------|
| `INGEST_CHUNK_SIZE_TOKENS` | `512` | Max tokens per stored chunk after header split |
| `INGEST_CHUNK_OVERLAP_TOKENS` | `64` | Overlap between consecutive token windows |
| `INGEST_MIN_CHUNK_CHARS` | `40` | Minimum character length to keep a chunk |

Row-level key-value tabular chunks keep column semantics in every vector window (512-token BGE limit); wide RFP grids benefit from optional anchor-column injection and empty-column pruning at parse time.

**BGE `bge-small-en-v1.5` (typical laptop retriever):** **384** output dimensions; encoder context is **512 tokens** — text beyond the model limit is truncated at encode time, so **`INGEST_CHUNK_SIZE_TOKENS=512`** aligns with the model. Community guides often use **~50-token overlap**; the project default **64** is a close alternative. Avoid extremely short chunks (weak semantics) and oversized chunks (diluted vectors).

**Reranker candidate count:** Cross-encoders (e.g. `bge-reranker-base`) should score a **bounded** pool, not the whole corpus. A common band is **20–50** unique chunks before reranking. Here, `pool_cap = max_results × RERANK_POOL_MULTIPLIER` (defaults **5×** → **25** when `max_results=5`). Raising **`RERANK_POOL_MULTIPLIER`** (e.g. **10** → **50**) or **`VECTOR_FETCH_PER_QUERY`** improves recall at the cost of **CPU latency** on local reranking.

**Optional production optimizations (not in-repo today):** ONNX runtimes for embeddings on CPU, and approximate / quantized vector storage — reranking still uses raw passage text.

After splitting, chunks get a **`[Source: filename | Section: heading]`** prefix (or `[Source: …]` when no heading) before embedding — lightweight contextual retrieval so vectors retain document and section cues.

### 3. Dense Index

Chunks are embedded through Chroma’s embedding function (`core/vectorstore.py`). **`CLOUD_INFERENCE_ENABLED`** selects a hard-separated stack: when **false**, only **local** BGE presets run (`BAAI/bge-small-en-v1.5` or `bge-base-en-v1.5`); when **true**, only **TIR** or **Gemini** embedding (no local fallback on failure). **`LOCAL_EMBEDDING_FAMILY`** (`auto` \| `qwen3` \| `bge` \| `plain`) applies to the local stack only.

Vectors live under **`vector_db/`**. Default collection name: **`rfp_knowledge`**.

Changing embedding model dimension requires rebuilding or replacing the collection so vectors stay consistent.

### 4. Sparse Index

The same chunk corpus is tokenized and indexed with BM25. The serialized sparse index is stored at:

```text
vector_db/bm25_index.pkl
```

This helps retrieve exact acronyms, IDs, product names, and compliance terms that dense embeddings can miss.

## Retrieval Pipeline

The shared retrieval engine lives in `core/vectorstore.py`.

### 1. Startup

The API and MCP server both call `vectorstore.load()`. This loads:

- The ChromaDB collection.
- The local embedding function.
- The BM25 index, when available.

If the BM25 file is missing, the system still runs semantic search but hybrid retrieval is degraded.

### 2. Query Expansion

`make_query_variants()` creates a small set of query variants from the original user query. Callers can also provide extra variants through the REST API.

### 3. Hybrid Search

For each query variant, the system runs:

- Dense ChromaDB search.
- Sparse BM25 search.

The result lists are merged with reciprocal rank fusion.

### 4. Candidate pool size (before reranking)

Hybrid search builds a **deduplicated** candidate list from all query variants (`core/query_expansion.py` via `make_query_variants()`). Default **`QUERY_VARIANT_MODE=smart`** adds local synonym-style variants for short queries and focus phrases for long queries (no online APIs). `minimal` uses the exact query only; `full` keeps legacy template variants. For **each** variant, dense Chroma and BM25 each retrieve up to **`VECTOR_FETCH_PER_QUERY`** hits (capped by collection size), weighted RRF merges them, then hits merge across variants. Reranking uses a **focused** `rerank_query` (condensed for long questions).

The list is sorted by the fused relevance score and **truncated** to:

```text
pool_cap = max_results × RERANK_POOL_MULTIPLIER
```

Defaults (`core/config.py`): `VECTOR_FETCH_PER_QUERY = 8`, `RERANK_POOL_MULTIPLIER = 5`. With API `max_results = 5`, up to **25** unique chunks enter reranking. Increasing the multiplier or fetch size trades **recall / rerank quality** for **CPU latency** (especially with **CrossEncoder** on a laptop).

### 5. Reranking

`core/reranker.py` applies **one** reranking stage to **every** candidate in that pool (no separate MiniLM “Stage B” in code paths today):

- **Cloud gate** (`CLOUD_INFERENCE_ENABLED`): when false, reranking is always **local** regardless of `RERANK_PROVIDER` / `TIR_*` in `.env`.
- **Cloud stack** (when true): **TIR**, **Gemini**, or **Jina** rerank only — misconfiguration or provider failure raises an error (no local fallback).
- **Local backend** (`LOCAL_RERANKER_BACKEND`, cloud off): **`cross_encoder`** (SentenceTransformers `CrossEncoder`, e.g. `BAAI/bge-reranker-base`) or **`qwen_generative`** (`AutoModelForCausalLM` yes/no softmax on `Qwen/Qwen3-Reranker-*`), or **`auto`** (infer from `RERANKER_MODEL` id).

Returned rows are the top **`max_results`** by `rerank_score`. Config keys **`FAST_RERANKER_TOP_N`** / **`HEAVY_RERANKER_SKIP_THRESHOLD`** remain in allowlists for compatibility but are **not** read by the current reranker implementation.

### 6. Confidence and rescue

`core/retrieval.py` compares the top **`rerank_score`** to **`RETRIEVAL_CONFIDENCE_THRESHOLD`**. If below threshold and **`RETRIEVAL_ENABLE_RESCUE`** is on, a second retrieval uses **`RETRIEVAL_RESCUE_VARIANT_MODE`** and a larger effective **`top_n`** (`max_results × RETRIEVAL_RESCUE_TOPN_MULTIPLIER`) before reranking again — reduces empty outcomes when the first pass is narrow.

### Tuning retrieval output (UI)

In **Settings → Retrieval Settings**, use one-click presets or adjust fields manually:

| Preset | Threshold | Logit bias | Pool × | Fetch | Rescue |
|--------|-----------|------------|--------|-------|--------|
| Strict | 0.65 | 1.0 | 3 | 8 | off |
| Balanced | 0.55 | 0.5 | 4 | 10 | off |
| Permissive | 0.45 | 0.25 | 5 | 12 | on |

- **Lower threshold / bias** → more results (may include weaker matches).
- **Higher pool × / fetch** → search more chunks before reranking (slower, better recall).
- Changes apply on the **next search after Save** (no API restart). Chunk size changes require **re-ingest**.

Preset values are mirrored in `core/inference/presets.py` (`TUNING_STRICT`, `TUNING_BALANCED`, `TUNING_PERMISSIVE`).

### 7. Context Formatting

`core/formatters.py` formats retrieved chunks into XML-style context:

```xml
<rfp_reference_materials>
  <document index="1" source="example.xlsx" page="1">
    Retrieved Markdown content
  </document>
</rfp_reference_materials>
```

This format is intended for prompt injection into an LLM while preserving source boundaries.

## Public Interfaces

### REST API

`api/main.py` starts a FastAPI application and loads the shared vector store and reranker during application startup.

The REST API returns retrieved chunks and compiled context. It does not synthesize final answers.

### MCP Server

`mcp_server/server.py` exposes the same retrieval pipeline as MCP tools. It includes tool instructions that require source-grounded answering by the connected MCP client.

## Centralized Logging

All active application components import `log` from `core/logger.py`.

Runtime behavior:

- Rich terminal logs are written to stderr.
- File logs are written to `logs/app.log`.
- The file handler rotates at 5 MB and keeps three backups.
- Logger propagation is disabled to avoid duplicate output.

The stderr behavior is important for MCP because stdout must remain available for JSON-RPC protocol messages.

## Configuration

Configuration is centralized in `core/config.py` and can be overridden with environment variables or a `.env` file.

Key settings:

```text
EMBEDDING_MODEL
COLLECTION_NAME
VECTOR_DB_PATH
KNOWLEDGE_BASE_PATH
LOG_DIR
```

See `.env.example` for defaults.

### Hugging Face offline mode

Set **`HF_OFFLINE=true`** in `.env` to load local embedding and reranker models from the Hugging Face cache (or from explicit folder paths in `EMBEDDING_MODEL` / `RERANKER_MODEL`) without contacting `huggingface.co`. The app sets `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` and passes `local_files_only=True` to all local model loads (`core/inference/hf_offline.py`).

**Prerequisites (one-time, while online):**

```bash
huggingface-cli download BAAI/bge-small-en-v1.5
huggingface-cli download BAAI/bge-reranker-base
huggingface-cli download sentence-transformers/all-MiniLM-L6-v2
```

The MiniLM model is only needed if ingest cannot load the embedding tokenizer and falls back during chunking.

**Still requires network:** TIR / Gemini / Jina embed or rerank, cloud LLM answer generation, and MCP clients talking to remote APIs. For a fully local retrieval stack, keep `CLOUD_INFERENCE_ENABLED=false` and use local BGE models only.

### Local vs cloud vector indexes

When **`CLOUD_INFERENCE_ENABLED=false`**, Chroma and BM25 use **`VECTOR_DB_PATH`** (default `vector_db`) and **`COLLECTION_NAME`**. When cloud testing is enabled, the app uses **`CLOUD_VECTOR_DB_PATH`** (default `vector_db_cloud`) and **`CLOUD_COLLECTION_NAME`** so local and cloud indexes never share the same files. Re-ingest after switching modes.
