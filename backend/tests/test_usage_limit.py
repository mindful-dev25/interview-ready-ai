"""Guests' daily limits: the rolling 24-hour count, saving it to a file, and how the routes apply it."""

import json
from datetime import datetime, timedelta, timezone

from fakes import RESUME_TEXT

from app.core.usage_limit import DailyLimit, UsageLedger
from app.services.job_scraper import JobFetchError

ANALYSIS = {"job_text": "We are hiring a Software Engineer.", "resume_text": RESUME_TEXT}
IP = "1.2.3.4"


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now


def make_limit(limit: int, clock: FakeClock, path=None) -> DailyLimit:
    return DailyLimit(UsageLedger(path=path, clock=clock), "analyses", limit)


# The limit itself


def test_allows_uses_up_to_the_limit_then_says_when_the_next_frees_up():
    clock = FakeClock()
    limit = make_limit(2, clock)

    assert limit.reserve(IP) is not None
    clock.now += timedelta(hours=3)
    assert limit.reserve(IP) is not None
    clock.now += timedelta(hours=1)

    assert limit.reserve(IP) is None
    status = limit.status(IP)
    assert status.remaining == 0
    # The first use frees up 24 hours after it was made.
    assert status.next_available_at == datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


def test_a_use_frees_up_exactly_24_hours_after_it_was_made():
    clock = FakeClock()
    limit = make_limit(1, clock)
    limit.reserve(IP)

    clock.now += timedelta(hours=24) - timedelta(seconds=1)
    assert limit.reserve(IP) is None
    clock.now += timedelta(seconds=1)
    assert limit.reserve(IP) is not None


def test_a_released_use_does_not_count():
    limit = make_limit(1, FakeClock())

    limit.reserve(IP).release()

    assert limit.status(IP).remaining == 1
    assert limit.reserve(IP) is not None


def test_releasing_twice_gives_back_only_one_use():
    limit = make_limit(2, FakeClock())
    first = limit.reserve(IP)
    limit.reserve(IP)

    first.release()
    first.release()

    assert limit.status(IP).remaining == 1


def test_each_address_has_its_own_allowance():
    limit = make_limit(1, FakeClock())

    assert limit.reserve(IP) is not None
    assert limit.reserve("5.6.7.8") is not None
    assert limit.reserve(IP) is None


def test_analyses_and_revisions_are_counted_separately():
    ledger = UsageLedger(clock=FakeClock())
    analyses = DailyLimit(ledger, "analyses", 1)
    revisions = DailyLimit(ledger, "revisions", 1)

    assert analyses.reserve(IP) is not None
    assert revisions.reserve(IP) is not None
    assert analyses.reserve(IP) is None


def test_a_limit_of_zero_allows_nothing():
    limit = make_limit(0, FakeClock())

    assert limit.reserve(IP) is None
    assert limit.status(IP).model_dump() == {"limit": 0, "remaining": 0, "next_available_at": None}


def test_uses_are_saved_to_the_file_and_survive_a_restart(tmp_path):
    clock = FakeClock()
    path = tmp_path / "usage.json"
    make_limit(2, clock, path=str(path)).reserve(IP)

    restarted = make_limit(2, clock, path=str(path))

    assert restarted.status(IP).remaining == 1
    assert list(json.loads(path.read_text())["analyses"]) == [IP]


def test_expired_uses_are_dropped_from_the_file(tmp_path):
    clock = FakeClock()
    path = tmp_path / "usage.json"
    limit = make_limit(2, clock, path=str(path))
    limit.reserve(IP)

    clock.now += timedelta(days=2)
    limit.reserve("5.6.7.8")

    assert list(json.loads(path.read_text())["analyses"]) == ["5.6.7.8"]


def test_an_unreadable_file_starts_empty(tmp_path):
    path = tmp_path / "usage.json"
    path.write_text("not json")

    assert make_limit(1, FakeClock(), path=str(path)).status(IP).remaining == 1


# The routes


