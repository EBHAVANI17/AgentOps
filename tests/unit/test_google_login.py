"""Google sign-in: token checks, state, account matching, sign-up, connect. Google itself is faked."""

from __future__ import annotations

import json
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app import shared_state
from app.security import google_login as g
from app.security import operator_auth

ORIGIN = {"Origin": "https://ops.example"}
BASE = "/api/v1/console/google"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeGoogle:
    def __init__(self):
        self.claims: dict = {}
        self.key, self.alg, self.kid = KEY, "RS256", "k1"
        self.status, self.sent = 200, None
        self.nonce = ""

    def post(self, url, data, timeout):
        assert url == g.TOKEN_URL
        self.sent = data
        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com", "aud": "client-1", "sub": "sub-1", "iat": now, "exp": now + 600,
            "email": "ann@gmail.com", "email_verified": True, "nonce": self.nonce, **self.claims,
        }
        token = jwt.encode(claims, self.key, algorithm=self.alg, headers={"kid": self.kid})
        body = {"id_token": token} if self.status == 200 else {"error": "invalid_grant"}
        return SimpleNamespace(status_code=self.status, json=lambda: body)

    def get(self, url, timeout):
        assert url == g.CERTS_URL
        jwk = {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())), "kid": "k1", "alg": "RS256"}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"keys": [jwk]})


@pytest.fixture()
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(g, "httpx", SimpleNamespace(post=fake.post, get=fake.get, HTTPError=g.httpx.HTTPError))
    g._certs.update(at=0.0, keys={})
    yield fake
    g._certs.update(at=0.0, keys={})


@pytest.fixture()
def client(monkeypatch, google):
    for name, value in {
        "AGENTOPS_DASHBOARD_AUTH": "on",
        "AGENTOPS_DASHBOARD_SESSION_SECRET": "s" * 40,
        "AGENTOPS_DASHBOARD_COOKIE_SECURE": "on",
        "AGENTOPS_DASHBOARD_USERS": "boss:" + operator_auth.hash_password("correct-horse-battery"),
        "AGENTOPS_GOOGLE_CLIENT_ID": "client-1",
        "AGENTOPS_GOOGLE_CLIENT_SECRET": "secret-1",
        "AGENTOPS_GOOGLE_USERS": "ann@gmail.com=boss",
        "AGENTOPS_PUBLIC_URL": "https://ops.example",
        "AGENTOPS_PUBLIC_SIGNUP": "off",
    }.items():
        monkeypatch.setenv(name, value)
    shared_state.use_backend(None)
    _clear()
    from app.main import app

    yield TestClient(app, base_url="https://ops.example", follow_redirects=False)
    _clear()


def _clear():
    for key in ("google-login:testclient", "google-signup:testclient", "http:ip:testclient"):
        shared_state.clear(key)


def _start(client, google, query=""):
    r = client.get(f"{BASE}/start{query}")
    assert r.status_code == 303
    params = {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}
    google.nonce = params.get("nonce", "")
    return params


def _finish(client, state):
    return client.get(f"{BASE}/callback", params={"code": "c0de", "state": state})


def _sign_in(client, google, query=""):
    return _finish(client, _start(client, google, query)["state"])


def _me(client):
    return client.get("/api/v1/console/me").json()["username"]


# ----------------------------------------------------------------- setup
@pytest.mark.parametrize(
    "name,value",
    [
        ("AGENTOPS_GOOGLE_CLIENT_ID", ""),
        ("AGENTOPS_GOOGLE_CLIENT_SECRET", ""),
        ("AGENTOPS_PUBLIC_URL", ""),
        ("AGENTOPS_PUBLIC_URL", "http://ops.example"),
        ("AGENTOPS_DASHBOARD_AUTH", "off"),
    ],
)
def test_off_unless_fully_set_up(client, monkeypatch, name, value):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    monkeypatch.setenv(name, value)
    assert client.get(BASE).json() == {"enabled": False}
    assert client.get(f"{BASE}/start").status_code == 404
    assert client.get(f"{BASE}/callback").status_code == 404


def test_render_address_is_used_when_no_public_url(client, monkeypatch, google):
    monkeypatch.setenv("AGENTOPS_PUBLIC_URL", "")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://x.onrender.com")
    assert _start(client, google)["redirect_uri"] == f"https://x.onrender.com{BASE}/callback"


# ----------------------------------------------------------------- the happy path
def test_mapped_google_user_signs_in(client, google):
    params = _start(client, google, "?next=/evals")
    assert params["scope"] == "openid email" and params["code_challenge_method"] == "S256"
    r = _finish(client, params["state"])
    assert r.status_code == 200 and "url=/evals" in r.text
    assert google.sent["code_verifier"] and google.sent["client_secret"] == "secret-1"
    cookies = r.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("agentops_session="))
    assert "HttpOnly" in session and "SameSite=strict" in session and "Secure" in session
    assert _me(client) == "boss"


def test_next_cannot_leave_the_site(client, google):
    r = _sign_in(client, google, "?next=https://evil.example")
    assert "url=/\"" in r.text and "evil" not in r.text


