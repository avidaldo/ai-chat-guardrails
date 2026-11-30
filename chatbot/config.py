from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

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
    max_history_turns: int = Field(default=10, ge=1)

    # Usage limits: every message costs model calls, so the input and the number of messages are bounded.
    # ge=1: pydantic rejects 0 or a negative value at startup, with a message that names the setting.
    max_input_chars: int = Field(default=500, ge=1)
    max_messages_per_minute: int = Field(default=10, ge=1)

    # LLM-as-a-judge layer: one extra model call to check each input and each output.
    llm_judge_enabled: bool = Field(default=True)

    # Semantic guardrail (optional layer; needs `uv sync --extra semantic`, or the two commented lines of
    # requirements.txt).
    semantic_guard_enabled: bool = Field(default=False)
    semantic_guard_threshold: float = Field(default=0.60)
    semantic_guard_db_path: Path = Field(default=Path("chroma_db"))
    semantic_guard_collection: str = Field(default="blocked_prompts")
    semantic_guard_model: str = Field(default="paraphrase-multilingual-MiniLM-L12-v2")

    @field_validator("chat_mode", mode="before")
    @classmethod
    def normalize_chat_mode(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if normalized not in {"model", "mock"}:
            raise ValueError(
                "CHAT_MODE must be 'model' (a local or hosted model: see .env.local.example and "
                ".env.remote.example) or 'mock'"
            )
        return normalized

    @field_validator("semantic_guard_db_path")
    @classmethod
    def resolve_db_path(cls, value: Path) -> Path:
        # Relative paths are anchored to the project, not to the current working directory,
        # so the seeding script and the chatbot always open the same database.
        return value if value.is_absolute() else PROJECT_ROOT / value

    @property
    def mode(self) -> str:
        return self.chat_mode


class ModelConfig(BaseChatConfig):
    """A model behind a chat-completions endpoint: a local one served by Ollama, or a hosted one."""
    base_url: str = Field(default="http://localhost:11434/v1")
    model_name: str = Field(default="qwen3.5:2b")
    # Ollama ignores the key, but the client refuses to start without one.
    api_key: str = Field(default="not-needed")
    # Model-specific: "none" turns thinking off where the model allows it. An empty REASONING_EFFORT= sends nothing,
    # so the model uses its default; deleting the line instead gives this default, "none".
    reasoning_effort: str | None = Field(default="none")
    temperature: float = Field(default=0.7)
    # Includes the thinking of a thinking model, which counts as output.
    max_output_tokens: int = Field(default=1024, ge=1)
    # A laptop without a graphics card can take a minute or more for a long answer.
    timeout_seconds: float = Field(default=120, gt=0)


class MockConfig(BaseChatConfig):
    """Fields exclusive to the mock backend (canned replies, no model needed)."""
    model_name: str = Field(default="mock")


def load_config() -> BaseChatConfig:
    """Reads the CHAT_MODE first and returns the appropriate exclusive config."""
    base = BaseChatConfig()
    if base.mode == "model":
        return ModelConfig()
    return MockConfig()