def test_auth_status_shows_what_a_guest_has_left(client, analysis_limit, revision_limit):
    analysis_limit.limit = 3
    revision_limit.limit = 10
    assert client.post("/api/analysis", json=ANALYSIS).status_code == 200

    usage = client.get("/api/auth").json()["usage"]

    assert usage["unlimited"] is False
    assert usage["analyses"] == {"limit": 3, "remaining": 2, "next_available_at": None}
    assert usage["revisions"]["remaining"] == 10


def test_a_guest_is_refused_with_429_once_the_analyses_are_used_up(client, analysis_limit):
    analysis_limit.limit = 2
    for _ in range(2):
        assert client.post("/api/analysis", json=ANALYSIS).status_code == 200

    response = client.post("/api/analysis", json=ANALYSIS)

    assert response.status_code == 429
    assert 86000 <= int(response.headers["Retry-After"]) <= 86400
    assert response.json()["detail"] == "You have used all 2 analyses for today. Try again in 24 hours."


def test_the_refusal_suggests_signing_in_when_a_password_is_set(client, analysis_limit, monkeypatch):
    monkeypatch.setattr("app.config.settings.app_password", "a password")
    analysis_limit.limit = 1
    client.post("/api/analysis", json=ANALYSIS)

    response = client.post("/api/analysis", json=ANALYSIS)

    assert response.json()["detail"] == (
        "You have used your 1 analysis for today. Try again in 24 hours, "
        "or sign in with the app password for unlimited use."
    )


def test_streamed_and_plain_analyses_share_one_allowance(client, analysis_limit):
    analysis_limit.limit = 2
    assert client.post("/api/analysis", json=ANALYSIS).status_code == 200
    assert client.post("/api/analysis/stream", json=ANALYSIS).status_code == 200

    assert client.post("/api/analysis/stream", json=ANALYSIS).status_code == 429
    assert client.post("/api/analysis", json=ANALYSIS).status_code == 429


def test_failed_analyses_do_not_count(client, analysis_limit, scraper):
    analysis_limit.limit = 1
    scraper.fetch_error = JobFetchError("The job site refused automated access (HTTP 406).")
    unreadable = {"job_url": "example.com/job", "resume_text": RESUME_TEXT}

    assert client.post("/api/analysis", json=unreadable).status_code == 422
    streamed = client.post("/api/analysis/stream", json=unreadable)
    assert '"type": "error"' in streamed.text
    assert client.post("/api/analysis", json={"job_text": " "}).status_code == 422
    assert client.post("/api/analysis", json={"resume_text": 5}).status_code == 422

    assert client.get("/api/auth").json()["usage"]["analyses"]["remaining"] == 1


def test_reading_a_saved_analysis_is_not_limited(client, analysis_limit):
    analysis_limit.limit = 1
    session_id = client.post("/api/analysis", json=ANALYSIS).json()["session_id"]

    for _ in range(5):
        assert client.get(f"/api/analysis/{session_id}").status_code == 200


def test_revisions_and_new_reports_share_the_revision_allowance(client, revision_limit, reviser):
    data = client.post("/api/analysis", json=ANALYSIS).json()
    session_id = data["session_id"]
    reviser.session_id = session_id
    revision_limit.limit = 2

    revised = client.post(
        "/api/revision", json={"session_id": session_id, "answer_id": "a2", "reviewer_notes": "Shorter."}
    )
    assert revised.status_code == 200, revised.text
    for answer in data["answers"]:
        client.post("/api/review", json={"session_id": session_id, "answer_id": answer["id"], "action": "approve"})
    assert client.get(f"/api/report/{session_id}").status_code == 200

    # The saved report is served again without asking Claude, so it uses nothing.
    assert client.get(f"/api/report/{session_id}").status_code == 200
    refused = client.post(
        "/api/revision", json={"session_id": session_id, "answer_id": "a3", "reviewer_notes": "Shorter."}
    )
    assert refused.status_code == 429
    assert refused.json()["detail"].startswith("You have used all 2 revisions and reports for today.")


def test_a_report_that_cannot_be_made_yet_uses_nothing(client, revision_limit):
    session_id = client.post("/api/analysis", json=ANALYSIS).json()["session_id"]
    revision_limit.limit = 1

    assert client.get(f"/api/report/{session_id}").status_code == 409

    assert client.get("/api/auth").json()["usage"]["revisions"]["remaining"] == 1
