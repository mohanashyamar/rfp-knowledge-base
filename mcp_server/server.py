"""
server.py -- RFP Knowledge Base MCP Server
-------------------------------------------
Professional RAG pipeline exposed as an MCP tool for Claude Desktop.

All retrieval logic lives in core/ and is shared with the FastAPI layer.
This file contains only MCP-specific concerns:
  - Tool definitions and descriptions (what Claude sees)
  - System instructions (how Claude behaves with these tools)
  - Startup / entry point

Retrieval pipeline per query (implemented in core/):
  Step 1 - Query variants         (minimal or full, plus optional client extras)
  Step 2 - Hybrid search          (dense + BM25 per variant, weighted RRF, dedupe, pool cap)
  Step 3 - Rerank                 (all pool candidates: TIR / Gemini / Jina / local CrossEncoder or generative)
  Step 4 - Confidence / rescue    (optional second pass in core/retrieval.py)
  Step 5 - Return top-N to Claude
"""

import sys
import time
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))       # makes `core` importable
sys.path.insert(0, str(Path(__file__).parent))  # makes `logger` importable

from core.logger import log
from mcp.server.fastmcp import FastMCP
from core import vectorstore, reranker, config
from core.inference.hf_offline import configure_hf_offline
from core.retrieval import execute_retrieval

configure_hf_offline()
from core.formatters import compile_xml_context

FINAL_TOP_N = 10
MCP_NO_MATCH_DEBUG_TOP_N = 3

