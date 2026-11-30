"""
main.py

Entry point for the guardrailed chatbot.

Responsibilities of this file (and ONLY this file):
    - Load configuration using Pydantic Settings
    - Instantiate ChatEngine
    - Run the terminal conversation loop
"""

from pathlib import Path

from pydantic import ValidationError

from chatbot.config import load_config
from chatbot.engine import ChatEngine


PROJECT_ROOT = Path(__file__).resolve().parent


def _print_config_error(error: Exception) -> None:
    if isinstance(error, ValidationError):
        missing_chat_mode = any(issue["loc"] == ("chat_mode",) for issue in error.errors())
        if missing_chat_mode and not (PROJECT_ROOT / ".env").exists():
            print("❌ Configuration error: missing .env file.")
            print("   Copy .env.local.example to .env for a local model (Ollama),")
            print("   .env.remote.example for a hosted one (Gemini),")
            print("   or .env.mock.example to try the guardrails without any model.")
            print("   Then edit .env and run the program again.")
            return

    print(f"❌ Configuration error: {error}")

def main() -> None:

    try:
        config = load_config()
    except Exception as e:
        _print_config_error(e)
        return

    try:
        engine = ChatEngine(config)
    except Exception as e:
        print(f"❌ Could not start the chatbot: {e}")
        return

    try:
        engine.check_connection()
    except Exception as e:
        print(f"❌ Could not use the model: {e}")
        return

    print(f"\n🤖  Guardrailed Chatbot  |  Mode: {config.mode.upper()}")
    print("    Type 'exit' to quit.\n")

    while True:

        # ── Get user input ─────────────────────────────────────────
        try:
            user_input = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBot: Goodbye!")
            break

        if not user_input:
            continue

        if user_input.lower() in {"exit", "quit", "bye"}:
            print("Bot: Goodbye!")
            break

        # ── Get bot response ─────────────────────────────────────────
        response = engine.chat(user_input)
        print(f"\nBot: {response}\n")

if __name__ == "__main__":
    main()
