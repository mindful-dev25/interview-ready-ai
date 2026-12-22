"""Tests for the size limits on what a request may contain."""

import pytest

from app.api.input_limits import MAX_REQUEST_BYTES
from app.core.limits import (
    MAX_ANSWER_CHARS,
    MAX_JOB_TEXT_CHARS,
    MAX_RESUME_CHARS,
    MAX_REVIEWER_NOTES_CHARS,
)
from app.schemas import AnalysisStatus, SessionState


@pytest.mark.parametrize("path", ["/api/analysis", "/api/analysis/stream"])
@pytest.mark.parametrize(
    ("field", "limit", "label"),
    [("resume_text", MAX_RESUME_CHARS, "resume text"), ("job_text", MAX_JOB_TEXT_CHARS, "job text")],
)
def test_analysis_refuses_text_over_the_limit_without_using_an_analysis(
    client, analysis_limit, path, field, limit, label
):
    before = client.get("/api/auth").json()["usage"]["analyses"]["remaining"]

    response = client.post(path, json={"job_text": "A job.", field: "x" * (limit + 1)})

    assert response.status_code == 422
    assert response.json() == {"detail": f"Too long: {label} can have at most {limit:,} characters."}
    assert client.get("/api/auth").json()["usage"]["analyses"]["remaining"] == before


def test_analysis_accepts_text_at_the_limit(client):
    response = client.post(
        "/api/analysis", json={"job_text": "j" * MAX_JOB_TEXT_CHARS, "resume_text": "r" * MAX_RESUME_CHARS}
    )

    assert response.status_code == 200


def test_review_and_revision_refuse_text_over_the_limit(client):
    ids = {"session_id": "s", "answer_id": "a1"}

    edited = client.post(
        "/api/review", json={**ids, "action": "edit", "edited_answer": "x" * (MAX_ANSWER_CHARS + 1)}
    )
    revised = client.post("/api/revision", json={**ids, "reviewer_notes": "x" * (MAX_REVIEWER_NOTES_CHARS + 1)})

    assert edited.status_code == revised.status_code == 422
    assert "edited answer" in edited.json()["detail"]
    assert "reviewer notes" in revised.json()["detail"]


def test_other_validation_errors_keep_the_standard_format(client):
    response = client.post("/api/review", json={"session_id": "s"})

    assert response.status_code == 422
    assert {error["type"] for error in response.json()["detail"]} == {"missing"}


@pytest.mark.parametrize("path", ["/api/analysis", "/api/resume/extract"])
def test_an_oversized_request_is_refused_and_readable_by_the_browser(client, path):
    response = client.post(path, content=b"x" * (MAX_REQUEST_BYTES + 1), headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 413
    assert "larger than 6 MB" in response.json()["detail"]
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


@pytest.mark.parametrize(
    ("path", "content_type"),
    [("/api/analysis", "application/json"), ("/api/resume/extract", "multipart/form-data; boundary=b")],
)
def test_an_oversized_request_that_declares_no_length_is_cut_off(client, path, content_type):
    sent = 0

    def chunks():
        nonlocal sent
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'
        while sent < 2 * MAX_REQUEST_BYTES:
            sent += 1024 * 1024
            yield b"x" * 1024 * 1024

    response = client.post(path, content=chunks(), headers={"Content-Type": content_type})

    assert response.status_code == 413
    assert "larger than 6 MB" in response.json()["detail"]


def test_a_session_saved_before_the_limits_still_loads():
    saved = {
        "session_id": "old",
        "status": AnalysisStatus.needs_review,
        "request": {"job_text": "x" * (MAX_JOB_TEXT_CHARS + 1), "resume_text": "x" * (MAX_RESUME_CHARS + 1)},
    }

    assert len(SessionState.model_validate(saved).request.resume_text) == MAX_RESUME_CHARS + 1
