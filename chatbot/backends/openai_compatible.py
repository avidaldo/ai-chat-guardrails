"""
openai_compatible.py

Sends the conversation to any server that speaks the chat-completions protocol and returns the answer.

Ollama and other local model servers implement this protocol, and so do many hosted providers (Google's
Gemini models among them), so one class serves a local model and a hosted one. What changes is a few
settings: the address, the model, the key and, for thinking models, the reasoning effort. Any server works
as long as it accepts the parameters this class sends. The official `openai` package is the client.

References:
    https://github.com/openai/openai-python          ← the client library
    https://docs.ollama.com/api/openai-compatibility ← what Ollama supports of the protocol
    https://ai.google.dev/gemini-api/docs/openai     ← Gemini's chat-completions endpoint
"""

import openai


class OpenAICompatibleBackend:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        system_prompt: str,
        temperature: float,
        max_output_tokens: int,
        reasoning_effort: str | None = None,
        timeout_seconds: float = 120,
    ) -> None:
        self.model = model
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.reasoning_effort = reasoning_effort
        self.last_answer_was_cut = False
        # The client retries timeouts, connection errors, rate limits and server errors twice by default,
        # so a request that times out can take up to three times TIMEOUT_SECONDS before it fails.
        self.client = openai.OpenAI(base_url=base_url, api_key=api_key, timeout=timeout_seconds)

    def ping(self) -> None:
        """Fails at startup if the server is down, the key is wrong, or the server doesn't have the model."""
        # Listing works with any model name; asking for one model by name fails on Ollama for names with a "/".
        available = {model.id.removeprefix("models/") for model in self.client.models.list()}
        if self.model not in available:
            raise LookupError(
                f"the server has no model named {self.model!r} (with Ollama, download it with `ollama pull`)"
            )

    def get_response(self, history: list[dict]) -> str:
        """Sends the system prompt and the conversation so far; returns the text of the answer."""
        messages = [{"role": "system", "content": self.system_prompt}, *history]
        # max_tokens, not the newer max_completion_tokens of OpenAI's own API: it is what Ollama and Gemini document.
        options = {"temperature": self.temperature, "max_tokens": self.max_output_tokens}
        # Model-specific: "none" turns thinking off in models that allow it, and some models reject the setting.
        if self.reasoning_effort:
            options["reasoning_effort"] = self.reasoning_effort
        response = self.client.chat.completions.create(model=self.model, messages=messages, **options)
        choice = response.choices[0]
        # A cut answer looks like a complete one: the engine tells the user when this is true.
        self.last_answer_was_cut = choice.finish_reason == "length"
        return choice.message.content or ""