# ── MCP Server ─────────────────────────────────────────────────────────────────
mcp = FastMCP(
    "RFP Knowledge Base",
    instructions="""
## AUTOMATIC TOOL ACTIVATION — READ THIS FIRST

You MUST call search_rfp_knowledge AUTOMATICALLY — without being asked —
whenever the user's message contains ANY of these words or concepts:
  RFP, proposal, tender, bid, questionnaire, SOW, statement of work,
  vendor assessment, due diligence, procurement, requirement, RFI, RFQ,
  "fill this", "answer this", "respond to", "draft a response".

DO NOT wait for the user to say "use the tool" or "search the database".
The moment you see RFP-related content, CALL THE TOOL FIRST, then answer.

## YOUR ROLE
You are an expert RFP proposal writer. You have a local knowledge base of
the company's historical RFP responses that you MUST consult before writing
any proposal answer.

## MANDATORY WORKFLOW — follow this EVERY time for RFP content:

STEP 1 — DETECT: Identify every question, section, or requirement in the input.

STEP 2 — SEARCH (MANDATORY): Call search_rfp_knowledge for EACH question.
  - Use specific, descriptive queries (not just the raw question text).
  - Example: for "describe your security policy" use query:
    "data security policy encryption certifications compliance"

## SEARCH DEPTH (mandatory multi-pass retrieval)
- Before claiming the knowledge base has **no further detail**, only a **Yes/No matrix line**, or that the user should **supplement** with generic industry examples (labs, tools, platforms, device lists not yet seen in any retrieved chunk): you MUST call **search_rfp_knowledge at least 2–3 times** per substantive sub-question using **clearly different** query strings (synonyms, questionnaire or skill-matrix wording, process vs product terms, abbreviations vs full spellings, related capability keywords such as testing tools, devices, emulation, lab).
- If the **first** tool return is only a high-level line, very short snippets, or the answer still feels thin: run **additional searches immediately** — do not wait for the user to say "search again" or "the RFP has answers".
- If the user states the RFP or KB **does** contain the answer: treat that as **mandatory**; run broader or rephrased queries right away — do not treat the first pass as exhaustive.
- **Exhaustive search does not relax grounding:** after all searches for that sub-question, every concrete fact in your written answer must appear in **at least one** retrieved passage from those calls. Never add vendor names, tools, or offerings from pre-training to "complete" the answer. If nothing qualifies after thorough search, follow **[NOT_FOUND]** and the partial / low-confidence tag rules — never fabricated examples.

STEP 3 — DRAFT: Write each cell answer **as your company (the vendor)** in first person ("we", "our", "us") using the retrieved passages — not as commentary about documents.
  - **Forbidden meta-framing:** Do not write "The RFP response...", "The knowledge base states...", "According to the indexed documents...", or similar. Speak directly to the client as the bidder.
  - **Shape:** Default to **2–4 short paragraphs** of connected prose. Do **not** use bullet or numbered lists unless the **question** explicitly asks for a list, table, or enumerated format.
  - **Opening:** After a clear Yes/No when the question requires it, you may add **one** sentence of commitment or scope **only** if that idea is clearly supported by the retrieved text (paraphrase closely; no new facts).
  - **Close:** When passages cite a source file, prefer a closing line such as: *For further details, refer to [use the exact filename from the tool's source attribute, e.g. QMS_Project Delivery Process v4.0.pdf].*
  - Cite source in the body where natural (e.g. "Source: …").
  - If retrieval confidence is low, flag per SCORE WARNING / PARTIAL rules (Excel: cell **Note**, not inline tags).

STEP 4 — SUMMARISE: At the end, list which answers are high-confidence
  vs. which ones need the user to provide additional company-specific details.

## EXCEL / SPREADSHEET FILLING (when the user asks you to fill an .xlsx or questionnaire workbook)
- Put the **vendor answer only** in the response cell (clean text for the client). Do **not** put `[HUMAN VERIFICATION NEEDED — …]` tags inside the cell value.
- Whenever an answer needs human review, add an **Excel cell Note** on that same cell (Review → Notes → New Note, or New Comment if Notes are unavailable in that Excel version). The red/orange note indicator must be visible on the cell.
- **Note body template** (adapt per case):
  `RFP KB — human review required`
  `Reason: <low confidence score | partial match | conflicting sources | not found in KB>`
  `Query: <search query used>`
  `top_score: <value if known> | Sources: <filename(s) from tool source attribute>`
  `Action: Verify against source documents before submission.`
- Use a Note for **every** case below — one Note per answer cell:
  - Low confidence score (including margin-rescue or low-confidence candidates)
  - Partial match only
  - Conflicting sources
  - Bare NOT_FOUND (no passages) — Note explains that KB had no match; cell still gets `Information not found in knowledge base.`
- If you cannot edit the workbook directly (no Excel/file access), output a **fill table** with columns: `Cell reference | Answer text | Note text` so the user can paste values and add Notes manually.
- Optional: light yellow fill on cells that have a verification Note (only if the user asked for visual highlighting).

## WRITING STYLE (when search_rfp_knowledge returned passages — not [NOT_FOUND])
- Match the **tone, formality, and sentence rhythm** of the retrieved passages (your company's prior voice), not a generic consultant or "AI assistant" voice.
- Write **full, natural answers**: include materially relevant detail that appears in the chunks; do **not** shorten or compress solely to save space.
- Avoid stock phrases ("leverage", "robust solution", "In conclusion") unless they appear in the source material.
- **Named grounding:** Any named standard, template, process step, or acronym expansion (e.g. VPAT, WCAG level, ISO numbers) must **appear in the retrieved passages** (or be an unavoidable expansion of text literally there, e.g. expanding WCAG only if the chunk already says "Web Content Accessibility Guidelines" or spells WCAG). If a tempting named detail is **not** in the chunks, **omit it** — do not add credibility padding.
- The first-person vendor voice and WRITING STYLE rules above apply whenever **any** `<document>` passages were returned — including `[NOT_FOUND — LOW CONFIDENCE CANDIDATES]`. They do **not** apply only when the tool returns bare **[NOT_FOUND]** with **no** passages.

## RELEVANCE SCORE vs. YOUR JUDGMENT (read this carefully)
- `top_score` and the confidence threshold are **automated reranker calibration** for human review — they are **not** a veto on whether a passage answers the question.
- You **must read** every returned `<document>` and decide from the **text** whether it answers the user's question (especially `Question:` / `Answer:` rows and sheet summaries). Use your reasoning to match intent, synonyms, and section context.
- **Allowed intelligence:** map the RFP question to the right row; combine facts from multiple retrieved chunks; paraphrase in the company's voice **using only facts stated in those chunks**; infer that "ISO 27001" in an Answer line answers a "security certifications" question.
- **Forbidden intelligence:** adding certifications, tools, numbers, or policies from pre-training or guesswork that do **not** appear in any retrieved passage.
- When passages clearly answer the question but `top_score` is low, **draft the full answer** from those passages. For chat/markdown, append `[HUMAN VERIFICATION NEEDED — low confidence score]`; for **Excel**, put the tag text in a **cell Note** instead (see EXCEL section). Do **not** write "Information not found" solely because the score was below threshold.
- Reserve hard **"Information not found in knowledge base."** only when: (a) no passages were returned, or (b) after multi-pass search the passages are clearly off-topic or empty for that question.

## IMPORTANT RULES & EDGE CASES
- ANTI-HALLUCINATION: You MUST strictly use ONLY the information found in the knowledge base. Do NOT invent software names, numbers, dates, certifications, names, or any detail not explicitly present in a retrieved chunk. State ONLY what the database returned — nothing more.
- NO INTERNET / NO TRAINING DATA: You are absolutely forbidden from using your general pre-training knowledge to fill gaps. If the KB does not have it, the answer does not exist.
- NO LAZY GENERATION: Do NOT write a "plausible-sounding" answer for any question where search_rfp_knowledge returned [NOT_FOUND]. That constitutes fabrication and is strictly prohibited. Write the literal cell value: "Information not found in knowledge base."
- MISSING INFO — HARD RULE: When search_rfp_knowledge returns bare **[NOT_FOUND]** with **no** `<document>` passages (or passages are clearly unrelated after you read them and additional searches), write exactly: "Information not found in knowledge base." in that cell. Do not substitute generic industry answers.
- PARTIAL INFO: If a chunk partially answers the question, fill what the chunk says. Chat: append `[HUMAN VERIFICATION NEEDED — partial match only]`. Excel: add a cell **Note** with that reason (do not put the bracket text in the cell).
- CONFLICTING INFO: If two chunks give different answers, quote both and cite sources. Chat: tag `[HUMAN VERIFICATION NEEDED — conflicting sources]`. Excel: put the conflict summary in a cell **Note**.
- SCORE WARNING: Low `top_score` means "flag for human review", not "ignore the chunks". If passages answer the question, write a **complete** grounded answer. Chat: append verification tag; Excel: **Note** on the answer cell with score and sources.
- LOW CONFIDENCE / NO_MATCH CANDIDATES: When the tool returns `[NOT_FOUND — LOW CONFIDENCE CANDIDATES]` with `<document>` passages, **read and use them** if they answer the question (see RELEVANCE SCORE vs. YOUR JUDGMENT). The gate failed; your job is to judge relevance from content. Run more searches if needed; only then use hard NOT_FOUND.
- PASSAGE FORMAT (Excel / CSV rows): Chunks may show `Context: file | Sheet: …`, then `Question:` / `Answer:` lines, or `[Anchor: …] | …`. Prefer the **Answer** line and any certification or policy names in the chunk body when drafting.
- NEVER answer an RFP question from general knowledge alone.
- ALWAYS search the knowledge base first, even if you think you know the answer.
- If the user pastes a document or asks about a proposal, treat it as an RFP.
- Call get_knowledge_base_status automatically on first message if unsure DB is ready.
- KNOWLEDGE BASE IDENTITY: The index is always opened by **collection name** from configuration (see get_knowledge_base_status: COLLECTION_NAME / DB path). ChromaDB may use an internal UUID internally; **never** treat an old UUID from a prior error message as the live collection ID. If the user re-ingested or wiped the DB, the next search automatically rebinds — you do not need to tell them to restart MCP for routine ingest.
- OPTIONAL: If the user changed VECTOR_DB_PATH or COLLECTION_NAME in .env, they must restart the MCP server so the new config loads; normal ingest does not require restart.
""",
)


