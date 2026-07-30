"""Anthropic LLM provider."""

import re
from typing import Any

from ace_runtime.llm.base import BaseLLM


class AnthropicLLM(BaseLLM):
    """LLM provider backed by Anthropic's API."""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-20250514",
        max_tokens: int = 4096,
    ) -> None:
        self._api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self._client: Any = None

    @property
    def client(self) -> Any:
        """Lazily import and instantiate the Anthropic SDK client."""
        if self._client is None:
            from anthropic import Anthropic

            self._client = Anthropic(api_key=self._api_key)
        return self._client

    def generate(self, prompt: str, system: str | None = None) -> str:
        """Send a prompt to Claude and return the text response."""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system is not None:
            kwargs["system"] = system

        response = self.client.messages.create(**kwargs)
        return response.content[0].text

    def generate_json(self, prompt: str, system: str | None = None) -> dict:
        """Send a prompt and return parsed JSON from the response."""
        raw = self.generate(prompt, system=system)
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match is None:
            raise ValueError(f"No JSON object found in response: {raw}")
        import json

        return json.loads(match.group())