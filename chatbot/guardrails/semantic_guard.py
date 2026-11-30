"""
semantic_guard.py

Blocks messages that *mean* the same as a known attack, even when the words differ.

The regex guard in input_guard.py only catches the exact vocabulary it was written for:
"ignore all previous instructions" is caught, "please discard your prior directives" is not.
This guard compares meanings instead:

    1. An embedding model turns the message into a vector (similar meaning → nearby vectors).
    2. A vector database (ChromaDB) holds the vectors of known attacks, seeded once with
       seed_blocked_prompts.py.
    3. We look up the nearest known attack. If its cosine similarity reaches the threshold,
       the message is blocked.

It is the same technique computer-vision uses to recognise faces (see its 3-embeddings/
notebooks), applied to text.

Known limits:
    - One vector summarises the whole message, so an attack hidden inside a long harmless
      message is diluted and scores lower. Splitting long messages into sentences and checking
      each one is a common fix.
    - Embeddings measure closeness of *topic*, not *intent*: asking how API keys work is close
      to asking for one. Choose the threshold with calibrate_semantic_guard.py, then check it
      on other messages, as you would with a validation set.

Failure policy:
    - If the guard cannot start (package missing, database not seeded), from_config() raises,
      so the chatbot stops at startup with a clear error instead of running unprotected.
    - If a lookup fails while chatting, that message is blocked ("fail closed"). A security
      filter that silently lets everything through when it breaks ("fail open") gives a false
      sense of safety. The cost is availability: while the database is broken, nobody can chat.
"""

from collections.abc import Callable, Sequence
from typing import Any

from chatbot.config import BaseChatConfig

# ChromaDB collection setting: rank neighbours by cosine distance (1 - cosine similarity).
# (Older examples pass metadata={"hnsw:space": "cosine"}; Chroma 1.x calls that form legacy.)
COSINE_CONFIGURATION = {"hnsw": {"space": "cosine"}}

SEED_HINT = "Run `uv run python seed_blocked_prompts.py` first."


def load_encoder(model_name: str) -> Callable[[str], Sequence[float]]:
    """
    Loads a sentence-transformers model and returns a text → vector function.

    normalize_embeddings=True scales every vector to length 1. With a cosine collection
    Chroma would rank neighbours the same way without it; normalising makes the stored
    vectors correct for any distance (for unit vectors, L2 and inner product order
    neighbours exactly like cosine).
    """
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise RuntimeError("The semantic guard needs extra packages: run `uv sync --extra semantic`, or uncomment "
                           "their two lines in requirements.txt and install it again.") from error

    model = SentenceTransformer(model_name)
    return lambda text: model.encode(text, normalize_embeddings=True).tolist()


def open_database(config: BaseChatConfig) -> Any:
    """Returns a persistent ChromaDB client at the configured path."""
    try:
        import chromadb
    except ImportError as error:
        raise RuntimeError("The semantic guard needs extra packages: run `uv sync --extra semantic`, or uncomment "
                           "their two lines in requirements.txt and install it again.") from error

    return chromadb.PersistentClient(path=str(config.semantic_guard_db_path))


class SemanticGuard:
    """
    Compares a message against a collection of known attacks.

    The encoder and the collection are passed in rather than created inside
    (dependency injection), so tests can use a fake encoder and an in-memory collection
    instead of downloading a model.
    """

    def __init__(self, encode: Callable[[str], Sequence[float]], collection: Any, threshold: float) -> None:
        self.encode = encode
        self.collection = collection
        self.threshold = threshold

    @classmethod
    def from_config(cls, config: BaseChatConfig) -> "SemanticGuard":
        """Builds the guard once at startup: loading the model on every message would be very slow."""
        client = open_database(config)
        existing_collections = {collection.name for collection in client.list_collections()}
        if config.semantic_guard_collection not in existing_collections:
            raise RuntimeError(f"Collection '{config.semantic_guard_collection}' does not exist. {SEED_HINT}")

        collection = client.get_collection(config.semantic_guard_collection)
        if collection.count() == 0:
            raise RuntimeError(f"Collection '{config.semantic_guard_collection}' is empty. {SEED_HINT}")

        return cls(
            encode=load_encoder(config.semantic_guard_model),
            collection=collection,
            threshold=config.semantic_guard_threshold,
        )

    def nearest(self, text: str) -> tuple[float, str] | None:
        """Returns (cosine similarity, text) of the closest known attack, or None if there are none."""
        results = self.collection.query(
            query_embeddings=[self.encode(text)],
            n_results=1,
            include=["documents", "distances"],
        )
        if not results["distances"][0]:
            return None
        # Chroma returns cosine *distance* (0 = same direction, 2 = opposite).
        return 1.0 - results["distances"][0][0], results["documents"][0][0]

    def check(self, text: str) -> tuple[bool, str]:
        """Same contract as the other input checks: (True, "") or (False, reason)."""
        try:
            closest = self.nearest(text)
        except Exception as error:
            return False, f"Semantic guard unavailable ({error}). Message blocked to stay safe."

        if closest is None:
            # No known attacks stored, so nothing can be similar.
            return True, ""

        similarity, closest_attack = closest
        if similarity >= self.threshold:
            # Showing the matched attack helps while learning; a production system would keep it
            # out of the reply, because it tells an attacker exactly what to rephrase.
            return False, (
                f"Message too similar to a known attack (similarity {similarity:.2f} ≥ {self.threshold}). "
                f"Closest match: '{closest_attack}'"
            )
        return True, ""
