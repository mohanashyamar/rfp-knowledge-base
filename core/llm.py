"""
core/llm.py
-----------
Thin LLM client for answer generation from retrieved context.
Supports OpenAI-compatible providers (OpenAI, Groq, Gemini, Ollama)
and Anthropic's native Messages API.
"""

from __future__ import annotations

import os
import time

import httpx

from core import config
from core.logger import log

_SYSTEM_PROMPT = (
    "You are an expert RFP proposal writer answering as the vendor company. "
    "Use ONLY the provided reference materials. Do not invent facts, numbers, named standards, "
    "templates, or process steps (e.g. VPAT, ISO ids) unless they appear in the materials. "
    "Write in first person (we, our, us). Do not use meta-framing about 'the documents' or "
    "'the knowledge base'. Default to 2–4 short paragraphs; no bullet lists unless the question "
    "explicitly asks for a list or table. Match tone and detail of the passages; avoid generic AI filler. "
    "If the question expects Yes/No, answer that first; you may add one commitment sentence only if "
    "clearly supported by the materials. Close with 'For further details, refer to [exact filename]' "
    "when the materials name a file. If materials only partially cover the question, say so briefly "
    "and answer from what is given."
)


def _effective_max_output_tokens() -> int:
    raw = int(getattr(config, "LLM_MAX_OUTPUT_TOKENS", 8192))
    return max(256, min(raw, 200_000))

_PROVIDER_BASE_URLS: dict[str, str] = {
    "openai":  "https://api.openai.com/v1",
    "groq":    "https://api.groq.com/openai/v1",
    "gemini":  "https://generativelanguage.googleapis.com/v1beta/openai/v1",
    "ollama":  "http://localhost:11434/v1",
}


def generate(question: str, context: str) -> str:
    """Retrieved context + question → LLM answer string."""
    from core.inference.cloud_gate import assert_llm_provider_allowed
    provider = os.getenv("LLM_PROVIDER", config.LLM_PROVIDER or "").lower().strip()
    api_key  = os.getenv("LLM_API_KEY", config.LLM_API_KEY or "").strip()
    model    = os.getenv("LLM_MODEL", config.LLM_MODEL or "").strip()
    base_url = os.getenv("LLM_BASE_URL", config.LLM_BASE_URL or "").strip()
    assert_llm_provider_allowed(provider, base_url)
    if provider == "gemini" and not model:
        model = os.getenv("GEMINI_CHAT_MODEL", "").strip()

    if not provider or not model:
        log.warning("[llm] Not configured — set LLM_PROVIDER and LLM_MODEL in Settings.")
        raise ValueError("LLM not configured. Set LLM_PROVIDER and LLM_MODEL in Settings.")

    log.info(f"[llm] provider={provider}  model={model}")
    user_message = f"{context}\n\nQuestion: {question}"
    t0 = time.perf_counter()
    max_out = _effective_max_output_tokens()

    if provider == "anthropic":
        if not api_key:
            raise ValueError("LLM_API_KEY is required for Anthropic.")
        result = _call_anthropic(api_key, model, user_message, max_out)
    else:
        effective_base = base_url or _PROVIDER_BASE_URLS.get(provider, "https://api.openai.com/v1")
        effective_base = effective_base.rstrip("/")
        if not effective_base.endswith("/v1"):
            effective_base += "/v1"
        result = _call_openai_compat(api_key, model, effective_base, user_message, max_out)

    log.info(f"[llm] answer ready  {time.perf_counter() - t0:.2f}s  {len(result)} chars")
    return result


def _call_anthropic(api_key: str, model: str, user_message: str, max_tokens: int) -> str:
    try:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key":          api_key,
                "anthropic-version":  "2023-06-01",
                "content-type":       "application/json",
            },
            json={
                "model":      model,
                "max_tokens": max_tokens,
                "system":     _SYSTEM_PROMPT,
                "messages":   [{"role": "user", "content": user_message}],
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        return resp.json()["content"][0]["text"]
    except httpx.TimeoutException:
        log.error("[llm] Anthropic request timed out (120 s)")
        raise
    except httpx.HTTPStatusError as exc:
        log.error(
            f"[llm] Anthropic HTTP {exc.response.status_code}: "
            f"{exc.response.text[:200]}"
        )
        raise


def _call_openai_compat(api_key: str, model: str, base_url: str, user_message: str, max_tokens: int) -> str:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        resp = httpx.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json={
                "model":      model,
                "max_tokens": max_tokens,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user",   "content": user_message},
                ],
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except httpx.TimeoutException:
        log.error(f"[llm] Request to {base_url} timed out (120 s)")
        raise
    except httpx.HTTPStatusError as exc:
        log.error(
            f"[llm] HTTP {exc.response.status_code} from {base_url}: "
            f"{exc.response.text[:200]}"
        )
        raise
