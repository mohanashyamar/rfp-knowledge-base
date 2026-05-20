"""
core/reranker.py
----------------
Single-stage reranking. Hard-separated stacks (see core/inference/cloud_gate.py):

  Local (CLOUD_INFERENCE_ENABLED=false): CrossEncoder or Qwen3 generative rerank only.
  Cloud (CLOUD_INFERENCE_ENABLED=true): TIR / Gemini / Jina only — no local fallback.
"""

from __future__ import annotations

import time
import threading
from core.logger import log
from core import config
from core.inference.hf_offline import hf_model_kwargs, is_hf_offline, offline_load_error_hint


# ── Local-stack singletons (cloud-off only) ───────────────────────────────────

_model                  = None   # transformers AutoModelForCausalLM
_tokenizer              = None   # transformers AutoTokenizer
_yes_token_id           = None
_no_token_id            = None
_heavy_reranker_failed  = False
_ce_model               = None   # sentence_transformers.CrossEncoder
_ce_failed              = False
_local_rerank_semaphore = threading.Semaphore(config.RERANKER_MAX_CONCURRENT)


def _detect_local_rerank_backend() -> str:
    """cross_encoder vs qwen_generative for local reranking."""
    explicit = getattr(config, "LOCAL_RERANKER_BACKEND", "auto").strip().lower()
    if explicit == "cross_encoder":
        return "cross_encoder"
    if explicit == "qwen_generative":
        return "qwen_generative"
    model_lower = (config.RERANKER_MODEL or "").lower()
    if "bge-reranker" in model_lower or "cross-encoder" in model_lower or "bce-reranker" in model_lower:
        return "cross_encoder"
    return "qwen_generative"


# ── Qwen3 prompt template (used by local fallback only) ──────────────────────

_PREFIX = "<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct provided. Note only output a single token 'yes' or 'no'.<|im_end|>\n<|im_start|>user\n"
_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def _format_pair(instruction: str, query: str, document: str) -> str:
    return (
        f"{_PREFIX}"
        f"<Instruct>: {instruction}\n"
        f"<Query>: {query}\n"
        f"<Document>: {document}"
        f"{_SUFFIX}"
    )


# ── Local fallback: Qwen3-Reranker ───────────────────────────────────────────

def _preload_local_qwen_reranker() -> bool:
    global _model, _tokenizer, _yes_token_id, _no_token_id, _heavy_reranker_failed
    if config.TIR_ENABLED and config.TIR_RERANKER_URL and config.TIR_API_KEY:
        log.info("[reranker] TIR Cloud endpoint configured — skipping local reranker preload.")
        return True

    try:
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM

        t0 = time.perf_counter()

        load_kwargs = {
            "trust_remote_code": True,
            "device_map": config.RERANKER_DEVICE_MAP,
        }

        if config.RERANKER_LOAD_IN_4BIT or config.RERANKER_LOAD_IN_8BIT:
            try:
                from transformers import BitsAndBytesConfig
                quant_cfg = BitsAndBytesConfig(
                    load_in_4bit=config.RERANKER_LOAD_IN_4BIT,
                    load_in_8bit=config.RERANKER_LOAD_IN_8BIT,
                    bnb_4bit_quant_type=config.RERANKER_QUANT_TYPE,
                )
                load_kwargs["quantization_config"] = quant_cfg
                mode = "4-bit" if config.RERANKER_LOAD_IN_4BIT else "8-bit"
                log.info(f"[reranker] Loading local reranker: {config.RERANKER_MODEL} ({mode})")
            except Exception as quant_error:
                load_kwargs["torch_dtype"] = torch.float16
                log.warning(
                    f"[reranker] Quantized load requested but unavailable ({quant_error}). "
                    "Falling back to fp16."
                )
                log.info(f"[reranker] Loading local reranker: {config.RERANKER_MODEL} (fp16 fallback)")
        else:
            load_kwargs["dtype"] = torch.float16
            log.info(f"[reranker] Loading local reranker: {config.RERANKER_MODEL} (fp16)")

        _tokenizer = AutoTokenizer.from_pretrained(
            config.RERANKER_MODEL,
            trust_remote_code=True,
            padding_side="left",
            local_files_only=is_hf_offline(),
        )
        _model = AutoModelForCausalLM.from_pretrained(
            config.RERANKER_MODEL,
            local_files_only=is_hf_offline(),
            **load_kwargs,
        )
        _model.eval()

        _yes_token_id = _tokenizer.convert_tokens_to_ids("yes")
        _no_token_id  = _tokenizer.convert_tokens_to_ids("no")

        _heavy_reranker_failed = False
        log.info(f"[reranker] Local reranker ready in {time.perf_counter()-t0:.1f}s")
        return True
    except Exception as e:
        _heavy_reranker_failed = True
        if is_hf_offline():
            log.error(f"[reranker] {offline_load_error_hint(config.RERANKER_MODEL)}")
        log.error(f"[reranker] Local reranker load failed: {e}")
        return False


