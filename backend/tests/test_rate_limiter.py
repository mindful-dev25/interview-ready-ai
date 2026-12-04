"""Tests for the per-IP limit on starting analyses."""

from fakes import RESUME_TEXT

from app.core.rate_limiter import RateLimiter

ANALYSIS = {"job_text": "We are hiring a Software Engineer.", "resume_text": RESUME_TEXT}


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


def test_analysis_is_refused_with_429_once_the_limit_is_reached(client, analysis_rate_limiter):
    analysis_rate_limiter.limit = 2
    for _ in range(2):
        assert client.post("/api/analysis", json=ANALYSIS).status_code == 200

    response = client.post("/api/analysis", json=ANALYSIS)

    assert response.status_code == 429
    assert 3540 <= int(response.headers["Retry-After"]) <= 3600
    assert response.json()["detail"] == "You have started too many analyses for now. Try again in 60 minutes."


def test_streamed_and_plain_analyses_share_one_limit(client, analysis_rate_limiter):
    analysis_rate_limiter.limit = 2
    assert client.post("/api/analysis", json=ANALYSIS).status_code == 200
    assert client.post("/api/analysis/stream", json=ANALYSIS).status_code == 200

    assert client.post("/api/analysis/stream", json=ANALYSIS).status_code == 429
    assert client.post("/api/analysis", json=ANALYSIS).status_code == 429


def test_reading_a_saved_analysis_is_not_limited(client, analysis_rate_limiter):
    analysis_rate_limiter.limit = 1
    session_id = client.post("/api/analysis", json=ANALYSIS).json()["session_id"]

    for _ in range(5):
        assert client.get(f"/api/analysis/{session_id}").status_code == 200
