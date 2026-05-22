"""Embedding provider selection and Chroma-compatible embedding functions."""

from __future__ import annotations

from chromadb import Documents, EmbeddingFunction, Embeddings

from core import config
from core.inference.hf_offline import hf_model_kwargs

QWEN3_QUERY_INSTRUCTION = (
    "Instruct: Given a question, retrieve relevant passages that answer the question\nQuery: "
)
_DIMENSION_PROBE_TEXT = "__dimension_probe__"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def resolve_local_embedding_family(model_name: str | None = None) -> str:
    """
    Decide how local SentenceTransformer.encode is called.

    Values: qwen3 (Qwen3 prompt), bge (BGE query prefix), plain (no extras).
    """
    explicit = (getattr(config, "LOCAL_EMBEDDING_FAMILY", "auto") or "auto").strip().lower()
    if explicit in ("qwen3", "bge", "plain"):
        return explicit
    name = (model_name or getattr(config, "EMBEDDING_MODEL", "") or "").lower()
    if "bge" in name.replace("_", "-").replace("/", "-"):
        return "bge"
    if "qwen" in name:
        return "qwen3"
    return "plain"


def is_tir_embedding_configured() -> bool:
    return bool(config.TIR_ENABLED and config.TIR_EMBED_URL and config.TIR_API_KEY)


def get_selected_embedding_provider() -> str:
    from core.inference.cloud_gate import is_cloud_inference_enabled
    if not is_cloud_inference_enabled():
        return "local"
    if is_tir_embedding_configured():
        return "tir"
    provider = (config.EMBEDDING_PROVIDER or "local").strip().lower()
    if provider == "gemini":
        return "gemini"
    return "local"


def get_selected_embedding_model() -> str:
    provider = get_selected_embedding_provider()
    if provider == "gemini":
        return config.GEMINI_EMBEDDING_MODEL
    return config.EMBEDDING_MODEL


def is_empty_embedding_response(vectors: Embeddings | None) -> bool:
    if vectors is None:
        return True
    if len(vectors) == 0:
        return True
    return len(vectors[0]) == 0


class Qwen3EmbeddingFunction(EmbeddingFunction):
    """
    ChromaDB-compatible embedding function for Qwen3-Embedding models.

    Documents are embedded without a prompt; queries use the retrieval instruction.
    """

    def __init__(
        self,
        model_name: str,
        is_query: bool = False,
        shared_model=None,
        provider_override: str | None = None,
    ):
        self._provider = (provider_override or get_selected_embedding_provider()).strip().lower()
        self._gemini_model = config.GEMINI_EMBEDDING_MODEL
        self._model_name = model_name
        if self._provider == "gemini":
            self._model = shared_model
        elif self._provider == "tir":
            self._model = None
        elif shared_model is not None:
            self._model = shared_model
            self._provider = "local"
        else:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(
                model_name, trust_remote_code=True, **hf_model_kwargs(),
            )
            self._provider = "local"
        self._is_query = is_query

    def _embed_tir(self, input: Documents) -> Embeddings:
        from core.embeddings import tir as tir_embeddings
        from core.inference.cloud_gate import cloud_provider_error, is_cloud_inference_enabled
        try:
            return tir_embeddings.embed_tir(list(input), self._is_query)
        except Exception as exc:
            if is_cloud_inference_enabled():
                raise cloud_provider_error("TIR embedding", exc) from exc
            raise

    def _embed_gemini(self, input: Documents) -> Embeddings:
        from core.embeddings import gemini as gemini_embeddings
        from core.inference.cloud_gate import cloud_provider_error, is_cloud_inference_enabled
        try:
            return gemini_embeddings.embed_gemini(
                list(input), self._is_query, self._gemini_model,
            )
        except Exception as exc:
            if is_cloud_inference_enabled():
                raise cloud_provider_error("Gemini embedding", exc) from exc
            raise

    def _embed_cloud(self, input: Documents) -> Embeddings:
        if self._provider == "tir":
            return self._embed_tir(input)
        return self._embed_gemini(input)

    def _encode_query_texts(self, texts: list[str]):
        embed_family = resolve_local_embedding_family(self._model_name)
        if embed_family == "qwen3":
            return self._model.encode(
                texts,
                prompt=QWEN3_QUERY_INSTRUCTION,
                normalize_embeddings=True,
            )
        if embed_family == "bge":
            prefixed = [BGE_QUERY_PREFIX + text for text in texts]
            return self._model.encode(prefixed, normalize_embeddings=True)
        return self._model.encode(texts, normalize_embeddings=True)

    def _embed_local(self, input: Documents) -> Embeddings:
        texts = list(input)
        if self._is_query:
            vectors = self._encode_query_texts(texts)
        else:
            vectors = self._model.encode(texts, normalize_embeddings=True)
        return vectors.tolist()

    def __call__(self, input: Documents) -> Embeddings:
        if self._provider in ("tir", "gemini"):
            return self._embed_cloud(input)
        return self._embed_local(input)

    def get_embedding_dimension(self) -> int:
        vectors = self([_DIMENSION_PROBE_TEXT])
        if is_empty_embedding_response(vectors):
            raise RuntimeError("Unable to infer embedding dimension from provider response.")
        return len(vectors[0])
