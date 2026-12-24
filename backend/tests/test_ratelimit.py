from app.ratelimit import RateLimiter


def test_blocks_after_the_limit_and_recovers():
    now = [0.0]
    limiter = RateLimiter(limit=2, seconds=60, clock=lambda: now[0])
    assert [limiter.allow("ip") for _ in range(3)] == [True, True, False]
    now[0] = 61
    assert limiter.allow("ip")


def test_visitors_are_counted_separately():
    limiter = RateLimiter(limit=1, seconds=60)
    assert limiter.allow("a") and limiter.allow("b")


def test_old_visitors_are_forgotten():
    now = [0.0]
    limiter = RateLimiter(limit=1, seconds=60, clock=lambda: now[0])
    for number in range(50):
        limiter.allow(str(number))
    now[0] = 200
    limiter.allow("new")
    assert len(limiter) == 1