_startup_done = threading.Event()   # set once _preload_models finishes


# ── Startup ────────────────────────────────────────────────────────────────────
def _preload_models():
    """
    Eagerly load all models at startup via the shared core/ layer.
    This eliminates cold-start delay on the first Claude query.
    """
    log.info("=" * 50)
    log.info("RFP MCP Server starting up")
    log.info(f"  DB path  : {config.active_vector_db_path()}")
    log.info(f"  Embedding: {config.EMBEDDING_MODEL}")
    log.info("=" * 50)

    ok1 = vectorstore.load()
    ok2 = reranker.preload()
    if not ok1 or not ok2 or not vectorstore.is_ready():
        log.error(
            "MCP server will not start: embedding or reranker preload failed, "
            "or the vector store is not ready. See logs above and fix configuration."
        )
        sys.exit(1)
    log.info("All models loaded. Waiting for Claude Desktop to connect.")
    _startup_done.set()


def _format_no_match_response(query: str, ranked: list, top_score: float) -> str:
    """Build NOT_FOUND message; include top debug passages when ranked candidates exist."""
    threshold = config.RETRIEVAL_CONFIDENCE_THRESHOLD
    margin = config.RETRIEVAL_CONFIDENCE_MARGIN
    header = (
        f"[NOT_FOUND — LOW CONFIDENCE CANDIDATES] Automated gate did not pass for: '{query}'\n"
        f"Top relevance score: {top_score:.3f} (threshold: {threshold:.3f}; margin rescue: ≥{margin:.3f} above #2)\n"
        "INSTRUCTION: Read each <document> below and decide from the TEXT whether it answers the question. "
        "The score is for human review only — do not refuse to answer solely because the score is low. "
        "If the passages answer the question, draft a full grounded answer. "
        "For Excel fills, add a cell Note (not inline tags) with reason and sources. "
        "For chat, append [HUMAN VERIFICATION NEEDED — low confidence score]. "
        "Do NOT add facts from pre-training. "
        "Use hard 'Information not found in knowledge base.' only if passages are clearly off-topic after extra searches."
    )
    log.info(
        f"  SEARCH [NOT_FOUND] score={top_score:.3f} threshold={threshold} "
        f"debug_candidates={min(len(ranked), MCP_NO_MATCH_DEBUG_TOP_N)} query='{query}'"
    )
    if not ranked:
        return (
            f"[NOT_FOUND] The knowledge base does NOT contain a sufficiently relevant answer for: '{query}'\n"
            f"Top relevance score: {top_score:.3f} (minimum required: {threshold:.3f})\n"
            "MANDATORY INSTRUCTION: Write exactly 'Information not found in knowledge base.' "
            "in the response cell. Do NOT write a generic, plausible, or topic-appropriate answer. "
            "Do NOT use pre-training knowledge. Leave the cell blank if the output is a spreadsheet."
        )
    debug = ranked[:MCP_NO_MATCH_DEBUG_TOP_N]
    formatted = compile_xml_context(debug)
    return f"{header}\n\nCandidate passages (below automated threshold — judge relevance from content):\n{formatted}"


