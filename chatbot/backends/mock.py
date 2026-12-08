"""
mock.py

A fake backend that answers without calling any model.

Why it exists:
    - You can try every guardrail without an API key and without installing Ollama.
    - Tests get a backend whose answers are predictable.

It simply echoes the last user message. An echo is not a verdict, so the LLM judge would
block every message (it fails closed): env-examples/mock.env turns the judge off, and the
guardrails you try in mock mode are the rule-based and semantic ones.
"""


class MockBackend:
    # It takes the same settings as the real backends, so the factory builds every backend the same way,
    # and ignores them.
    def __init__(self, system_prompt: str, temperature: float, max_output_tokens: int,
                 timeout_seconds: float) -> None:
        self.last_answer_was_cut = False

    def ping(self) -> None:
        """Nothing to connect to, so the check always succeeds."""

    def get_response(self, history: list[dict]) -> str:
        last_user_message = history[-1]["content"] if history else ""
        return f"[mock] You said: {last_user_message}"
