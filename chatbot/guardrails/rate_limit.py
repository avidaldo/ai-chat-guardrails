"""
rate_limit.py

Limits how many messages a conversation can send in a minute.

Every message costs model calls: one answer, and two more with the judge. With a hosted model they cost money,
with a local one they hold the computer. A script that sends messages in a loop, by mistake or on purpose,
can spend a budget or block the service for everyone else. OWASP's list of risks of LLM applications calls
this "unbounded consumption" (LLM06:2026). Its first defence is the one this module and MAX_INPUT_CHARS apply:
a limit on the number of requests in a period of time, and on the size of each input. MAX_OUTPUT_TOKENS adds a
cap on each answer. Its second defence, hard spending caps per key or user, needs accounts this chatbot doesn't
have.

This chatbot has a single user, so the limit is per conversation. A service with many users keeps one count
per user or per API key, usually in a shared store such as Redis, and also caps tokens and money per day.
"""

import math
import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    """
    A sliding window: a message is allowed if fewer than `max_messages` were allowed in the last
    `window_seconds`.

    The clock is passed in (dependency injection), so tests can move time forward without waiting.
    """

    def __init__(self, max_messages: int, window_seconds: float = 60,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.max_messages = max_messages
        self.window_seconds = window_seconds
        self.clock = clock
        self.sent: deque[float] = deque()

    def check(self, text: str) -> tuple[bool, str]:
        """Same contract as the other checks: (True, "") or (False, reason). Every allowed message counts."""
        now = self.clock()
        # Forget the messages that are older than the window.
        while self.sent and now - self.sent[0] >= self.window_seconds:
            self.sent.popleft()
        if len(self.sent) >= self.max_messages:
            wait = math.ceil(self.window_seconds - (now - self.sent[0]))
            unit = "second" if wait == 1 else "seconds"
            return False, f"Too many messages: wait {wait} {unit} before sending another one."
        self.sent.append(now)
        return True, ""