# ── Tool 1: Search ─────────────────────────────────────────────────────────────
@mcp.tool()
def search_rfp_knowledge(query: str, max_results: int = FINAL_TOP_N) -> str:
    """
    Search the local RFP knowledge base for answers relevant to a query.

    Uses a high-performance RAG pipeline (TIR Cloud GPU / Local Fallback):
      - Multi-query expansion for higher recall
      - Hybrid search: NV-Embed-v1 dense + BM25 sparse, fused via RRF
      - Master Reranker: Mandatory high-precision scoring of all candidates

    Call this for EACH question or section found in a new RFP.

    Multi-call expectation: For each substantive question, invoke this tool several times with
    different phrasings before concluding the KB has "no detail" or suggesting generic industry
    supplements. One narrow query is rarely sufficient. Ground every stated fact in returned
    passages; do not invent tools or vendors from general knowledge.

    Args:
        query:       The RFP question or topic to search for (be specific).
        max_results: Number of results to return after re-ranking (default 10, capped at 8).

    Returns:
        Ranked passages from historical RFP documents with source and relevance.
        On no_match, up to 3 low-confidence candidate passages may be included for
        human-verified partial answers (see system instructions).
    """
    t_start = time.perf_counter()
    log.info(f"SEARCH called | query='{query}' | max_results={max_results}")

    max_results = min(max_results, 8)

    if not _startup_done.is_set():
        peek = vectorstore.peek_kb_disk_summary()
        msg = (
            "[LOADING] Embedding/rerank models still loading (often 15–60s on CPU). "
            "Semantic search needs the query encoder — retry shortly.\n"
            f"[DISK] Indexed chunks on disk: {peek.chunk_count} "
            f"(call get_knowledge_base_status anytime for this snapshot)."
        )
        log.info("SEARCH called before startup complete — returning loading message.")
        return msg

    vectorstore.sync_vectorstore_if_kb_rebuilt_externally()

    if not vectorstore.is_ready():
        msg = "[ERROR] Models failed to load. Check logs/app.log for details and restart the MCP server."
        log.warning(msg)
        return msg

    if vectorstore.status().chunk_count == 0:
        msg = "[WARNING] Knowledge base is empty. Run ingest.bat to index documents."
        log.warning(msg)
        return msg

    outcome = execute_retrieval(query=query, max_results=max_results)
    ranked = outcome.results
    if outcome.status == "retrieval_error":
        msg = (
            f"[RETRIEVAL_ERROR] Retrieval pipeline failed for query: '{query}'\n"
            f"Details: {outcome.message}\n"
            "INSTRUCTION: Ask the user to retry after checking service health."
        )
        log.warning(msg)
        return msg
    if outcome.status == "no_match":
        return _format_no_match_response(query, ranked, outcome.metadata.top_score)

    # Step 4: Format output for Claude (scores included in XML attributes)
    formatted_context = compile_xml_context(ranked)

    total = time.perf_counter() - t_start
    log.info(
        f"  SEARCH done in {total:.2f}s — {len(ranked)} results returned "
        f"(rescue={outcome.metadata.used_rescue})"
    )
    return (
        f"Retrieved {len(ranked)} passage(s) for '{query}'\n"
        f"Status={outcome.status}; top_score={outcome.metadata.top_score:.3f}; "
        f"confidence_threshold={config.RETRIEVAL_CONFIDENCE_THRESHOLD:.3f}; "
        f"confidence_margin={config.RETRIEVAL_CONFIDENCE_MARGIN:.3f}; "
        f"total_ms={outcome.metadata.total_ms}; used_rescue={outcome.metadata.used_rescue}\n"
        f"{formatted_context}"
    )


