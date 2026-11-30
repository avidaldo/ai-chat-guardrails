import pytest

from chatbot.config import BaseChatConfig, MockConfig, ModelConfig


@pytest.fixture(autouse=True)
def ignore_local_env_file(monkeypatch):
    """Tests must not depend on the developer's own .env (mode, API key, semantic guard...)."""
    for config_class in (BaseChatConfig, ModelConfig, MockConfig):
        monkeypatch.setitem(config_class.model_config, "env_file", None)