def _preload_cross_encoder_reranker() -> bool:
    global _ce_model, _ce_failed
    try:
        from sentence_transformers import CrossEncoder

        t0 = time.perf_counter()
        log.info(f"[reranker] Loading CrossEncoder reranker: {config.RERANKER_MODEL}")
        _ce_model = CrossEncoder(
            config.RERANKER_MODEL,
            trust_remote_code=True,
            max_length=512,
            **hf_model_kwargs(),
        )
        _ce_failed = False
        log.info(f"[reranker] CrossEncoder reranker ready in {time.perf_counter()-t0:.1f}s")
        return True
    except Exception as exc:
        _ce_failed = True
        if is_hf_offline():
            log.error(f"[reranker] {offline_load_error_hint(config.RERANKER_MODEL)}")
        log.error(f"[reranker] CrossEncoder reranker load failed: {exc}")
        return False


def _get_local_model():
    global _model, _tokenizer, _heavy_reranker_failed
    if _heavy_reranker_failed:
        raise RuntimeError("Local reranker failed to load previously. Check logs.")
    if _model is None or _tokenizer is None:
        ok = _preload_local_qwen_reranker()
        if not ok or _model is None:
            raise RuntimeError("Local reranker failed to load. Check logs.")
    return _model, _tokenizer


def _local_rerank(
    query: str,
    results: list,
    top_n: int,
    instruction: str,
) -> list:
    """Local Qwen3-Reranker fallback: generative yes/no scoring."""
    import torch

    try:
        model, tokenizer = _get_local_model()
    except RuntimeError as e:
        log.warning(f"[reranker] Local reranker unavailable: {e}. Returning unranked results.")
        return results[:top_n]

    micro_batch_size = max(1, config.RERANKER_MICRO_BATCH_SIZE)
    scored_count = 0
    for batch_start in range(0, len(results), micro_batch_size):
        batch_results = results[batch_start: batch_start + micro_batch_size]
        prompts = [_format_pair(instruction, query, item.document) for item in batch_results]
        inputs = tokenizer(
            prompts,
            padding=True,
            truncation=True,
            max_length=8192,
            return_tensors="pt",
        )

        with torch.no_grad():
            logits = model(**inputs).logits[:, -1, :]

        yes_logits = logits[:, _yes_token_id]
        no_logits  = logits[:, _no_token_id]
        scores = torch.softmax(torch.stack([no_logits, yes_logits], dim=1), dim=1)[:, 1]

        for item, score in zip(batch_results, scores.tolist()):
            item.rerank_score = round(score, 4)
            scored_count += 1

    results.sort(key=lambda r: r.rerank_score, reverse=True)
    log.debug(
        f"[reranker] Local rerank scored {scored_count} candidates in "
        f"{(len(results) + micro_batch_size - 1) // micro_batch_size} batch(es)"
    )
    return results[:top_n]


def _passage_for_rerank(item) -> str:
    """Prefer compact rerank_text over full stored document for cross-encoder input."""
    passage = (getattr(item, "rerank_text", None) or "").strip()
    if passage:
        return passage[:1500]
    doc = item.document or ""
    return doc if len(doc) <= 1500 else doc[:1500]


def _sigmoid(value: float) -> float:
    """Numerically stable sigmoid: maps CrossEncoder logits to calibrated [0, 1] probabilities."""
    import math
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_v = math.exp(value)
    return exp_v / (1.0 + exp_v)


def _cross_encoder_local_rerank(
    query: str,
    results: list,
    top_n: int,
    instruction: str,
) -> list:
    """Score (query,document) pairs with a lightweight CrossEncoder (e.g. BAAI/bge-reranker-base).

    Raw CrossEncoder outputs are logits (unbounded floats). Sigmoid converts them to
    calibrated relevance probabilities so the confidence threshold in retrieval.py
    has meaningful semantics. Min-max normalization is intentionally avoided here
    because it always rescales the best candidate to 1.0 regardless of actual
    relevance, making the threshold check useless when no good answer exists.
    """
    global _ce_model

    if _ce_failed or (_ce_model is None and not _preload_cross_encoder_reranker()):
        log.warning("[reranker] CrossEncoder unavailable — returning truncated unranked results.")
        return results[:top_n]

    q = f"{instruction} {query}".strip()
    pairs: list[list[str]] = [[q, _passage_for_rerank(item)] for item in results]

    raw_scores = _ce_model.predict(pairs)
    scores_list = raw_scores.tolist() if hasattr(raw_scores, "tolist") else list(raw_scores)

    bias = float(getattr(config, "CROSS_ENCODER_LOGIT_BIAS", 0.25))
    for item, raw in zip(results, scores_list):
        raw_f = float(raw)
        item.raw_rerank_logit = round(raw_f, 4)
        item.rerank_score = round(_sigmoid(raw_f - bias), 4)

    results.sort(key=lambda item: item.rerank_score, reverse=True)
    log.debug(
        f"[reranker] CrossEncoder scores (bias={bias}): "
        f"top={results[0].rerank_score:.4f} raw_logit={scores_list[0]:.3f}"
    )
    return results[:top_n]


