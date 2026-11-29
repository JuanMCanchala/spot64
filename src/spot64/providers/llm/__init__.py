from chess_lesson_spec import ExplanationClaim

from spot64.providers.llm.adapters import (
    HostedExplanationAdapter,
    LLMExplanationProvider,
    LLMProviderError,
    OllamaExplanationAdapter,
)
from spot64.providers.llm.config import (
    LLMConfigurationError,
    LLMProviderConfig,
    create_llm_provider,
    load_configured_llm_provider,
)
from spot64.providers.llm.contracts import (
    ExplanationRequest,
    GeneratedExplanation,
    LLMMessage,
)

__all__ = [
    "ExplanationClaim",
    "ExplanationRequest",
    "GeneratedExplanation",
    "HostedExplanationAdapter",
    "LLMConfigurationError",
    "LLMExplanationProvider",
    "LLMMessage",
    "LLMProviderConfig",
    "LLMProviderError",
    "OllamaExplanationAdapter",
    "create_llm_provider",
    "load_configured_llm_provider",
]
