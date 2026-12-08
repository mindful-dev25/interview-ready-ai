"""Tests for the sliding-window limiter that slows down password guessing."""

from app.core.rate_limiter import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_hits_up_to_the_limit_then_says_how_long_to_wait():
    clock = FakeClock()
    limiter = RateLimiter(limit=2, window_seconds=60, clock=clock)

    assert limiter.hit("1.2.3.4") is None
    clock.now += 10
    assert limiter.hit("1.2.3.4") is None
    clock.now += 5
    assert limiter.hit("1.2.3.4") == 45  # The first hit leaves the window 60 s after it was made.


def test_a_hit_is_allowed_again_once_the_oldest_leaves_the_window():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("1.2.3.4")

    clock.now += 59
    assert limiter.hit("1.2.3.4") is not None
    clock.now += 1
    assert limiter.hit("1.2.3.4") is None


def test_refused_hits_do_not_extend_the_wait():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("1.2.3.4")
    for _ in range(5):
        clock.now += 10
        limiter.hit("1.2.3.4")

    clock.now += 10
    assert limiter.hit("1.2.3.4") is None


def test_each_address_has_its_own_count():
    limiter = RateLimiter(limit=1, window_seconds=60, clock=FakeClock())

    assert limiter.hit("1.2.3.4") is None
    assert limiter.hit("5.6.7.8") is None
    assert limiter.hit("1.2.3.4") is not None


def test_a_limit_of_zero_allows_everything():
    limiter = RateLimiter(limit=0, window_seconds=60, clock=FakeClock())

    assert all(limiter.hit("1.2.3.4") is None for _ in range(100))


def test_idle_addresses_are_forgotten():
    clock = FakeClock()
    limiter = RateLimiter(limit=5, window_seconds=60, clock=clock)
    for address in ("1.1.1.1", "2.2.2.2", "3.3.3.3"):
        limiter.hit(address)

    clock.now += 61
    limiter.hit("4.4.4.4")

    assert set(limiter._hits) == {"4.4.4.4"}


def test_wait_peeks_without_recording_a_hit():
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)

    assert limiter.wait("1.2.3.4") is None
    assert limiter.wait("1.2.3.4") is None
    limiter.hit("1.2.3.4")
    clock.now += 20
    assert limiter.wait("1.2.3.4") == 40


def test_clear_forgets_an_address():
    limiter = RateLimiter(limit=1, window_seconds=60, clock=FakeClock())
    limiter.hit("1.2.3.4")

    limiter.clear("1.2.3.4")

    assert limiter.hit("1.2.3.4") is None
