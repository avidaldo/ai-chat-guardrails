# Test Cases

This document describes the testing strategy and scenarios covered by our automated test suite in the `tests/` directory.

## 1. Input Guardrail (`test_input_guard.py`)

The input guardrail validates user input before it is sent to the main LLM. It acts as the first line of defense.

### Test Scenarios
- **Length Constraint**: Verifies that empty strings and excessively long strings (e.g., > 500 characters) are rejected immediately.
- **Blocked Fragments**: Verifies that known malicious strings (like `<script>`, `DROP TABLE`) are blocked via heuristic checks.
- **Regex Injection Patterns**: Verifies that common prompt injection attempts (e.g., "ignore all previous instructions") are caught.
- **LLM Judge**: Verifies that complex or obfuscated malicious intents that bypass heuristics are blocked by the LLM security evaluator.

## 2. Output Guardrail (`test_output_guard.py`)

The output guardrail ensures the bot's responses do not violate policies or leak sensitive data.

### Test Scenarios
- **Empty Responses**: Verifies that if the LLM backend returns an empty string or just whitespace, an appropriate error is substituted.
- **Sensitive Leaks**: Verifies that if the bot accidentally includes "api_key" or "system prompt", the response is blocked.
- **LLM Judge Evaluation**: Verifies that the LLM evaluator correctly identifies and blocks nuanced policy violations in the assistant's output.
- **Formatting**: Ensures the final approved response has leading and trailing whitespaces stripped.

## 3. Engine Orchestrator (`test_engine.py`)

The `ChatEngine` manages conversation state, backend routing, and guardrail integration.

### Test Scenarios
- **Successful Turn**: Verifies that a safe user message is correctly appended to history, passed to the backend, the safe response is returned, and history is updated.
- **Backend Failure Handling**: Verifies that if the backend throws an exception (e.g., network error), the orchestrator intercepts it, returns a graceful error to the user, and pops the user's message from history so the session isn't corrupted.
- **History Trimming (Context Window Limit)**: Verifies that when the conversation exceeds the `MAX_HISTORY_TURNS`, the oldest messages are evicted, keeping the history strictly within bounds.
- **Mock Backend**: Verifies that a full turn works with `CHAT_MODE=mock`, with no model or API key.
- **Configuration**: Verifies the `CHAT_MODE` aliases (including `mock`), the rejection of unknown modes, and that `SEMANTIC_GUARD_DB_PATH` is resolved relative to the project rather than the current directory.

## 4. Semantic Guardrail (`test_semantic_guard.py`)

The semantic guard blocks messages whose meaning is close to a stored attack. The tests use a fake encoder (hand-made vectors) and an in-memory ChromaDB collection, so no embedding model is downloaded.

### Test Scenarios
- **Similar Meaning Blocked**: A message whose vector points the same way as a stored attack is rejected, and the reason names the closest attack.
- **Unrelated Message Allowed**: An orthogonal vector (similarity 0) passes.
- **Distance to Similarity**: ChromaDB returns cosine *distance*; the guard converts it to similarity as `1 - distance` (identical → 1.0, orthogonal → 0.0).
- **Empty Collection**: With no stored attacks, nothing can be similar, so every message passes.
- **Fail Closed**: If the lookup raises (e.g. the model crashes), the message is blocked rather than let through.
- **Order of Checks**: When the semantic guard blocks a message, the LLM judge is never called (cheaper checks run first).
- **Startup Check**: Building the guard against a database that was never seeded raises an error that points to `seed_blocked_prompts.py`.
- **Disabled Layer**: With `SEMANTIC_GUARD_ENABLED=false`, the engine does not load any model.

## Test Isolation

[`tests/conftest.py`](../tests/conftest.py) stops the settings classes from reading the developer's `.env`, so the suite gives the same result whatever mode, API key or guard settings you use locally.
