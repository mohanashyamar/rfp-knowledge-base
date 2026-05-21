"""
api/routes/rfp.py
-----------------
POST /api/rfp/fill (JSON) - search chunks for a list of pre-extracted questions
POST /api/rfp/upload      - upload an RFP file and return parsed text

Both endpoints return retrieval or parsing results.
Answer synthesis is left to the caller's LLM of choice.
"""

from core.logger import log
import asyncio
import os
import tempfile
import time
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, UploadFile, File
from markitdown import MarkItDown

from core import vectorstore
from core.formatters import compile_xml_context
from core.retrieval import execute_retrieval
from api.models import (
    RFPFillRequest, RFPFillResponse, QuestionAnswer, ChunkResult,
)

router = APIRouter(prefix="/api/rfp", tags=["rfp"])
_md = MarkItDown()

# Cross-encoder scores are sigmoid-normalized to [0, 1].
# 0.5 is the relevance boundary (equivalent to raw logit = 0).
CONFIDENCE_THRESHOLD = 0.5


async def _write_upload_temp(suffix: str, content: bytes) -> str:
    def _write() -> str:
        fd, path = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        Path(path).write_bytes(content)
        return path

    return await asyncio.to_thread(_write)


async def _remove_upload_temp(path: str) -> None:
    await asyncio.to_thread(Path(path).unlink, missing_ok=True)


def _results_to_chunks(ranked: list) -> list[ChunkResult]:
    return [
        ChunkResult(
            document=r.document,
            source=r.source,
            doc_type=r.doc_type,
            page=r.page,
            vector_score=r.vector_score,
            rerank_score=r.rerank_score,
            chunk_id=r.chunk_id,
        )
        for r in ranked
    ]


@router.post(
    "/fill",
    response_model=RFPFillResponse,
    summary="Fill RFP from question list",
    responses={
        503: {"description": "Knowledge base not ready"},
    },
)
async def fill_from_questions(req: RFPFillRequest):
    """
    Given a list of RFP questions, search the knowledge base for
    relevant passages for each one.

    Returns ranked chunks per question. The caller's LLM synthesizes answers.
    """
    if not vectorstore.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Knowledge base not ready. Run ingest.bat first.",
        )

    t_start = time.perf_counter()

    # Check if collection has any documents
    if vectorstore.status().chunk_count == 0:
        # Return empty results for all questions
        qa_list = [
            QuestionAnswer(question=question)
            for question in req.questions
        ]
        return RFPFillResponse(
            status="empty_kb",
            message="Knowledge base is ready but empty.",
            total_questions=len(req.questions),
            answered=0,
            needs_review=len(req.questions),
            results=qa_list,
            metadata={"question_count": len(req.questions)},
        )
    log.info(f"RFP FILL | {len(req.questions)} questions")

    qa_list: list[QuestionAnswer] = []
    answered_cnt = 0
    review_cnt = 0
    status_totals = {"ok": 0, "no_match": 0, "retrieval_error": 0}

    for question in req.questions:
        outcome = execute_retrieval(query=question, max_results=req.max_results_per_question)
        ranked = outcome.results
        chunks = _results_to_chunks(ranked)
        top_score = ranked[0].rerank_score if ranked else 0.0
        top_source = ranked[0].source if ranked else None
        needs_review = (outcome.status != "ok") or (top_score < CONFIDENCE_THRESHOLD)
        if outcome.status in status_totals:
            status_totals[outcome.status] += 1

        if needs_review:
            review_cnt += 1
        else:
            answered_cnt += 1

        qa_list.append(QuestionAnswer(
            question=question,
            top_source=top_source,
            top_confidence=round(top_score, 4),
            status=outcome.status,
            compiled_context=compile_xml_context(chunks),
        ))

    elapsed = time.perf_counter() - t_start
    log.info(
        "RFP FILL done | "
        f"{answered_cnt} answered | {review_cnt} needs review | {elapsed:.2f}s"
    )

    return RFPFillResponse(
        status="ok" if answered_cnt > 0 else "no_match",
        message="RFP fill completed.",
        total_questions=len(req.questions),
        answered=answered_cnt,
        needs_review=review_cnt,
        results=qa_list,
        metadata={
            "question_count": len(req.questions),
            "answered_count": answered_cnt,
            "needs_review_count": review_cnt,
            "status_totals": status_totals,
            "elapsed_ms": round(elapsed * 1000, 2),
        },
    )


@router.post(
    "/upload",
    summary="Upload RFP file and return parsed text",
    responses={
        415: {"description": "Unsupported file type"},
        422: {"description": "Parse failed or no text extracted"},
        503: {"description": "Knowledge base not ready"},
    },
)
async def upload_and_fill(
    file: Annotated[
        UploadFile,
        File(..., description="RFP document: PDF, DOCX, XLSX, PPTX, TXT"),
    ],
    max_results_per_question: int = 5,
):
    """
    Upload an RFP file. The server parses the document with MarkItDown and
    returns the extracted text.

    Full question extraction requires an LLM. Pass the returned text to the
    caller's LLM, extract questions there, then call POST /api/rfp/fill.
    """
    if not vectorstore.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Knowledge base not ready. Run ingest.bat first.",
        )

    allowed = {
        ".pdf", ".docx", ".doc", ".xlsx", ".xls",
        ".pptx", ".ppt", ".txt", ".csv", ".md",
    }
    suffix = Path(file.filename).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type: {suffix}. Allowed: {', '.join(sorted(allowed))}",
        )

    log.info(f"RFP UPLOAD | file='{file.filename}'")

    tmp_path = await _write_upload_temp(suffix, await file.read())
    try:
        result = _md.convert(tmp_path)
        text = (result.text_content or "").strip()
    except Exception as e:
        log.error(f"RFP UPLOAD parse error: {e}")
        raise HTTPException(status_code=422, detail=f"Failed to parse file: {e}")
    finally:
        await _remove_upload_temp(tmp_path)

    if not text:
        raise HTTPException(status_code=422, detail="No text could be extracted from the file.")

    log.info(f"RFP UPLOAD | parsed {len(text)} chars from '{file.filename}'")

    return {
        "filename": file.filename,
        "parsed_text": text,
        "char_count": len(text),
        "instructions": (
            "Pass 'parsed_text' to your LLM to extract questions, "
            "then call POST /api/rfp/fill with the question list."
        ),
    }
