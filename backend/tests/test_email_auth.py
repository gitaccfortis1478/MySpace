import httpx
import pytest
from fastapi.testclient import TestClient
from formaos.api import main as api

EMAIL = "home@example.org"
AGREED = {"terms_accepted": True, "privacy_accepted": True}
SIGNUP = dict(email=EMAIL, name="Home Owner", password="test-only-long-password", **AGREED)
VERIFY = dict(email=EMAIL, code="012345", **AGREED)


@pytest.fixture
def email(monkeypatch):
    store = api.SupabaseAuthStore("https://example.invalid", "fake", 1, lambda _: None)
    monkeypatch.setattr(api, "auth_store", store)
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "test")
    monkeypatch.setenv("MYSPACE_EMAIL_AUTH", "1")
    monkeypatch.setattr(api, "supabase_url", "https://example.invalid")
    calls = []

    def provider(url, *, json, headers, timeout):
        assert headers == {"apikey": "test"}
        calls.append(url)
        if url.endswith(("signup", "resend", "recover")):
            return httpx.Response(200, json={}, request=httpx.Request("POST", url))
        if json.get("type") == "recovery":
            calls.append("recovery")
        if json.get("token") == "999999":
            return httpx.Response(403, json={"error_code": "otp_expired"})
        user = dict(id="auth-id", email=EMAIL, email_confirmed_at="today" if json["email"] == EMAIL else None)
        return httpx.Response(200, json=dict(user=user, access_token="private-token"), request=httpx.Request("POST", url))

    def profile(identity_id, *, register):
        assert identity_id == "auth-id"
        assert register == calls[-1].endswith("/verify")
        return dict(id="myspace-id", email=EMAIL, name="Home Owner", location="", home_type="house", preferred_units="ft")

    monkeypatch.setattr(api.httpx, "post", provider)
    monkeypatch.setattr(store, "email_challenge", lambda *args: True)
    monkeypatch.setattr(store, "email_user", profile)
    monkeypatch.setattr(store, "create_session", lambda uid: "test-session")
    monkeypatch.setattr(store, "revoke", lambda token: None)
    with TestClient(api.app, headers={"Origin": api.FRONTEND_ORIGINS[0]}) as client:
        yield client, calls
    store._client.close()


def test_signup_and_verify(email):
    client, calls = email
    assert client.post("/api/auth/signup", json=SIGNUP).json() == {"status": "pending"}
    assert client.post("/api/auth/email/resend", json={"email": EMAIL}).status_code == 200
    assert client.post("/api/auth/email/verify", json={**VERIFY, "code": "999999"}).status_code == 400
    assert api.AUTH_COOKIE_NAME not in client.cookies
    result = client.post("/api/auth/email/verify", json=VERIFY)
    assert result.json()["user"]["id"] == "myspace-id"
    assert "private-token" not in result.text
    assert "httponly" in result.headers["set-cookie"].lower()
    assert client.cookies[api.AUTH_COOKIE_NAME] == "test-session"


def test_password_login_requires_confirmation(email):
    client, calls = email
    assert client.post("/api/auth/login", json={**SIGNUP, "email": "other@example.org"}).status_code == 403
    assert api.AUTH_COOKIE_NAME not in client.cookies
    assert client.post("/api/auth/login", json=SIGNUP).status_code == 200
    assert calls[-1].endswith("/token?grant_type=password")


def test_reject_before_provider(email, monkeypatch):
    client, calls = email
    assert client.post("/api/auth/signup", json={**SIGNUP, "terms_accepted": False}).status_code == 422
    assert client.post("/api/auth/signup", json=SIGNUP, headers={"Origin": "https://example.invalid"}).status_code == 403
    invalid = client.post("/api/auth/signup", json={**SIGNUP, "password": "secret"})
    assert invalid.status_code == 422 and "secret" not in invalid.text
    monkeypatch.delenv("MYSPACE_EMAIL_AUTH")
    assert client.post("/api/auth/login", json=SIGNUP).status_code == 410
    assert not calls


def test_recovery_requires_valid_code(email, monkeypatch):
    client, calls = email
    def update(url, *, headers, json, timeout):
        assert url.endswith("/auth/v1/user")
        assert headers["Authorization"] == "Bearer private-token"
        assert json == {"password": SIGNUP["password"]}
        calls.append("updated")
        return httpx.Response(200, json={}, request=httpx.Request("PUT", url))
    monkeypatch.setattr(api.httpx, "put", update)
    assert client.post("/api/auth/email/recover", json={"email": EMAIL}).status_code == 200
    data = dict(email=EMAIL, password=SIGNUP["password"], code="999999")
    assert client.post("/api/auth/email/reset", json=data).status_code == 400
    assert "updated" not in calls
    data["code"] = "012345"
    assert client.post("/api/auth/email/reset", json=data).json() == {"status": "reset"}
    assert calls[-2:] == ["recovery", "updated"]
    assert api.AUTH_COOKIE_NAME not in client.cookies


def test_server_limits_before_sending(email, monkeypatch):
    client, calls = email
    monkeypatch.setattr(api.auth_store, "email_challenge", lambda *args: False)
    for action, data in [("signup", SIGNUP), ("email/resend", VERIFY), ("email/verify", VERIFY),
                         ("email/recover", VERIFY), ("email/reset", {**VERIFY, **SIGNUP})]:
        assert client.post("/api/auth/" + action, json=data).status_code == 429
    assert not calls


def test_ineligible_email_has_generic_response_without_provider_call(email, monkeypatch):
    client, calls = email
    monkeypatch.setattr(api.auth_store, "email_challenge", lambda address, flow, op: op != "eligible")
    for path in ("signup", "email/resend", "email/recover"):
        assert client.post("/api/auth/" + path, json=SIGNUP).json() == {"status": "pending"}
    assert not calls


def test_config_needs_migrations_and_confirmation(email, monkeypatch):
    client, _ = email
    settings = {"external": {"email": True}, "mailer_autoconfirm": False}
    monkeypatch.setattr(api.httpx, "get", lambda url, **kwargs: httpx.Response(
        200, json=settings, request=httpx.Request("GET", url)))
    assert client.get("/api/auth/email/config").json() == {"enabled": True}
    settings["mailer_autoconfirm"] = True
    assert client.get("/api/auth/email/config").json() == {"enabled": False}
    settings["mailer_autoconfirm"] = False
    monkeypatch.setattr(api.auth_store, "email_challenge", lambda *args: False)
    assert client.get("/api/auth/email/config").json() == {"enabled": False}
