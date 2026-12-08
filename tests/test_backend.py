from types import SimpleNamespace

import pytest
from google.genai import types

from chatbot.backends.factory import JUDGE_MAX_OUTPUT_TOKENS, create_backend, create_judge_backend
from chatbot.backends.gemini import GeminiBackend, GeminiSettings
from chatbot.backends.mock import MockBackend
from chatbot.backends.ollama import OllamaBackend, OllamaSettings
from chatbot.config import ChatConfig

SHARED_SETTINGS = {"system_prompt": "Be brief.", "temperature": 0.7, "max_output_tokens": 50, "timeout_seconds": 5}


class FakeOllamaClient:
    """Stands in for ollama.Client: records each request and returns a prepared answer."""

    def __init__(self, content: str = "Hello!", done_reason: str = "stop"):
        self.content = content
        self.done_reason = done_reason
        self.requests: list[dict] = []

    def chat(self, **request):
        self.requests.append(request)
        return SimpleNamespace(message=SimpleNamespace(content=self.content), done_reason=self.done_reason)


class FakeGeminiModels:
    """Stands in for genai.Client().models: records each request and returns a prepared answer."""

    def __init__(self, text: str | None = "Hello!", finish_reasons: list = (types.FinishReason.STOP,)):
        self.text = text
        self.candidates = [SimpleNamespace(finish_reason=reason) for reason in finish_reasons]
        self.requests: list[dict] = []

    def generate_content(self, **request):
        self.requests.append(request)
        return SimpleNamespace(candidates=self.candidates, text=self.text)


def ollama_backend_with(client: FakeOllamaClient) -> OllamaBackend:
    backend = OllamaBackend(**SHARED_SETTINGS, settings=OllamaSettings(model="a-model"))
    backend.client = client
    return backend


def gemini_backend_with(models: FakeGeminiModels) -> GeminiBackend:
    backend = GeminiBackend(**SHARED_SETTINGS, settings=GeminiSettings(api_key="fake-key", model="a-model"))
    backend.client = SimpleNamespace(models=models)
    return backend


def test_ollama_receives_the_system_prompt_first_and_the_settings_in_its_own_names():
    client = FakeOllamaClient("Hello!")

    answer = ollama_backend_with(client).get_response([{"role": "user", "content": "Hi"}])

    request = client.requests[0]
    assert answer == "Hello!"
    assert request["messages"] == [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hi"}]
    assert (request["model"], request["think"]) == ("a-model", False)
    assert request["options"] == {"temperature": 0.7, "num_predict": 50}


def test_ollama_turns_thinking_on_when_the_settings_say_so(monkeypatch):
    monkeypatch.setenv("OLLAMA_THINK", "true")
    client = FakeOllamaClient()
    backend = OllamaBackend(**SHARED_SETTINGS)
    backend.client = client

    backend.get_response([{"role": "user", "content": "Hi"}])

    assert client.requests[0]["think"] is True


def test_ollama_reports_an_answer_cut_by_the_length_limit():
    backend = ollama_backend_with(FakeOllamaClient("The first part of a long", done_reason="length"))

    answer = backend.get_response([{"role": "user", "content": "Tell me everything."}])

    assert answer == "The first part of a long"
    assert backend.last_answer_was_cut


def test_gemini_receives_the_history_in_its_own_roles_and_the_system_prompt_apart():
    models = FakeGeminiModels("Fine, thanks.")
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"},
               {"role": "user", "content": "How are you?"}]

    answer = gemini_backend_with(models).get_response(history)

    request = models.requests[0]
    assert answer == "Fine, thanks."
    assert [content.role for content in request["contents"]] == ["user", "model", "user"]
    assert request["contents"][1].parts[0].text == "Hello!"
    assert request["config"].system_instruction == "Be brief."
    assert request["config"].max_output_tokens == 50
    assert request["config"].temperature is None  # current Gemini models ignore it


def test_gemini_reports_an_answer_cut_by_the_length_limit():
    backend = gemini_backend_with(FakeGeminiModels("The first part", finish_reasons=[types.FinishReason.MAX_TOKENS]))

    backend.get_response([{"role": "user", "content": "Tell me everything."}])

    assert backend.last_answer_was_cut


def test_a_conversation_blocked_by_gemini_safety_filters_gives_an_empty_answer():
    backend = gemini_backend_with(FakeGeminiModels(text=None, finish_reasons=[]))

    answer = backend.get_response([{"role": "user", "content": "Something Gemini blocks"}])

    # The output guard blocks an empty answer, so the user gets a warning, not a blank line.
    assert answer == ""
    assert not backend.last_answer_was_cut


def test_ollama_needs_no_setting_but_the_mode():
    backend = create_backend(ChatConfig(chat_mode="ollama"))

    assert isinstance(backend, OllamaBackend)
    assert backend.settings.host is None  # the library then uses Ollama's default address


@pytest.mark.parametrize(("chat_mode", "backend_class"),
                         [("ollama", OllamaBackend), ("gemini", GeminiBackend), ("mock", MockBackend)])
def test_chat_mode_picks_the_backend(monkeypatch, chat_mode, backend_class):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")

    assert isinstance(create_backend(ChatConfig(chat_mode=chat_mode)), backend_class)


@pytest.mark.parametrize("chat_mode", ["banana", "model"])
def test_an_unknown_mode_is_rejected_with_the_valid_ones(chat_mode):
    with pytest.raises(ValueError, match="CHAT_MODE must be one of ollama, gemini, mock"):
        create_backend(ChatConfig(chat_mode=chat_mode))


def test_the_judge_answers_at_temperature_zero_with_its_own_limit():
    config = ChatConfig(chat_mode="ollama", temperature=0.9, max_output_tokens=800)

    chat, judge = create_backend(config), create_judge_backend(config)

    assert (chat.temperature, chat.max_output_tokens) == (0.9, 800)
    assert (judge.temperature, judge.max_output_tokens) == (0, JUDGE_MAX_OUTPUT_TOKENS)
    assert judge.system_prompt == config.judge_system_prompt