# ----------------------------------------------------------------- refusals
@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "someone-else"},
        {"iss": "https://evil.example"},
        {"exp": 1000},
        {"nonce": "different"},
        {"email_verified": False},
        {"email_verified": "true"},
        {"email": ""},
    ],
)
def test_bad_id_tokens_are_refused(client, google, claims):
    google.claims = claims
    r = _sign_in(client, google)
    assert "/login?google=" in r.text and _me(client) is None


def test_wrong_signature_unknown_key_and_hs256_are_refused(client, google):
    google.key = OTHER_KEY
    assert "google=failed" in _sign_in(client, google).text
    google.key, google.kid = KEY, "other"
    assert "google=failed" in _sign_in(client, google).text
    google.key, google.alg, google.kid = "x" * 40, "HS256", "k1"
    assert "google=failed" in _sign_in(client, google).text
    assert _me(client) is None


def test_state_must_match_this_browser(client, google):
    params = _start(client, google)
    assert "google=expired" in _finish(client, "guess").text
    _start(client, google)
    client.cookies.clear()
    assert "google=expired" in _finish(client, params["state"]).text
    assert google.sent is None and _me(client) is None


def test_state_cookie_is_used_once(client, google):
    params = _start(client, google)
    _finish(client, params["state"])
    client.cookies.delete("agentops_session")
    assert "google=expired" in _finish(client, params["state"]).text


def test_cancel_and_google_error(client, google):
    r = client.get(f"{BASE}/callback", params={"error": "access_denied"})
    assert "google=cancelled" in r.text
    google.status = 400
    assert "google=failed" in _sign_in(client, google).text