def _effective_local_rerank(
    query: str,
    results: list,
    top_n: int,
    instruction: str,
    rerank_query: str | None = None,
) -> list:
    scored_query = (rerank_query or query).strip() or query
    if _detect_local_rerank_backend() == "cross_encoder":
        return _cross_encoder_local_rerank(
            scored_query, results, top_n=top_n, instruction=instruction,
        )
    return _local_rerank(scored_query, results, top_n=top_n, instruction=instruction)


# ── Public API ────────────────────────────────────────────────────────────────

def preload() -> bool:
    """
    Pre-warm the reranker at startup.

    - TIR mode: no local weights to load; performs a connectivity check log only.
    - Local mode: loads Qwen3-Reranker weights into memory.

    Returns True when the system is ready to rerank.
    """
    from core.inference.cloud_gate import assert_cloud_retrieval_configured, is_cloud_inference_enabled
    if not is_cloud_inference_enabled():
        log.info("[reranker] Cloud inference disabled — loading local reranker.")
        if _detect_local_rerank_backend() == "cross_encoder":
            return _preload_cross_encoder_reranker()
        return _preload_local_qwen_reranker()
    assert_cloud_retrieval_configured()
    if config.RERANK_PROVIDER == "gemini" and config.GEMINI_API_KEY:
        log.info(
            f"[reranker] Gemini rerank configured — cloud-only. Model: {config.GEMINI_RERANK_MODEL}"
        )
        return True
    if config.RERANK_PROVIDER == "jina" and config.JINA_API_KEY:
        log.info(
            f"[reranker] Jina rerank configured — cloud-only. Model: {config.JINA_RERANK_MODEL}"
        )
        return True
    if config.TIR_ENABLED and config.TIR_RERANKER_URL and config.TIR_API_KEY:
        log.info(
            f"[reranker] TIR Cloud endpoint configured — cloud-only. Endpoint: {config.TIR_RERANKER_URL}"
        )
        return True
    raise RuntimeError(
        "Cloud inference is enabled but no rerank provider is configured. "
        "Set RERANK_PROVIDER to gemini or jina (with API keys), or enable TIR rerank."
    )


def rerank(
    query: str,
    results: list,
    top_n: int = 5,
    instruction: str = "Retrieve the most relevant passage for the given question.",
    rerank_query: str | None = None,
) -> list:
    """
    Single-stage mandatory reranking.

    All candidates from hybrid search are scored by the reranker model.
    No pre-filter is applied — every candidate is judged by the best available model.

    Returns top_n SearchResult objects sorted best-first, rerank_score filled in.
    Signature and return type are unchanged for API callers.
    """
    if not results:
        return []

    scored_query = (rerank_query or query).strip() or query

    from core.inference.cloud_gate import is_cloud_inference_enabled
    if not is_cloud_inference_enabled():
        t = time.perf_counter()
        with _local_rerank_semaphore:
            ranked = _effective_local_rerank(
                query, results, top_n=top_n, instruction=instruction, rerank_query=scored_query,
            )
        log.debug(f"[reranker] Local rerank: {len(ranked)} results in {time.perf_counter()-t:.2f}s")
        return ranked

    if config.RERANK_PROVIDER == "gemini":
        from core.rerankers import gemini as gemini_reranker
        t = time.perf_counter()
        ranked = gemini_reranker.gemini_rerank(
            scored_query, results, top_n=top_n, instruction=instruction,
        )
        log.debug(f"[reranker] Gemini rerank: {len(ranked)} results in {time.perf_counter()-t:.2f}s")
        return ranked
    if config.RERANK_PROVIDER == "jina":
        from core.rerankers import jina as jina_reranker
        t = time.perf_counter()
        ranked = jina_reranker.jina_rerank(
            scored_query, results, top_n=top_n, instruction=instruction,
        )
        log.debug(f"[reranker] Jina rerank: {len(ranked)} results in {time.perf_counter()-t:.2f}s")
        return ranked
    if config.TIR_ENABLED and config.TIR_RERANKER_URL and config.TIR_API_KEY:
        from core.rerankers import tir as tir_reranker
        t = time.perf_counter()
        ranked = tir_reranker.tir_rerank(
            scored_query, results, top_n=top_n, instruction=instruction,
        )
        log.debug(f"[reranker] TIR rerank: {len(ranked)} results in {time.perf_counter()-t:.2f}s")
        return ranked
    raise RuntimeError(
        "Cloud inference is enabled but no rerank provider is configured. "
        "Set RERANK_PROVIDER to gemini or jina (with API keys), or enable TIR rerank."
    )
