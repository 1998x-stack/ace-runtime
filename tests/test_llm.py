"""Tests for ace_runtime.llm."""

from ace_runtime.llm import BaseLLM
from ace_runtime.llm.anthropic import AnthropicLLM


def test_base_llm_abstract():
    """BaseLLM cannot be instantiated directly (abstract methods)."""
    try:
        BaseLLM()  # type: ignore[abstract]
        assert False, "Expected TypeError"
    except TypeError as e:
        assert "Can't instantiate abstract class" in str(e)


def test_anthropic_llm_creation():
    """AnthropicLLM can be created with an api_key and has expected defaults."""
    llm = AnthropicLLM(api_key="sk-test-key")
    assert llm._api_key == "sk-test-key"
    assert llm.model == "claude-sonnet-4-20250514"
    assert llm.max_tokens == 4096
    assert llm._client is None  # lazy, not instantiated yet