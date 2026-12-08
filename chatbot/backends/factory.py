from typing import Protocol

from chatbot.backends.gemini import GeminiBackend
from chatbot.backends.mock import MockBackend
from chatbot.backends.ollama import OllamaBackend
from chatbot.config import ChatConfig

# A verdict is one word and a short reason, but thinking models count their thinking in this limit too: a small
# limit can leave a verdict empty, and an empty verdict blocks the message (the judge fails closed).
JUDGE_MAX_OUTPUT_TOKENS = 1024


class BackendProtocol(Protocol):
    """What the engine needs from a backend, whichever provider it talks to."""

    # True when the last answer stopped at the length limit.
    last_answer_was_cut: bool

    def get_response(self, history: list[dict]) -> str:
        ...

    def ping(self) -> None:
        ...


# The only place that lists the modes: CHAT_MODE picks a row. A new provider is a new module in this folder
# and one more row here; nothing else changes.
BACKENDS: dict[str, type[BackendProtocol]] = {
    "ollama": OllamaBackend,
    "gemini": GeminiBackend,
    "mock": MockBackend,
}


def create_backend(config: ChatConfig) -> BackendProtocol:
    return _build_backend(config, config.system_prompt, for_judge=False)


def create_judge_backend(config: ChatConfig) -> BackendProtocol:
    return _build_backend(config, config.judge_system_prompt, for_judge=True)


def _build_backend(config: ChatConfig, system_prompt: str, for_judge: bool) -> BackendProtocol:
    if config.chat_mode not in BACKENDS:
        raise ValueError(f"CHAT_MODE must be one of {', '.join(BACKENDS)}, not {config.chat_mode!r}")
    backend_class = BACKENDS[config.chat_mode]
    return backend_class(
        system_prompt=system_prompt,
        # Temperature 0 takes the most likely token at every step, so the same text almost always gets the same
        # verdict. The chatbot keeps its own temperature.
        temperature=0 if for_judge else config.temperature,
        max_output_tokens=JUDGE_MAX_OUTPUT_TOKENS if for_judge else config.max_output_tokens,
        timeout_seconds=config.timeout_seconds,
    )
