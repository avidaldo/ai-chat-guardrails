from types import SimpleNamespace

import pytest

from chatbot.backends.factory import JUDGE_MAX_OUTPUT_TOKENS, create_backend, create_judge_backend
from chatbot.backends.openai_compatible import OpenAICompatibleBackend
from chatbot.config import ModelConfig


class FakeCompletions:
    """Stands in for client.chat.completions: records each request and returns a prepared answer."""

    def __init__(self, content: str, finish_reason: str = "stop"):
        self.content = content
        self.finish_reason = finish_reason
        self.requests: list[dict] = []

    def create(self, **request):
        self.requests.append(request)
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=self.finish_reason)])


def backend_with(completions: FakeCompletions | None = None, model_ids: list[str] = (), **settings
                 ) -> OpenAICompatibleBackend:
    options = {"base_url": "http://localhost:11434/v1", "model": "a-model", "api_key": "not-needed",
               "system_prompt": "Be brief.", "temperature": 0.7, "max_output_tokens": 50} | settings
    backend = OpenAICompatibleBackend(**options)
    models = SimpleNamespace(list=lambda: [SimpleNamespace(id=model_id) for model_id in model_ids])
    backend.client = SimpleNamespace(chat=SimpleNamespace(completions=completions), models=models)
    return backend


def test_the_request_starts_with_the_system_prompt_and_carries_the_settings():
    completions = FakeCompletions("Hello!")
    backend = backend_with(completions, reasoning_effort="none")

    answer = backend.get_response([{"role": "user", "content": "Hi"}])

    request = completions.requests[0]
    assert answer == "Hello!"
    assert request["messages"] == [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hi"}]
    assert (request["model"], request["temperature"], request["max_tokens"]) == ("a-model", 0.7, 50)
    assert request["reasoning_effort"] == "none"


@pytest.mark.parametrize("empty", ["", None])
def test_no_reasoning_effort_is_sent_when_it_is_empty(empty):
    completions = FakeCompletions("Hello!")

    backend_with(completions, reasoning_effort=empty).get_response([{"role": "user", "content": "Hi"}])

    assert "reasoning_effort" not in completions.requests[0]


def test_an_answer_cut_by_the_length_limit_is_reported_and_returned_as_written():
    backend = backend_with(FakeCompletions("The first part of a long", finish_reason="length"))

    answer = backend.get_response([{"role": "user", "content": "Tell me everything."}])

    assert answer == "The first part of a long"
    assert backend.last_answer_was_cut


@pytest.mark.parametrize("listed", ["qwen3.5:2b", "models/qwen3.5:2b"])
def test_ping_finds_the_model_in_the_server_list(listed):
    backend_with(model_ids=["another-model", listed], model="qwen3.5:2b").ping()


def test_ping_fails_with_a_hint_when_the_server_lacks_the_model():
    with pytest.raises(LookupError, match="ollama pull"):
        backend_with(model_ids=["another-model"], model="hf.co/user/model:Q4").ping()


def test_the_judge_answers_at_temperature_zero_with_its_own_limit():
    config = ModelConfig(chat_mode="model", temperature=0.9, max_output_tokens=800)

    chat, judge = create_backend(config), create_judge_backend(config)

    assert (chat.temperature, chat.max_output_tokens) == (0.9, 800)
    assert (judge.temperature, judge.max_output_tokens) == (0, JUDGE_MAX_OUTPUT_TOKENS)
    assert judge.system_prompt == config.judge_system_prompt
