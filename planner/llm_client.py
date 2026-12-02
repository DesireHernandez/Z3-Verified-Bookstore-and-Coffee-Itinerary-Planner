import os
from typing import Protocol


class LLMClient(Protocol):
    def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class NRPClient:
    """Real client for the NRP-hosted LLM (OpenAI-compatible API)."""

    def __init__(self, model: str | None = None, base_url: str | None = None, api_key: str | None = None):
        from openai import OpenAI   # imported here so tests do not need the package

        self.client = OpenAI(
            api_key=api_key or os.environ["NRP_API_KEY"],
            base_url=base_url or os.environ["NRP_BASE_URL"],
            timeout=60,
        )
        self.model = model or os.environ["NRP_MODEL"]

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
        return response.choices[0].message.content or ""


class MockLLM:
    """Returns pre-written responses in order (repeats the last one when it runs out).

    Used for offline development and for tests.
    """

    def __init__(self, responses: list[str]):
        self.responses = responses
        self.calls: list[tuple[str, str]] = []   # (system_prompt, user_prompt) for inspection

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        index = min(len(self.calls) - 1, len(self.responses) - 1)
        return self.responses[index]