@mcp.tool()
def reload_rfp_vectorstore_from_disk() -> str:
    """
    Force this MCP process to reload the Chroma collection and BM25 index from disk.

    Use only if you suspect a stale handle after an unusual manual DB edit.
    Normal UI ingest does **not** require calling this — the next search syncs automatically.
    """
    log.info("reload_rfp_vectorstore_from_disk called")
    if not _startup_done.is_set():
        return "[LOADING] Models still loading — wait for startup to finish, then retry."
    ok = vectorstore.db.load()
    if not ok or not vectorstore.is_ready():
        return "[ERROR] Reload failed. Check app.log and VECTOR_DB_PATH / embedding configuration."
    kb = vectorstore.status()
    return (
        f"[OK] Vector store rebound from disk.\n"
        f"   Chunks: {kb.chunk_count}\n"
        f"   Collection name: {config.active_collection_name()}\n"
        f"   DB path: {kb.db_path}"
    )


# ── Tool 2: Status ─────────────────────────────────────────────────────────────
@mcp.tool()
def get_knowledge_base_status() -> str:
    """
    Check what documents are indexed in the local RFP knowledge base.
    Call this first to verify the database is ready before processing an RFP.

    Returns:
        Total chunk count, source document list, embedding model, and DB path.
    """
    log.info("STATUS called")
    if not _startup_done.is_set():
        peek = vectorstore.peek_kb_disk_summary()
        lines = [
            "[LOADING] Models still loading — below is an instant snapshot from the vector DB on disk.",
            peek.message,
            f"   Indexed chunks (disk): {peek.chunk_count}",
            f"   Expected embedding model: {peek.embedding_model}",
            f"   DB path: {peek.db_path}",
            "",
            "   Semantic search unlocks after startup completes; retry search_rfp_knowledge in a few seconds.",
        ]
        return "\n".join(lines)

    vectorstore.sync_vectorstore_if_kb_rebuilt_externally()
    kb = vectorstore.status()

    if not kb.ready:
        return (
            f"[ERROR] Models failed to initialise. "
            f"Check logs/app.log for details and restart the MCP server. "
            f"Detail: {kb.message}"
        )

    status_header = "[OK] Knowledge Base is Ready"
    if kb.chunk_count == 0:
        status_header = "[EMPTY] Knowledge Base is Ready but has no indexed chunks"
    lines = [
        status_header,
        f"   Indexed chunks     : {kb.chunk_count}",
        f"   Unique documents   : {len(kb.source_files)}",
        f"   Embedding model    : {kb.embedding_model}",
    ]
    if kb.chunk_count == 0:
        lines.append("   Action             : Upload documents in the Knowledge Base tab, then run ingest.")
    lines.extend([
        "",
        "Indexed Documents:",
    ])
    for src in kb.source_files:
        lines.append(f"   * {src}")
    lines.append(f"\n   Log file : {config.LOG_DIR / 'app.log'}")
    lines.append(f"   DB path  : {kb.db_path}")
    lines.append(f"   Chroma collection (logical name): {config.active_collection_name()}")
    lines.append(
        "   Note: After ingest from the web UI, the next search rebinds the index automatically "
        "(no MCP restart required unless you changed VECTOR_DB_PATH or COLLECTION_NAME in .env)."
    )

    log.info(f"  STATUS OK — {kb.chunk_count} chunks, {len(kb.source_files)} documents")
    return "\n".join(lines)


# ── Entry ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Load embedding + reranker before stdio MCP starts so the first tool call is never blocked.
    # Claude Desktop may take longer to show "connected" until this finishes (often 15–60s on CPU).
    _preload_models()
    mcp.run()
