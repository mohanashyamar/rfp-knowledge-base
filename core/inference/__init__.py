"""Inference routing: cloud gate and retrieval presets."""

from core.inference.cloud_gate import (
    InferenceStackError,
    assert_cloud_retrieval_configured,
    assert_llm_provider_allowed,
    cloud_provider_error,
    is_cloud_inference_enabled,
    normalize_cloud_only_env,
    normalize_local_only_env,
    validate_config_stack,
)
from core.inference.presets import (
    PRESET_HIGHER_ACCURACY,
    PRESET_RECOMMENDED,
    apply_preset_to_updates,
)

__all__ = [
    "InferenceStackError",
    "assert_cloud_retrieval_configured",
    "assert_llm_provider_allowed",
    "cloud_provider_error",
    "is_cloud_inference_enabled",
    "normalize_cloud_only_env",
    "normalize_local_only_env",
    "validate_config_stack",
    "PRESET_RECOMMENDED",
    "PRESET_HIGHER_ACCURACY",
    "apply_preset_to_updates",
]
