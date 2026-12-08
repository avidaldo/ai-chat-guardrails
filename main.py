"""
main.py

Entry point for the guardrailed chatbot.

Responsibilities of this file (and ONLY this file):
    - Load configuration using Pydantic Settings
    - Instantiate ChatEngine
    - Run the terminal conversation loop
"""

from pathlib import Path

from chatbot.config import load_config
from chatbot.engine import ChatEngine

ENV_FILE = Path(__file__).resolve().parent / ".env"

MISSING_ENV_HELP = """❌ Missing .env file.
   Copy one of the files in env-examples/ to .env, in this folder:
   ollama.env for a model served by Ollama, gemini.env for one of Google's Gemini models,
   or mock.env to try the guardrails without any model.
   Then edit .env and run the program again."""


def main() -> None:
    if not ENV_FILE.exists():
        print(MISSING_ENV_HELP)
        return

    # One message for anything that stops the start: a wrong setting, a missing package, a model server
    # that doesn't answer. The error's type and text say which.
    try:
        config = load_config()
        engine = ChatEngine(config)
        engine.check_connection()
    except Exception as error:
        print(f"❌ Could not start the chatbot. {type(error).__name__}: {error}")
        return

    print(f"\n🤖  Guardrailed Chatbot  |  Mode: {config.chat_mode.upper()}")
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
