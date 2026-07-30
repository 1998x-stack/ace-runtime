### Task 5: LLM Abstraction & Anthropic Provider

**Files:**
- Create: `ace_runtime/llm/__init__.py`
- Create: `ace_runtime/llm/base.py`
- Create: `ace_runtime/llm/anthropic.py`
- Test: `tests/test_llm.py`

**Consumes:** Nothing from earlier tasks except package structure

**Produces:** `BaseLLM` abstract class, `AnthropicLLM` provider

**Key code:**

1. `base.py` — `BaseLLM(ABC)` with abstract methods `generate(prompt, system=None) -> str` and `generate_json(prompt, system=None) -> dict`

2. `anthropic.py` — `AnthropicLLM(BaseLLM)`:
   - `__init__(api_key, model="claude-sonnet-4-20250514", max_tokens=4096)`
   - `client` property handling lazy import of anthropic SDK
   - `generate()` calls `self.client.messages.create(...)`
   - `generate_json()` calls `self.generate()`, then uses regex `re.search(r'\{.*\}', raw, re.DOTALL)` to extract JSON. Variable name for the raw response is `raw` (not `response`).

**Tests (test_llm.py):** 2 tests: BaseLLM abstract, AnthropicLLM creation with test key.

The tests should NOT actually call the Anthropic API (no real API key in tests).