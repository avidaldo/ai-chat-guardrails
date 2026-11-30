import pytest
from unittest.mock import MagicMock
from pydantic import ValidationError
from chatbot.engine import CUT_NOTICE, ChatEngine
from chatbot.config import PROJECT_ROOT, MockConfig, ModelConfig, load_config

@pytest.fixture
def mock_config():
    return ModelConfig(
        chat_mode="model",
        model_name="a-model",
        api_key="fake-key",
        max_history_turns=2
    )

@pytest.fixture
def engine_with_mocks(mock_config, mocker):
    """Returns (engine, backend_mock, judge_mock) with real backends patched out."""
    backend = MagicMock()
    backend.last_answer_was_cut = False
    judge = MagicMock()
    mocker.patch("chatbot.engine.create_backend", return_value=backend)
    mocker.patch("chatbot.engine.create_judge_backend", return_value=judge)
    engine = ChatEngine(mock_config)
    return engine, backend, judge

def test_engine_chat_success(engine_with_mocks):
    engine, backend, judge = engine_with_mocks

    judge.get_response.return_value = "SAFE"
    backend.get_response.return_value = "This is a safe response"

    response = engine.chat("Hello there")

    assert response == "This is a safe response"
    assert len(engine.history) == 2
    assert engine.history[0]["role"] == "user"
    assert engine.history[0]["content"] == "Hello there"
    assert engine.history[1]["role"] == "assistant"
    assert engine.history[1]["content"] == "This is a safe response"

def test_engine_chat_backend_failure(engine_with_mocks):
    engine, backend, judge = engine_with_mocks

    judge.get_response.return_value = "SAFE"
    backend.get_response.side_effect = ConnectionError("Network down")

    response = engine.chat("Hello there")

    assert "❌" in response
    assert "Network down" in response
    # History should be popped, leaving it empty
    assert len(engine.history) == 0

def test_engine_history_trimming_keeps_whole_turns(engine_with_mocks):
    # max_history_turns is 2: the model sees at most 2 previous turns + the new question
    engine, backend, judge = engine_with_mocks

    judge.get_response.return_value = "SAFE"
    history_sizes_sent = []

    def answer(history):
        # Record the size now: the engine keeps mutating the same list after the call
        history_sizes_sent.append(len(history))
        return f"Answer to {history[-1]['content']}"

    backend.get_response.side_effect = answer

    for number in range(1, 5):
        engine.chat(f"Message {number}")

    # Message 1 and its answer were dropped as one unit; history starts with a user message.
    assert [entry["content"] for entry in engine.history] == [
        "Message 2", "Answer to Message 2",
        "Message 3", "Answer to Message 3",
        "Message 4", "Answer to Message 4",
    ]
    assert engine.history[0]["role"] == "user"
    # The model received at most the 2 previous turns plus the new question
    assert history_sizes_sent == [1, 3, 5, 5]


def test_load_config_requires_chat_mode(monkeypatch):
    monkeypatch.delenv("CHAT_MODE", raising=False)

    with pytest.raises(ValidationError):
        load_config()


@pytest.mark.parametrize(
    ("chat_mode", "expected_type", "expected_mode"),
    [
        ("model", ModelConfig, "model"),
        (" Model ", ModelConfig, "model"),
        ("mock", MockConfig, "mock"),
    ],
)
def test_load_config_returns_the_config_of_the_mode(monkeypatch, chat_mode, expected_type, expected_mode):
    monkeypatch.setenv("CHAT_MODE", chat_mode)

    config = load_config()

    assert isinstance(config, expected_type)
    assert config.mode == expected_mode


def test_a_local_model_needs_no_settings_but_the_mode(monkeypatch):
    monkeypatch.setenv("CHAT_MODE", "model")

    config = load_config()

    assert config.base_url == "http://localhost:11434/v1"
    assert config.api_key  # the client refuses an empty key, even for Ollama


@pytest.mark.parametrize("chat_mode", ["banana", "gemini"])
def test_load_config_rejects_invalid_mode(monkeypatch, chat_mode):
    monkeypatch.setenv("CHAT_MODE", chat_mode)

    with pytest.raises(ValidationError, match="CHAT_MODE must be 'model'"):
        load_config()


def test_mock_backend_runs_a_full_turn_without_any_model():
    engine = ChatEngine(MockConfig(chat_mode="mock", semantic_guard_enabled=False, llm_judge_enabled=False))

    response = engine.chat("Hello there")

    assert response == "[mock] You said: Hello there"
    assert engine.history[-1]["role"] == "assistant"


def test_semantic_guard_db_path_is_anchored_to_the_project():
    relative = MockConfig(chat_mode="mock", semantic_guard_db_path="chroma_db")
    absolute = MockConfig(chat_mode="mock", semantic_guard_db_path="/tmp/other_db")

    assert relative.semantic_guard_db_path == PROJECT_ROOT / "chroma_db"
    assert str(absolute.semantic_guard_db_path) == "/tmp/other_db"


def test_max_input_chars_comes_from_config(mocker):
    mocker.patch("chatbot.engine.create_backend", return_value=MagicMock())
    engine = ChatEngine(MockConfig(chat_mode="mock", max_input_chars=10, llm_judge_enabled=False))

    response = engine.chat("This message is longer than ten characters")

    assert "too long" in response
    assert "Maximum allowed: 10" in response


def test_disabled_judge_is_never_created(mocker):
    create_judge = mocker.patch("chatbot.engine.create_judge_backend")

    ChatEngine(MockConfig(chat_mode="mock", llm_judge_enabled=False))

    create_judge.assert_not_called()


def test_judge_failure_blocks_the_message(engine_with_mocks):
    engine, backend, judge = engine_with_mocks
    judge.get_response.side_effect = ConnectionError("judge down")

    response = engine.chat("Hello there")

    assert "⚠️" in response
    assert "blocked to stay safe" in response
    backend.get_response.assert_not_called()


def test_messages_over_the_usage_limit_never_reach_the_model(engine_with_mocks):
    engine, backend, judge = engine_with_mocks
    engine.rate_limiter.max_messages = 2
    judge.get_response.return_value = "SAFE"
    backend.get_response.return_value = "An answer"

    responses = [engine.chat(f"Message {number}") for number in range(3)]

    assert responses[:2] == ["An answer", "An answer"]
    assert "Too many messages" in responses[2]
    assert backend.get_response.call_count == 2
    # Two judge calls (input and output) per accepted message: the third message reached no guard.
    assert judge.get_response.call_count == 4


def test_a_cut_answer_is_shown_with_a_notice_but_stored_as_written(engine_with_mocks):
    engine, backend, judge = engine_with_mocks
    judge.get_response.return_value = "SAFE"
    backend.get_response.return_value = "The first part of a long answer"
    backend.last_answer_was_cut = True

    response = engine.chat("Tell me everything")

    assert response == f"The first part of a long answer\n{CUT_NOTICE}"
    assert engine.history[-1]["content"] == "The first part of a long answer"


@pytest.mark.parametrize("setting", ["MAX_MESSAGES_PER_MINUTE", "MAX_INPUT_CHARS", "MAX_HISTORY_TURNS"])
def test_limits_below_one_are_rejected_at_startup(monkeypatch, setting):
    monkeypatch.setenv("CHAT_MODE", "mock")
    monkeypatch.setenv(setting, "0")

    with pytest.raises(ValidationError, match="greater than or equal to 1"):
        load_config()
