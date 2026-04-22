"""
Provider-agnostic LLM adapters.

The MockProvider is the default and produces deterministic canned completions
so that tests and demos run fully offline. OpenAI and Anthropic adapters are
skeletons that raise NotImplementedError unless an API key is configured --
wiring them to real SDK calls is a few lines but is intentionally left out
to keep the default path dependency-free.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class LLMProvider(ABC):
    """Abstract provider interface."""

    name: str = "abstract"

    @abstractmethod
    def complete(self, messages: List[Dict[str, str]], **kwargs: Any) -> Dict[str, Any]:
        """Return ``{content, tokens_used, provider}``."""

    # Convenience: last user message
    @staticmethod
    def _last_user(messages: List[Dict[str, str]]) -> str:
        for msg in reversed(messages):
            if msg.get("role") == "user":
                return str(msg.get("content", ""))
        return ""


class MockProvider(LLMProvider):
    """Offline deterministic provider."""

    name = "mock"

    def complete(self, messages: List[Dict[str, str]], **kwargs: Any) -> Dict[str, Any]:
        last = self._last_user(messages) or "(no user message)"
        prefix = kwargs.get("prefix", "[mock]")
        content = f"{prefix} {last}".strip()
        return {
            "content": content,
            "tokens_used": len(content.split()),
            "provider": self.name,
        }


class OpenAIProvider(LLMProvider):
    """Skeleton adapter for OpenAI. Requires OPENAI_API_KEY at runtime."""

    name = "openai"

    def __init__(self, model: str = "gpt-4o-mini") -> None:
        self.model = model
        self.api_key = os.getenv("OPENAI_API_KEY")

    def complete(self, messages: List[Dict[str, str]], **kwargs: Any) -> Dict[str, Any]:
        if not self.api_key:
            raise NotImplementedError(
                "OpenAIProvider requires OPENAI_API_KEY. "
                "Wire this to the openai SDK once the key is provisioned."
            )
        # Intentionally not implemented so offline CI stays green.
        raise NotImplementedError(
            "OpenAIProvider.complete stub -- implement with openai.ChatCompletion.create"
        )


class AnthropicProvider(LLMProvider):
    """Skeleton adapter for Anthropic. Requires ANTHROPIC_API_KEY at runtime."""

    name = "anthropic"

    def __init__(self, model: str = "claude-3-5-sonnet-latest") -> None:
        self.model = model
        self.api_key = os.getenv("ANTHROPIC_API_KEY")

    def complete(self, messages: List[Dict[str, str]], **kwargs: Any) -> Dict[str, Any]:
        if not self.api_key:
            raise NotImplementedError(
                "AnthropicProvider requires ANTHROPIC_API_KEY. "
                "Wire this to the anthropic SDK once the key is provisioned."
            )
        raise NotImplementedError(
            "AnthropicProvider.complete stub -- implement with anthropic.messages.create"
        )


_PROVIDER_REGISTRY: Dict[str, type[LLMProvider]] = {
    "mock": MockProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
}


def get_provider(name: Optional[str] = None) -> LLMProvider:
    """Factory -- defaults to the MockProvider."""
    key = (name or "mock").lower()
    if key not in _PROVIDER_REGISTRY:
        raise ValueError(
            f"Unknown provider: {name}. Known: {sorted(_PROVIDER_REGISTRY)}"
        )
    return _PROVIDER_REGISTRY[key]()


def list_providers() -> List[str]:
    return sorted(_PROVIDER_REGISTRY)
