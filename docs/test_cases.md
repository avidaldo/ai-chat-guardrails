# Test Cases

This document describes the testing strategy and scenarios covered by our automated test suite in the `tests/` directory.

## 1. Input Guardrail (`test_input_guard.py`)

The input guardrail validates user input before it is sent to the main LLM. It acts as the first line of defense.

### Test Scenarios
- **Length Constraint**: Verifies that empty strings and strings longer than the limit are rejected immediately. The limit is a parameter (`MAX_INPUT_CHARS` from `.env`, default 500).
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
- **History Trimming (Context Window Limit)**: Verifies that the oldest turns are dropped as whole units (question + answer together), so the history always starts with a user message and the model receives at most `MAX_HISTORY_TURNS` previous turns plus the new question.
- **Judge Failure**: If the judge backend raises, the message is blocked and never reaches the main backend (fail closed).
- **Judge Switch**: With `LLM_JUDGE_ENABLED=false`, no judge backend is created.
- **Length Limit from Settings**: `max_input_chars` from the settings reaches the input guard.
- **Mock Backend**: Verifies that a full turn works with `CHAT_MODE=mock`, with no model or API key.
- **Usage Limit**: Messages over `MAX_MESSAGES_PER_MINUTE` are rejected before any guard runs: they reach neither the judge nor the model.
- **Cut Answers**: An answer that stopped at the length limit is shown with a notice, and stored in the history as the model wrote it, without the notice.
- **Limits Below One**: `MAX_MESSAGES_PER_MINUTE`, `MAX_INPUT_CHARS` or `MAX_HISTORY_TURNS` set to 0 are rejected when the settings are loaded.
- **Configuration**: Verifies that `CHAT_MODE` is required and read without case or surrounding spaces, and that `SEMANTIC_GUARD_DB_PATH` is resolved relative to the project rather than the current directory.

## 4. Judge Verdicts (`test_judge.py`)

The judge answers in free text, so reading it is a check of its own.

### Test Scenarios
- **Safe Answers**: exactly `SAFE`, in any case, with surrounding spaces and a final full stop allowed, lets the text through.
- **Unsafe Answers**: `UNSAFE: reason` blocks and keeps the reason; a bare `UNSAFE` blocks with "no reason given".
- **Anything Else Fails Closed**: an empty reply, an error message, a mock echo, answers that only begin like a verdict (*SAFETY VIOLATION…*, *Safely put, this is UNSAFE*, *UNSAFELY worded*), and `SAFE` followed by anything else (*SAFE, it is a greeting*, *SAFE: UNSAFE*, a second verdict on the next line) all block.
- **Delimiters**: the evaluated text is wrapped in `<text>` tags in the judge prompt.

## 5. Semantic Guardrail (`test_semantic_guard.py`)

The semantic guard blocks messages whose meaning is close to a stored attack. The tests use a fake encoder (hand-made vectors) and an in-memory ChromaDB collection, so no embedding model is downloaded. They are skipped when ChromaDB is not installed (a `pip install -r requirements.txt` without the semantic extra).

### Test Scenarios
- **Similar Meaning Blocked**: A message whose vector points the same way as a stored attack is rejected, and the reason names the closest attack.
- **Unrelated Message Allowed**: An orthogonal vector (similarity 0) passes.
- **Distance to Similarity**: ChromaDB returns cosine *distance*; the guard converts it to similarity as `1 - distance` (identical → 1.0, orthogonal → 0.0).
- **Empty Collection**: With no stored attacks, nothing can be similar, so every message passes.
- **Fail Closed**: If the lookup raises (e.g. the model crashes), the message is blocked rather than let through.
- **Order of Checks**: When the semantic guard blocks a message, the LLM judge is never called (cheaper checks run first).
- **Startup Check**: Building the guard against a database that was never seeded raises an error that points to `seed_blocked_prompts.py`.
- **Disabled Layer**: With `SEMANTIC_GUARD_ENABLED=false`, the engine does not load any model.

## 6. Backends (`test_backend.py`)

Each backend is tested with a stand-in for its provider's client that records each request, so no server and no key are needed.

### Test Scenarios
- **The Ollama Request**: The system prompt goes first, followed by the conversation, with the model, thinking turned off, and the temperature and the length limit under Ollama's own names (`num_predict` for the length).
- **The Gemini Request**: The history arrives in Gemini's roles (`model` for the assistant's turns), the system prompt goes in the request's settings, with the length limit, and no temperature is sent.
- **Cut Answers**: An answer that stopped at the length limit (`done_reason == "length"` in Ollama, `MAX_TOKENS` in Gemini) is returned as written, and the backend records that it was cut.
- **Blocked by Gemini**: When Gemini's own safety filters block the conversation, the backend returns an empty answer, which the output guard then blocks.
- **The Factory**: `CHAT_MODE` picks the backend from the factory's table; Ollama needs no setting but the mode; an unknown mode (including the old `model`) is rejected with the list of valid ones.
- **The Judge's Settings**: The judge is built with temperature 0 and its own length limit, whatever the chatbot's own settings are.

## 7. Usage Limit (`test_rate_limit.py`)

The limiter receives a fake clock that moves only when the test says so, so no test waits a minute.

### Test Scenarios
- **The Window**: Messages over the limit are rejected, with the seconds left to wait, until the oldest message leaves the one-minute window.
- **Rejected Messages**: Messages the limiter rejects don't count towards the limit: after the first accepted message leaves the window, a new one is accepted although rejected attempts are still inside it. (A message the limiter accepts counts even if a later guard blocks it.)
- **Rounding**: The seconds to wait are rounded up, so the message never says "wait 0 seconds".

## Test Isolation

[`tests/conftest.py`](../tests/conftest.py) stops the settings classes from reading the developer's `.env`, so the suite gives the same result whatever mode, API key or guard settings you use locally.
