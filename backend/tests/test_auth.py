"""The shared app password: signing in, the session cookie, and the routes it guards."""

import time

import jwt
import pytest
from fakes import RESUME_TEXT

from app.api.routes.auth import SESSION_COOKIE, _signing_key
from app.config import settings

PASSWORD = "correct horse battery staple"
SESSION_SECRET = "a-test-session-secret-that-is-long-enough"


def session_cookie(key=None, **claims) -> str:
    now = int(time.time())
    payload = {"iss": "interview-ready-ai", "sub": "app", "iat": now, "exp": now + 60}
    return jwt.encode({**payload, **claims}, key or _signing_key(), algorithm="HS256")


def analyze(client, headers=None):
    return client.post(
        "/api/analysis", json={"job_text": "We are hiring.", "resume_text": RESUME_TEXT}, headers=headers or {}
    )


def sign_in(client, password=PASSWORD):
    return client.post("/api/auth/sign-in", json={"password": password})


@pytest.fixture
def password(client, monkeypatch) -> None:
    """Turn on the app password."""
    monkeypatch.setattr(settings, "app_password", PASSWORD)
    monkeypatch.setattr(settings, "session_secret", SESSION_SECRET)
    monkeypatch.setattr(settings, "app_env", "local")


def test_without_a_password_everything_is_open(client):
    assert client.get("/api/auth").json() == {"sign_in_required": False, "signed_in": False}
    assert analyze(client).status_code == 200
    assert sign_in(client, "anything").status_code == 404


def test_with_a_password_api_calls_need_a_sign_in(client, password):
    assert client.get("/api/auth").json() == {"sign_in_required": True, "signed_in": False}
    assert client.get("/api/health").status_code == 200

    refused = analyze(client)
    assert refused.status_code == 401
    assert refused.json()["detail"] == "Enter the app password to continue."
    assert client.get("/api/report/anything").status_code == 401


def test_the_right_password_signs_in(client, password):
    response = sign_in(client)

    assert response.status_code == 200
    assert response.json() == {"sign_in_required": True, "signed_in": True}
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    for attribute in ("httponly", "path=/api", "samesite=lax", "max-age=604800"):
        assert attribute in cookie
    assert "secure" not in cookie  # local development runs over plain http

    # The browser now sends the cookie with every call.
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
    assert analyze(client).status_code == 401


@pytest.mark.parametrize(
    "cookie",
    [
        pytest.param(lambda: session_cookie(key="someone-elses-signing-key-that-is-long-enough"), id="forged"),
        pytest.param(lambda: session_cookie(iat=int(time.time()) - 120, exp=int(time.time()) - 60), id="expired"),
        pytest.param(lambda: session_cookie(iss="somewhere-else"), id="from another issuer"),
        pytest.param(lambda: "not-a-token", id="not a JWT"),
    ],
)
def test_a_bad_session_cookie_is_refused(client, password, cookie):
    headers = {"Cookie": f"{SESSION_COOKIE}={cookie()}"}

    assert analyze(client, headers).status_code == 401
    assert client.get("/api/auth", headers=headers).json()["signed_in"] is False


def test_a_good_session_cookie_is_accepted(client, password):
    assert analyze(client, {"Cookie": f"{SESSION_COOKIE}={session_cookie()}"}).status_code == 200


def test_changing_the_password_signs_everyone_out(client, password, monkeypatch):
    assert sign_in(client).status_code == 200
    assert analyze(client).status_code == 200

    monkeypatch.setattr(settings, "app_password", "a new password")

    assert analyze(client).status_code == 401


def test_sign_out_ends_the_session(client, password):
    assert sign_in(client).status_code == 200
    assert analyze(client).status_code == 200

    response = client.post("/api/auth/sign-out")

    assert response.status_code == 200
    assert response.json()["signed_in"] is False
    assert analyze(client).status_code == 401


def test_a_refused_call_still_carries_cors_headers(client, password):
    response = client.get("/api/report/anything", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["access-control-allow-credentials"] == "true"
