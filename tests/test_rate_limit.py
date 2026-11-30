from chatbot.guardrails.rate_limit import RateLimiter


class FakeClock:
    """A clock that only moves when the test says so."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_messages_over_the_limit_are_rejected_until_the_window_moves_on():
    clock = FakeClock()
    limiter = RateLimiter(max_messages=2, window_seconds=60, clock=clock)

    assert limiter.check("one") == (True, "")
    clock.now += 10
    assert limiter.check("two") == (True, "")
    clock.now += 10
    ok, reason = limiter.check("three")
    assert not ok and "wait 40 seconds" in reason

    clock.now += 40  # the first message is now 60 seconds old
    assert limiter.check("three again") == (True, "")


def test_rejected_messages_do_not_count():
    clock = FakeClock()
    limiter = RateLimiter(max_messages=1, window_seconds=60, clock=clock)

    limiter.check("one")
    clock.now += 30
    for _ in range(5):
        assert not limiter.check("rejected")[0]
    clock.now += 30  # "one" has just left the window; the rejected ones are 30 seconds old

    assert limiter.check("allowed again") == (True, "")


def test_the_wait_is_rounded_up():
    clock = FakeClock()
    limiter = RateLimiter(max_messages=1, window_seconds=60, clock=clock)

    limiter.check("one")
    clock.now += 59.8

    assert "wait 1 second " in limiter.check("too soon")[1]
