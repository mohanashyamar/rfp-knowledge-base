# API Reference

The REST API exposes the local retrieval engine over HTTP. It is designed for custom applications, automation scripts, and LLM agents that need source-grounded context from the local RFP knowledge base.

Base URL:

```text
http://localhost:8000
```

Interactive OpenAPI documentation:

```text
http://localhost:8000/docs
```

## Startup

Run:

```bat
start_api.bat
```

On startup, the API attempts to load:

- The ChromaDB vector collection.
- The embedding model (`EMBEDDING_MODEL`, e.g. Qwen3-Embedding or BGE).
- The BM25 sparse index.
- The configured reranker (local CrossEncoder, generative Qwen reranker, or cloud when enabled).

If the database has not been built, readiness endpoints will report a degraded state and retrieval endpoints will return `503`.

## GET /api/health

Returns basic service and knowledge-base readiness.

Example response:

```json
{
  "status": "ok",
  "db_ready": true,
  "chunk_count": 162,
  "embedding_model": "Qwen/Qwen3-Embedding-0.6B",
  "db_path": "C:\\path\\to\\RFP-master\\vector_db",
  "version": "1.0.0"
}
```

Status values:

- `ok`: vector store is loaded.
- `degraded`: API process is running, but the vector store is not loaded.

## GET /api/status

Returns detailed knowledge-base status, including indexed source files.

Example response:

```json
{
  "ready": true,
  "chunk_count": 162,
  "source_files": ["Enterprise_RFP_Technical_Master.xlsx"],
  "document_count": 1,
  "embedding_model": "Qwen/Qwen3-Embedding-0.6B",
  "db_path": "C:\\path\\to\\RFP-master\\vector_db",
  "message": "Knowledge base is ready."
}
```

## POST /api/search

Searches the knowledge base for a single query.

The server performs query variants, hybrid dense/sparse retrieval, reciprocal rank fusion, a bounded candidate pool (`max_results × RERANK_POOL_MULTIPLIER`), and single-stage reranking on that pool. See `docs/ARCHITECTURE.md`.

Request:

```json
{
  "query": "Data residency in the EU",
  "max_results": 5,
  "query_variants": []
}
```

Response:

```json
{
  "query": "Data residency in the EU",
  "results": [
    {
      "document": "[Source: Enterprise_RFP_Technical_Master.xlsx]\\n...",
      "source": "Enterprise_RFP_Technical_Master.xlsx",
      "doc_type": "XLSX",
      "page": 1,
      "vector_score": 0.0328,
      "rerank_score": 0.9214
    }
  ],
  "total_found": 1,
  "answer": null,
  "llm_provider": null,
  "llm_model": null
}
```

Notes:

- `vector_score` is the post-RRF fusion retrieval score, not a raw cosine similarity.
- `rerank_score` is sigmoid-normalised to `[0, 1]`. Values above `0.5` indicate relevance; higher is better.
- This endpoint does not generate final prose answers.

## POST /api/rfp/fill

Searches the knowledge base for each question in a supplied list.

Use this endpoint when questions have already been extracted from an RFP document by the client, user, or an external LLM.

Request:

```json
{
  "questions": [
    "What is your data security policy?",
    "Does the platform support ISO-27001?"
  ],
  "max_results_per_question": 5
}
```

Response:

```json
{
  "total_questions": 2,
  "answered": 2,
  "needs_review": 0,
  "results": [
    {
      "question": "What is your data security policy?",
      "top_source": "Enterprise_RFP_Technical_Master.xlsx",
      "top_confidence": 0.9214,
      "compiled_context": "<rfp_reference_materials>...</rfp_reference_materials>",
      "answer": null
    }
  ]
}
```

Notes:

- `compiled_context` is ready to pass to an LLM prompt.
- `answer` is currently always `null`; answer synthesis is intentionally left to the caller.
- `needs_review` is based on reranker confidence. Questions with a top rerank score below `0.5` are flagged.

## POST /api/rfp/upload

Uploads an RFP file and returns parsed text.

This endpoint does not extract questions and does not search the knowledge base. It gives the caller normalized text so the caller can extract questions and then call `POST /api/rfp/fill`.

Accepted file types:

```text
.pdf, .docx, .doc, .xlsx, .xls, .pptx, .ppt, .txt, .csv, .md
```

Response:

```json
{
  "filename": "Client_RFP.xlsx",
  "parsed_text": "...",
  "char_count": 12000,
  "instructions": "Pass 'parsed_text' to your LLM to extract questions, then call POST /api/rfp/fill with the question list."
}
```

## POST /api/providers/models

Fetches model names from a local or remote LLM provider endpoint.

Request:

```json
{
  "base_url": "http://localhost:11434/v1",
  "api_key": ""
}
```

Response:

```json
{
  "base_url": "http://localhost:11434/v1",
  "detected_type": "ollama",
  "models": ["llama3.1:8b"],
  "reachable": true,
  "error": null
}
```

Supported provider detection includes Ollama, LM Studio, OpenAI, Anthropic, Groq, Gemini, and generic OpenAI-compatible servers.

## Error Behavior

Common responses:

- `503`: knowledge base is not loaded. Run `ingest.bat`, then restart the API.
- `415`: unsupported upload file type.
- `422`: uploaded file could not be parsed or produced no text.

## Logging

API logs use the centralized logger in `core/logger.py`.

- Console output goes to stderr.
- Persistent logs go to `logs/app.log`.
- There is no separate API-specific log file.
