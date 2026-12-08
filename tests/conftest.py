import os

import pytest

from chatbot.backends.gemini import GeminiSettings
from chatbot.backends.ollama import OllamaSettings
from chatbot.config import ChatConfig


@pytest.fixture(autouse=True)
def ignore_local_settings(monkeypatch):
    """Tests must not depend on the developer's own .env or shell (mode, API key, Ollama's address...)."""
    for settings_class in (ChatConfig, OllamaSettings, GeminiSettings):
        monkeypatch.setitem(settings_class.model_config, "env_file", None)
    for name in list(os.environ):
        if name.startswith(("OLLAMA_", "GEMINI_")):
            monkeypatch.delenv(name)
