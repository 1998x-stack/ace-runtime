"""Abstract base class for LLM providers."""

from abc import ABC, abstractmethod


class BaseLLM(ABC):
    """Abstract interface for LLM interactions."""

    @abstractmethod
    def generate(self, prompt: str, system: str | None = None) -> str:
        """Send a prompt and return text response."""
        ...

    @abstractmethod
    def generate_json(self, prompt: str, system: str | None = None) -> dict:
        """Send a prompt and return parsed JSON response."""
        ...