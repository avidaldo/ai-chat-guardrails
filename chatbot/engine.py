"""
engine.py

The central orchestrator of the chatbot.

This module is the only one that imports from all the others. Everything else
is isolated: guardrails don't know about backends, backends don't know about
each other, and main.py only knows about this module.

Message flow for each turn:
    user input
        ↓
    [rate_limiter.check()]    ← reject if the conversation sent too many messages in the last minute
        ↓ (if ok)
    [input_guard.validate()]  ← reject if unsafe (rules, optional semantic guard, optional LLM judge)
        ↓ (if ok)
    history.append(user message)
        ↓
    [backend.get_response()]  ← call the LLM (local or remote)
        ↓
    [output_guard.validate()] ← reject if response is problematic
        ↓ (if ok)
    history.append(assistant message)
        ↓
    return response to caller (main.py)

If the backend call raises an exception (network error, model not found…),
or if the output guardrail blocks the response, the user's message is removed
from history so the next turn starts from a clean state.
"""

from chatbot.config import ChatConfig
from chatbot.backends.factory import create_backend, create_judge_backend
from chatbot.guardrails import input_guard, output_guard
from chatbot.guardrails.rate_limit import RateLimiter
from chatbot.guardrails.semantic_guard import SemanticGuard

# Shown after an answer that reached MAX_OUTPUT_TOKENS, because a cut answer looks like a complete one.
CUT_NOTICE = "[The answer was cut: it reached the maximum length.]"


class ChatEngine:
    """
    Manages a complete conversation session.

    This class is the heart of the application. It holds the conversation
    state (history) and runs every message through the full pipeline:
    guardrails → backend → guardrails.

    One ChatEngine instance = one conversation session.
    To start a new conversation, create a new ChatEngine (or call history.clear()).
    """

    def __init__(self, config: ChatConfig) -> None:
        self.config = config
        # History is a list of {"role": ..., "content": ...} dicts: "user" for the user's messages,
        # "assistant" for the model's answers. A backend whose provider uses other names translates them.
        self.history: list[dict] = []
        self.rate_limiter = RateLimiter(config.max_messages_per_minute)
        self.backend = create_backend(config)
        self.judge_backend = create_judge_backend(config) if config.llm_judge_enabled else None
        # Built once here, not per message: loading an embedding model takes seconds.
        self.semantic_guard = SemanticGuard.from_config(config) if config.semantic_guard_enabled else None

    def check_connection(self) -> None:
        """Verify the backend is reachable. Raises on failure."""
        self.backend.ping()

    def _trim_history(self) -> None:
        """
        Discards the oldest complete turns once history reaches the configured turn limit.

        Why this matters:
            LLMs have a "context window" — a maximum number of tokens they can
            process in a single call. Sending the full history of a long conversation
            can exceed that limit (and increases API cost for remote models).

            1 turn = 1 user message + 1 assistant message = 2 list entries.
            It is called *before* the new user message is appended, when history holds only
            complete turns, so trimming an even number of entries never splits a turn: the
            history always starts with a user message, as chat APIs expect. The new message
            then makes max_history_turns previous turns + 1 question.
        """
        max_messages = self.config.max_history_turns * 2
        if len(self.history) > max_messages:
            # Slice from the end: keep the most recent complete turns
            self.history = self.history[-max_messages:]

    def chat(self, user_input: str) -> str:
        """
        Processes one user message and returns the chatbot's response string.

        This method never raises exceptions — it catches all errors from the
        backend and returns a user-friendly error message instead. This keeps
        the calling code (main.py) simple.

        Returns:
            The bot's response, or an error/warning message prefixed with
            ⚠️ (guardrail rejection) or ❌ (backend/network error).
        """

        def ask_judge(prompt: str) -> str:
            judge_history = [{"role": "user", "content": prompt}]
            try:
                return self.judge_backend.get_response(judge_history)
            except Exception as exc:
                # Not a verdict, so parse_verdict() blocks the message: the check fails closed.
                return f"judge error: {exc}"

        llm_judge = ask_judge if self.judge_backend else None

        # ── STEP 0: USAGE LIMIT ─────────────────────────────────────────────
        # First and cheapest: a message over the limit costs nothing, not even the other checks.
        ok, reason = self.rate_limiter.check(user_input)
        if not ok:
            return f"⚠️  {reason}"

        # ── STEP 1: INPUT GUARDRAIL ─────────────────────────────────────────
        semantic_check = self.semantic_guard.check if self.semantic_guard else None
        ok, reason = input_guard.validate(user_input, llm_judge, semantic_check, self.config.max_input_chars)
        if not ok:
            return f"⚠️  {reason}"

        # ── STEP 2: ADD TO HISTORY ───────────────────────────────────────────
        self._trim_history()
        self.history.append({"role": "user", "content": user_input})

        # ── STEP 3: CALL THE BACKEND ─────────────────────────────────────────
        try:
            raw = self.backend.get_response(self.history)
        except Exception as exc:
            self.history.pop()
            return f"❌  Error connecting to the model: {exc}"

        # ── STEP 4: OUTPUT GUARDRAIL ─────────────────────────────────────────
        ok, result = output_guard.validate(raw, llm_judge)
        if not ok:
            self.history.pop()
            return f"⚠️  {result}"

        # ── STEP 5: SAVE RESPONSE AND RETURN ────────────────────────────────
        self.history.append({"role": "assistant", "content": result})
        if self.backend.last_answer_was_cut:
            # Shown to the user, but kept out of the history: the model never wrote it.
            return f"{result}\n{CUT_NOTICE}"
        return result
