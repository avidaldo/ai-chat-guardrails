from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"


def _read_prompt(filename: str) -> str:
    return (PROJECT_ROOT / "prompts" / filename).read_text(encoding="utf-8").strip()


class ChatConfig(BaseSettings):
    """
    The settings every backend shares, read from .env.

    Each backend reads its own settings (the model, a key...) in its own module: see chatbot/backends/.
    """
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    # Which backend answers. The list of valid modes is in one place, the table of chatbot/backends/factory.py.
    chat_mode: str
    system_prompt: str = Field(default_factory=lambda: _read_prompt("system.txt"))
    judge_system_prompt: str = Field(default_factory=lambda: _read_prompt("judge.txt"))
    max_history_turns: int = Field(default=10, ge=1)

    # How the model writes its answer. Each backend translates these into its provider's own parameters.
    temperature: float = Field(default=0.7)
    # Includes the thinking of a thinking model, which counts as output.
    max_output_tokens: int = Field(default=1024, ge=1)
    # A laptop without a graphics card can take a minute or more for a long answer.
    timeout_seconds: float = Field(default=120, gt=0)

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
        return str(value).strip().lower()

    @field_validator("semantic_guard_db_path")
    @classmethod
    def resolve_db_path(cls, value: Path) -> Path:
        # Relative paths are anchored to the project, not to the current working directory,
        # so the seeding script and the chatbot always open the same database.
        return value if value.is_absolute() else PROJECT_ROOT / value


def load_config() -> ChatConfig:
    return ChatConfig()
