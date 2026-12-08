"""
gemini.py

Sends the conversation to one of Google's Gemini models with Google's own Python library, google-genai.

It calls generate_content, which keeps nothing between calls: each call carries the whole conversation, as
the engine keeps it. Google recommends its newer Interactions API for new projects, but that API keeps the
conversation on Google's servers by default, and without that it asks the app to send back the model's own
steps exactly as it received them. This app keeps its own history, trimmed and checked by the guardrails, so
generate_content fits it better.

References:
    https://github.com/googleapis/python-genai           ← the library
    https://ai.google.dev/gemini-api/docs/text-generation ← generate_content
"""

from google import genai
from google.genai import types
from pydantic_settings import BaseSettings, SettingsConfigDict

from chatbot.config import ENV_FILE


class GeminiSettings(BaseSettings):
    """The settings only this backend reads: the GEMINI_ lines of .env."""
    model_config = SettingsConfigDict(env_prefix="GEMINI_", env_file=ENV_FILE, env_file_encoding="utf-8",
                                      extra="ignore")

    # Get one at https://aistudio.google.com/apikey. Google's own tools read the same variable.
    api_key: str
    model: str = "gemini-3.5-flash-lite"


class GeminiBackend:
    def __init__(self, system_prompt: str, temperature: float, max_output_tokens: int, timeout_seconds: float,
                 settings: GeminiSettings | None = None) -> None:
        self.settings = settings or GeminiSettings()
        self.last_answer_was_cut = False
        # The temperature is not sent: current Gemini models ignore it, and Google asks callers to stop sending it.
        # Nor is a thinking level: the default model, gemini-3.5-flash-lite, already thinks at its lowest, "minimal".
        self.request_config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            max_output_tokens=max_output_tokens,
        )
        self.client = genai.Client(
            api_key=self.settings.api_key,
            http_options=types.HttpOptions(timeout=round(timeout_seconds * 1000)),  # in milliseconds
        )

    def ping(self) -> None:
        """Fails at startup if the key is wrong or Google has no model with that name."""
        self.client.models.get(model=self.settings.model)

    def get_response(self, history: list[dict]) -> str:
        """Sends the conversation so far, with the system prompt in the request's settings; returns the answer."""
        # Gemini calls the model's turns "model", not "assistant", and wraps each text in a list of parts.
        contents = [
            types.Content(role="model" if message["role"] == "assistant" else "user",
                          parts=[types.Part(text=message["content"])])
            for message in history
        ]
        response = self.client.models.generate_content(
            model=self.settings.model, contents=contents, config=self.request_config
        )
        # When Gemini's own safety filters block the conversation, there is no candidate and no text.
        self.last_answer_was_cut = bool(response.candidates) and (
            response.candidates[0].finish_reason == types.FinishReason.MAX_TOKENS
        )
        return response.text or ""
