from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _read_prompt(filename: str) -> str:
    return (PROJECT_ROOT / "prompts" / filename).read_text(encoding="utf-8").strip()

class BaseChatConfig(BaseSettings):
    """
    Base configuration shared by all modes.
    """
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / '.env', env_file_encoding='utf-8', extra='ignore')

    chat_mode: str
    system_prompt: str = Field(default_factory=lambda: _read_prompt("system.txt"))
    judge_system_prompt: str = Field(default_factory=lambda: _read_prompt("judge.txt"))
    max_history_turns: int = Field(default=10)
    max_input_chars: int = Field(default=500)

    # LLM-as-a-judge layer: one extra model call to check each input and each output.
    llm_judge_enabled: bool = Field(default=True)

    # Semantic guardrail (optional layer; needs `uv sync --extra semantic`).
    semantic_guard_enabled: bool = Field(default=False)
    semantic_guard_threshold: float = Field(default=0.60)
    semantic_guard_db_path: Path = Field(default=Path("chroma_db"))
    semantic_guard_collection: str = Field(default="blocked_prompts")
    semantic_guard_model: str = Field(default="paraphrase-multilingual-MiniLM-L12-v2")

    @field_validator("chat_mode", mode="before")
    @classmethod
    def normalize_chat_mode(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        aliases = {
            "local": "ollama",
            "remote": "gemini",
        }
        normalized = aliases.get(normalized, normalized)
        if normalized not in {"gemini", "ollama", "mock"}:
            raise ValueError("CHAT_MODE must be one of: gemini, ollama, mock, remote, local")
        return normalized

    @field_validator("semantic_guard_db_path")
    @classmethod
    def resolve_db_path(cls, value: Path) -> Path:
        # Relative paths are anchored to the project, not to the current working directory,
        # so the seeding script and the chatbot always open the same database.
        return value if value.is_absolute() else PROJECT_ROOT / value

    @property
    def mode(self) -> str:
        return self.chat_mode.lower()

class GeminiConfig(BaseChatConfig):
    """Fields exclusive to the Gemini (remote) backend."""
    model_name: str = Field(default="gemini-2.5-flash")
    api_key: str

class OllamaConfig(BaseChatConfig):
    """Fields exclusive to the Ollama backend."""
    model_name: str = Field(default="llama3.2")
    base_url: str = Field(default="http://localhost:11434")

class MockConfig(BaseChatConfig):
    """Fields exclusive to the mock backend (canned replies, no model needed)."""
    model_name: str = Field(default="mock")

def load_config() -> BaseChatConfig:
    """Reads the CHAT_MODE first and returns the appropriate exclusive config."""
    base = BaseChatConfig()
    if base.mode == "gemini":
        return GeminiConfig()
    if base.mode == "ollama":
        return OllamaConfig()
    if base.mode == "mock":
        return MockConfig()
    raise ValueError(f"Unsupported chat mode: {base.mode}")
