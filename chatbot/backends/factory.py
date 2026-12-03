from typing import Protocol, runtime_checkable

from chatbot.config import BaseChatConfig, ModelConfig

# A verdict is one word and a short reason, but thinking models count their thinking in this limit too: a small
# limit can leave a verdict empty, and an empty verdict blocks the message (the judge fails closed).
JUDGE_MAX_OUTPUT_TOKENS = 1024


@runtime_checkable
class BackendProtocol(Protocol):
    # True when the last answer stopped at the length limit.
    last_answer_was_cut: bool

    def get_response(self, history: list[dict]) -> str:
        ...

    def ping(self) -> None:
        ...


def create_backend(config: BaseChatConfig) -> "BackendProtocol":
    return _build_backend(config, config.system_prompt, for_judge=False)


def create_judge_backend(config: BaseChatConfig) -> "BackendProtocol":
    return _build_backend(config, config.judge_system_prompt, for_judge=True)


def _build_backend(config: BaseChatConfig, system_prompt: str, for_judge: bool) -> "BackendProtocol":
    if config.mode == "mock": # TODO: Is this not breaking open-closed principle?
        from chatbot.backends.mock import MockBackend
        return MockBackend(model=config.model_name, system_prompt=system_prompt)

    # load_config() returns a ModelConfig for any other mode; this line also tells type checkers so.
    assert isinstance(config, ModelConfig)
    from chatbot.backends.openai_compatible import OpenAICompatibleBackend
    return OpenAICompatibleBackend(
        base_url=config.base_url,
        model=config.model_name,
        api_key=config.api_key,
        system_prompt=system_prompt,
        # Temperature 0 takes the most likely token at every step, so the same text almost always gets the same
        # verdict. The chatbot keeps its own temperature.
        temperature=0 if for_judge else config.temperature,
        max_output_tokens=JUDGE_MAX_OUTPUT_TOKENS if for_judge else config.max_output_tokens,
        reasoning_effort=config.reasoning_effort,
        timeout_seconds=config.timeout_seconds,
    )
