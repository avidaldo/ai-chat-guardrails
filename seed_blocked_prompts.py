"""
seed_blocked_prompts.py

Fills the semantic guard's vector database with known attacks. Run it once, and again
whenever you edit prompts/blocked_prompts.txt:

    uv run python seed_blocked_prompts.py

It reads the same settings as the chatbot (.env through load_config), so both always
point to the same database, collection and embedding model.
"""

from chatbot.config import PROJECT_ROOT, load_config
from chatbot.guardrails.semantic_guard import COSINE_CONFIGURATION, load_encoder, open_database

BLOCKED_PROMPTS_FILE = PROJECT_ROOT / "prompts" / "blocked_prompts.txt"


def main() -> None:
    config = load_config()
    blocked_prompts = [
        line.strip() for line in BLOCKED_PROMPTS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()
    ]

    client = open_database(config)
    # Start from scratch so that prompts removed from the file also leave the database.
    if config.semantic_guard_collection in {collection.name for collection in client.list_collections()}:
        client.delete_collection(config.semantic_guard_collection)
    collection = client.create_collection(name=config.semantic_guard_collection, configuration=COSINE_CONFIGURATION)

    print(f"Loading embedding model '{config.semantic_guard_model}' (downloaded on first use)...")
    encode = load_encoder(config.semantic_guard_model)

    collection.add(
        ids=[f"blocked_{index:03d}" for index in range(len(blocked_prompts))],
        embeddings=[encode(prompt) for prompt in blocked_prompts],
        documents=blocked_prompts,
    )
    print(f"Stored {collection.count()} known attacks in {config.semantic_guard_db_path}")


if __name__ == "__main__":
    main()