def test_env_mapping_needs_an_address_google_vouches_for(client, google, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GOOGLE_USERS", "ann@corp.example=boss")
    monkeypatch.setattr(g, "_db_account", lambda sub: None)
    google.claims = {"email": "ann@corp.example"}
    assert "google=no_account" in _sign_in(client, google).text
    google.claims = {"email": "ann@corp.example", "hd": "corp.example"}
    _sign_in(client, google)
    assert _me(client) == "boss"


def test_unknown_account_refused_when_signup_is_off(client, google, monkeypatch):
    monkeypatch.setattr(g, "_db_account", lambda sub: None)
    google.claims = {"email": "stranger@gmail.com", "sub": "s-x"}
    assert "google=no_account" in _sign_in(client, google).text
    assert _me(client) is None


def test_sealed_cookies_expire_and_keep_their_purpose(client):
    token = g.seal("pending", {"sub": "1"}, 60)
    assert g.unseal("pending", token)["sub"] == "1"
    assert g.unseal("state", token) is None
    assert g.unseal("pending", token[:-2] + "xx") is None
    assert g.unseal("pending", g.seal("pending", {}, -5)) is None
    assert operator_auth.read_operator_session(token) is None


def test_connect_needs_a_database_session(client, google):
    assert client.get(f"{BASE}/start?connect=true").headers["location"] == "/login"
    _sign_in(client, google)  # env user
    assert client.get(f"{BASE}/start?connect=true").headers["location"] == "/login"


def test_signup_needs_the_google_cookie_and_our_origin(client, monkeypatch):
    monkeypatch.setenv("AGENTOPS_PUBLIC_SIGNUP", "on")
    body = {"company_name": "Acme"}
    assert client.post(f"{BASE}/signup", json=body, headers=ORIGIN).status_code == 401
    assert client.post(f"{BASE}/signup", json=body, headers={"Origin": "https://evil.example"}).status_code == 403


# ----------------------------------------------------------------- with a database
@pytest.fixture()
def db():
    from sqlalchemy import text

    from app.security.tenancy import owner_transaction

    try:
        with owner_transaction() as conn:
            conn.execute(text("SELECT 1 FROM public.console_identities WHERE false"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"e2e5026 not available: {exc}")


def _user(name, password="password-twelve"):
    from app.security.tenancy import upsert_console_user

    tenant = f"tenant-{name}"
    upsert_console_user(name, operator_auth.hash_password(password), tenant_id=tenant, role="reviewer")
    return tenant


def _login(client, name, password="password-twelve"):
    return client.post("/api/v1/console/login", json={"username": name, "password": password}, headers=ORIGIN)


def test_new_person_signs_up_with_google(client, google, monkeypatch, db):
    monkeypatch.setenv("AGENTOPS_PUBLIC_SIGNUP", "on")
    tag = uuid4().hex[:8]
    google.claims = {"sub": f"new-{tag}", "email": f"zoe.{tag}@gmail.com"}
    assert "/signup?google=1" in _sign_in(client, google).text
    assert _me(client) is None
    assert client.get(f"{BASE}/pending").json() == {"email": f"zoe.{tag}@gmail.com"}
    r = client.post(f"{BASE}/signup", json={"company_name": f"Co {tag}"}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "admin" and r.json()["username"] == f"zoe.{tag}" == _me(client)
    status = client.get(BASE).json()
    assert status["email"] == f"zoe.{tag}@gmail.com" and status["can_disconnect"] is False
    assert client.post(f"{BASE}/disconnect", headers=ORIGIN).status_code == 400
    # Next time it goes straight in, even if the address on the Google account changed.
    client.cookies.clear()
    google.claims["email"] = f"renamed.{tag}@gmail.com"
    _sign_in(client, google)
    assert _me(client) == f"zoe.{tag}"


def test_signup_never_touches_an_account_with_the_same_name(client, google, monkeypatch, db):
    monkeypatch.setenv("AGENTOPS_PUBLIC_SIGNUP", "on")
    name = f"vic{uuid4().hex[:8]}"
    _user(name)
    google.claims = {"sub": f"att-{name}", "email": f"{name}@gmail.com"}
    _sign_in(client, google)
    r = client.post(f"{BASE}/signup", json={"company_name": "Same Name"}, headers=ORIGIN)
    assert r.status_code == 200 and r.json()["username"].startswith(f"{name}-")
    assert r.json()["tenant_id"] != f"tenant-{name}"
    client.cookies.clear()
    assert _login(client, name).status_code == 200


def test_connect_sign_in_and_disconnect(client, google, db):
    name = f"con{uuid4().hex[:8]}"
    tenant = _user(name)
    google.claims = {"sub": f"c-{name}", "email": f"{name}@gmail.com"}
    # Same email name, not connected: refused.
    assert "google=no_account" in _sign_in(client, google).text
    _login(client, name)
    assert client.get(BASE).json() == {"enabled": True, "can_connect": True, "email": None, "can_disconnect": False}
    assert "google=connected" in _sign_in(client, google, "?connect=true").text
    assert client.get(BASE).json()["email"] == f"{name}@gmail.com"

    client.cookies.clear()
    _sign_in(client, google)
    me = client.get("/api/v1/console/me").json()
    assert (me["username"], me["tenant_id"], me["role"]) == (name, tenant, "reviewer")

    # Someone else can't connect the same Google account.
    other = f"oth{uuid4().hex[:8]}"
    _user(other)
    client.cookies.clear()
    _login(client, other)
    assert "google=taken" in _sign_in(client, google, "?connect=true").text

    client.cookies.clear()
    _login(client, name)
    assert client.post(f"{BASE}/disconnect").status_code == 200
    client.cookies.clear()
    assert "google=no_account" in _sign_in(client, google).text


def test_suspended_workspace_cannot_sign_in(client, google, db):
    from sqlalchemy import text

    from app.security.tenancy import owner_transaction

    name = f"sus{uuid4().hex[:8]}"
    tenant = _user(name)
    google.claims = {"sub": f"s-{name}", "email": f"{name}@gmail.com"}
    g.link(name, g.GoogleIdentity(f"s-{name}", f"{name}@gmail.com"))
    with owner_transaction() as conn:
        conn.execute(text("UPDATE public.tenants SET status='suspended' WHERE tenant_id=:t"), {"t": tenant})
    assert "google=no_account" in _sign_in(client, google).text


def test_runtime_role_cannot_read_identities(db):
    from sqlalchemy import text
    from sqlalchemy.exc import ProgrammingError

    from app.db.config import create_runtime_engine

    with create_runtime_engine().connect() as conn, pytest.raises(ProgrammingError):
        conn.execute(text("SELECT * FROM public.console_identities"))


# ----------------------------------------------------------------- accounts can't be overwritten
def test_invite_cannot_take_over_an_existing_account(client, db):
    from app.security.invites import accept_invite, create_invite, preview_invite

    victim = f"own{uuid4().hex[:8]}"
    _user(victim)
    invite = create_invite(f"tenant-att-{victim}", role="admin", created_by="mallory")
    with pytest.raises(ValueError, match="already taken"):
        accept_invite(invite.token, victim, "attacker-password")
    assert _login(client, victim, "attacker-password").status_code == 401
    assert _login(client, victim).status_code == 200
    # The invite is still good for a new name.
    assert preview_invite(invite.token)["status"] == "open"
    assert accept_invite(invite.token, f"n{victim}", "password-twelve")["role"] == "admin"


def test_signup_cannot_join_an_existing_tenant(client, monkeypatch, db):
    from app.security.signup import register

    monkeypatch.setenv("AGENTOPS_PUBLIC_SIGNUP", "on")
    name = f"ten{uuid4().hex[:8]}"
    tenant = _user(name)
    with pytest.raises(ValueError, match="tenant id is already taken"):
        register(username=f"x{name}", password="password-twelve", company_name="Evil", tenant_id=tenant)


def test_every_console_button_function_is_registered():
    """onclick="..." only sees functions put on window; a missing one fails silently."""
    import re
    from pathlib import Path

    html = Path("app/static/index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'onclick="(?:event\.\w+\(\);\s*)?(\w+)\(', html))
    exported = set(re.findall(r"\w+", re.search(r"Object\.assign\(window, \{(.*?)\}\)", html, re.S).group(1)))
    assert "disconnectGoogle" in used and not used - exported
