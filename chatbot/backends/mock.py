"""
mock.py

A fake backend that answers without calling any model.

Why it exists:
    - You can try every guardrail without an API key and without installing Ollama.
    - Tests get a backend whose answers are predictable.

It simply echoes the last user message. An echo is not a verdict, so the LLM judge would
block every message (it fails closed): .env.mock.example turns the judge off, and the
guardrails you try in mock mode are the rule-based and semantic ones.
"""


class MockBackend:
    def __init__(self, model: str, system_prompt: str) -> None:
        self.model = model
        self.system_prompt = system_prompt
        self.last_answer_was_cut = False

    def ping(self) -> None:
        """Nothing to connect to, so the check always succeeds."""

    def get_response(self, history: list[dict]) -> str:
        last_user_message = history[-1]["content"] if history else ""
        return f"[{self.model}] You said: {last_user_message}"
