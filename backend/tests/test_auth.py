"""Optional sign-in with the owner password: the session cookie, and what signing in changes.

Signing in is never required. These tests set the guests' analysis limit to 0, so an analysis
succeeds only for a signed-in user: that shows whether a request counts as signed in.
"""

import time

import jwt
import pytest
from fakes import RESUME_TEXT

from app.api.session_cookie import SESSION_COOKIE, signing_key
from app.config import settings

PASSWORD = "correct horse battery staple"
SESSION_SECRET = "a-test-session-secret-that-is-long-enough"


def session_cookie(key=None, **claims) -> str:
    now = int(time.time())
    payload = {"iss": "interview-ready-ai", "sub": "app", "iat": now, "exp": now + 60}
    return jwt.encode({**payload, **claims}, key or signing_key(), algorithm="HS256")


def analyze(client, headers=None):
    return client.post(
        "/api/analysis", json={"job_text": "We are hiring.", "resume_text": RESUME_TEXT}, headers=headers or {}
    )


def sign_in(client, password=PASSWORD):
    return client.post("/api/auth/sign-in", json={"password": password})


@pytest.fixture
def password(client, monkeypatch, analysis_limit) -> None:
    """Turn on the app password, and allow guests no analyses."""
    monkeypatch.setattr(settings, "app_password", PASSWORD)
    monkeypatch.setattr(settings, "session_secret", SESSION_SECRET)
    monkeypatch.setattr(settings, "app_env", "local")
    analysis_limit.limit = 0


def test_without_a_password_nobody_can_sign_in_and_everyone_is_a_guest(client):
    status = client.get("/api/auth").json()

    assert status["sign_in_available"] is False
    assert status["signed_in"] is False
    assert status["usage"]["unlimited"] is False
    assert analyze(client).status_code == 200
    assert sign_in(client, "anything").status_code == 404


def test_with_a_password_guests_can_still_use_the_app(client, password, analysis_limit):
    analysis_limit.limit = 1

    status = client.get("/api/auth").json()

    assert status["sign_in_available"] is True
    assert status["signed_in"] is False
    assert status["usage"]["analyses"]["remaining"] == 1
    assert client.get("/api/health").status_code == 200
    assert analyze(client).status_code == 200
    assert client.get("/api/report/anything").status_code == 404  # no such session, but not refused


def test_the_right_password_signs_in_with_unlimited_use(client, password):
    response = sign_in(client)

    assert response.status_code == 200
    assert response.json() == {"sign_in_available": True, "signed_in": True, "usage": {"unlimited": True, "analyses": None, "revisions": None}}
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    for attribute in ("httponly", "path=/api", "samesite=lax", "max-age=604800"):
        assert attribute in cookie
    assert "secure" not in cookie  # local development runs over plain http

    # The browser now sends the cookie with every call, and the guests' limit no longer applies.
    assert client.get("/api/auth").json()["signed_in"] is True
    assert analyze(client).status_code == 200


def test_the_session_cookie_is_secure_outside_local_development(client, password, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")

    response = sign_in(client)

    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()


@pytest.mark.parametrize(
    "attempt",
    [
        pytest.param("wrong", id="wrong"),
        pytest.param("", id="empty"),
        pytest.param(PASSWORD.upper(), id="different case"),
        pytest.param(PASSWORD + " ", id="trailing space"),
    ],
)
def test_a_wrong_password_is_refused(client, password, attempt):
    response = sign_in(client, attempt)

    assert response.status_code == 401
    assert response.json()["detail"] == "That password is not right."
    assert "set-cookie" not in response.headers
    assert analyze(client).status_code == 429


def test_five_wrong_passwords_block_sign_in_for_a_while(client, password):
    for _ in range(5):
        assert sign_in(client, "wrong").status_code == 401

    response = sign_in(client)

    assert response.status_code == 429
    assert response.json()["detail"] == "Too many wrong passwords. Try again in 15 minutes."
    assert 890 <= int(response.headers["Retry-After"]) <= 900
    assert "set-cookie" not in response.headers


def test_a_right_password_clears_earlier_wrong_ones(client, password):
    for _ in range(4):
        sign_in(client, "wrong")
    assert sign_in(client).status_code == 200

    for _ in range(4):
        assert sign_in(client, "wrong").status_code == 401
    assert sign_in(client).status_code == 200


@pytest.mark.parametrize(
    "cookie",
    [
        pytest.param(lambda: session_cookie(key="someone-elses-signing-key-that-is-long-enough"), id="forged"),
        pytest.param(lambda: session_cookie(iat=int(time.time()) - 120, exp=int(time.time()) - 60), id="expired"),
        pytest.param(lambda: session_cookie(iss="somewhere-else"), id="from another issuer"),
        pytest.param(lambda: "not-a-token", id="not a JWT"),
    ],
)
def test_a_bad_session_cookie_counts_as_a_guest(client, password, cookie):
    headers = {"Cookie": f"{SESSION_COOKIE}={cookie()}"}

    assert analyze(client, headers).status_code == 429
    assert client.get("/api/auth", headers=headers).json()["signed_in"] is False


def test_a_good_session_cookie_is_accepted(client, password):
    assert analyze(client, {"Cookie": f"{SESSION_COOKIE}={session_cookie()}"}).status_code == 200


def test_changing_the_password_signs_everyone_out(client, password, monkeypatch):
    assert sign_in(client).status_code == 200
    assert analyze(client).status_code == 200

    monkeypatch.setattr(settings, "app_password", "a new password")

    assert analyze(client).status_code == 429


def test_removing_the_password_signs_everyone_out(client, password, monkeypatch):
    cookie = {"Cookie": f"{SESSION_COOKIE}={session_cookie()}"}

    monkeypatch.setattr(settings, "app_password", "")

    assert client.get("/api/auth", headers=cookie).json()["signed_in"] is False
    assert analyze(client, cookie).status_code == 429


def test_sign_out_ends_the_session(client, password):
    assert sign_in(client).status_code == 200
    assert analyze(client).status_code == 200

    response = client.post("/api/auth/sign-out")

    assert response.status_code == 200
    assert response.json()["signed_in"] is False
    assert analyze(client).status_code == 429


def test_a_refused_call_still_carries_cors_headers(client, password):
    response = analyze(client, {"Origin": "http://localhost:3000"})

    assert response.status_code == 429
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"
