"""
ollama.py

Sends the conversation to a model served by Ollama, on this computer or on another one, with Ollama's own
Python library.

References:
    https://github.com/ollama/ollama-python ← the library
    https://docs.ollama.com/api/chat        ← the chat endpoint and its options
"""

import ollama
from pydantic_settings import BaseSettings, SettingsConfigDict

from chatbot.config import ENV_FILE


class OllamaSettings(BaseSettings):
    """The settings only this backend reads: the OLLAMA_ lines of .env."""
    model_config = SettingsConfigDict(env_prefix="OLLAMA_", env_file=ENV_FILE, env_file_encoding="utf-8",
                                      extra="ignore")

    # Where Ollama listens. Empty means its default, http://localhost:11434, as for the `ollama` command.
    host: str | None = None
    # Download it first with `ollama pull <model>`.
    model: str = "qwen3.5:2b"
    # True lets a model that can think before answering do so; False turns it off. A model that never thinks
    # ignores False.
    think: bool = False


class OllamaBackend:
    def __init__(self, system_prompt: str, temperature: float, max_output_tokens: int, timeout_seconds: float,
                 settings: OllamaSettings | None = None) -> None:
        self.settings = settings or OllamaSettings()
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.last_answer_was_cut = False
        self.client = ollama.Client(host=self.settings.host, timeout=timeout_seconds)

    def ping(self) -> None:
        """Fails at startup if Ollama isn't running or hasn't downloaded the model."""
        self.client.show(self.settings.model)

    def get_response(self, history: list[dict]) -> str:
        """Sends the system prompt and the conversation so far; returns the text of the answer."""
        messages = [{"role": "system", "content": self.system_prompt}, *history]
        response = self.client.chat(
            model=self.settings.model,
            messages=messages,
            think=self.settings.think,
            # num_predict is Ollama's name for the maximum number of tokens of the answer.
            options={"temperature": self.temperature, "num_predict": self.max_output_tokens},
        )
        # A cut answer looks like a complete one: the engine tells the user when this is true.
        self.last_answer_was_cut = response.done_reason == "length"
        return response.message.content or ""
