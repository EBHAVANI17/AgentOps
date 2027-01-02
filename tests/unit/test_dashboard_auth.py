"""Operator login for the consoles (/, /evals, /architecture, /api/v1/live/*, /api/v1/evals/*)."""

import time
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.evals import store as store_mod
from app.evals.store import EvalStore
from app.main import app
from app.security import operator_auth
from app.security.operator_auth import SESSION_COOKIE, hash_password, verify_password

PASSWORDS = {"alice": "correct horse battery", "bob": "another long passphrase"}
HASHES = {name: hash_password(pw) for name, pw in PASSWORDS.items()}


def _users_env(**hashes: str) -> str:
    return ",".join(f"{name}:{h}" for name, h in hashes.items())


@pytest.fixture(autouse=True)
def auth_on(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    monkeypatch.setenv("AGENTOPS_ENABLE_LIVE_DASHBOARD", "true")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", _users_env(**HASHES))
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "s" * 40)
    operator_auth.reset_login_throttle()
    previous = store_mod.get_store()
    store_mod.set_store(EvalStore(tmp_path / "store.json"))
    yield
    store_mod.set_store(previous)
    operator_auth.reset_login_throttle()


def _client(user: str | None = None) -> TestClient:
    c = TestClient(app)
    if user:
        r = c.post("/api/v1/console/login", json={"username": user, "password": PASSWORDS[user]})
        assert r.status_code == 200, r.text
    return c


# ---------------------------------------------------------------- hashing
def test_password_hash_roundtrip_and_rules():
    h = HASHES["alice"]
    assert h.startswith("scrypt$") and PASSWORDS["alice"] not in h
    assert verify_password(PASSWORDS["alice"], h)
    assert not verify_password("wrong password!!", h)
    assert not verify_password(PASSWORDS["alice"], "scrypt$garbage")
    assert hash_password(PASSWORDS["alice"]) != h  # salted
    with pytest.raises(ValueError):
        hash_password("short")


# ---------------------------------------------------------------- locked by default
@pytest.mark.parametrize("path", ["/", "/evals", "/architecture"])
def test_pages_redirect_to_login(path):
    r = _client().get(path, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == f"/login?next={path}"


@pytest.mark.parametrize("path", ["/api/v1/live/scenarios", "/api/v1/live/runs", "/api/v1/evals/dataset", "/api/v1/evals/experiments"])
def test_console_apis_need_a_session(path):
    assert _client().get(path).status_code == 401


def test_login_page_served_and_next_is_restricted():
    c = _client()
    assert "AgentOps console" in c.get("/login").text
    signed_in = _client("alice")
    r = signed_in.get("/login?next=https://evil.example", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"


# ---------------------------------------------------------------- sign-in
def test_login_sets_strict_httponly_cookie_and_unlocks_everything():
    c = TestClient(app)
    r = c.post("/api/v1/console/login", json={"username": "Alice", "password": PASSWORDS["alice"]})
    assert r.status_code == 200 and r.json()["username"] == "alice"
    cookie = r.headers["set-cookie"].lower()
    assert SESSION_COOKIE in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/v1/console/me").json() == {
        "auth_enabled": True,
        "username": "alice",
        "tenant_id": None,
        "role": None,
        "demo": False,
        "can_change_password": False,
        "accounts_configured": True,
    }
    assert c.get("/evals").status_code == 200
    assert c.get("/api/v1/live/scenarios").status_code == 200


@pytest.mark.parametrize("user,pw", [("alice", "not the password"), ("mallory", "whatever long pw")])
def test_wrong_credentials_rejected_the_same_way(user, pw):
    r = TestClient(app).post("/api/v1/console/login", json={"username": user, "password": pw})
    assert r.status_code == 401 and r.json()["detail"] == "Wrong username or password."
    assert SESSION_COOKIE not in r.headers.get("set-cookie", "")


def test_lockout_after_repeated_failures():
    c = TestClient(app)
    for _ in range(operator_auth.MAX_FAILURES - 1):
        assert c.post("/api/v1/console/login", json={"username": "bob", "password": "nope nope nope"}).status_code == 401
    assert c.post("/api/v1/console/login", json={"username": "bob", "password": "nope nope nope"}).status_code == 429
    locked = c.post("/api/v1/console/login", json={"username": "bob", "password": PASSWORDS["bob"]})
    assert locked.status_code == 429 and locked.headers["retry-after"]


def test_no_accounts_configured_is_explained(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", "")
    monkeypatch.setattr(operator_auth, "accounts_configured", lambda: False)
    r = TestClient(app).post("/api/v1/console/login", json={"username": "alice", "password": PASSWORDS["alice"]})
    assert r.status_code == 503
    detail = r.json()["detail"]
    assert "create_dashboard_user.py" in detail or "create_tenant_user.py" in detail


# ---------------------------------------------------------------- session integrity
def test_tampered_cookie_rejected():
    c = _client("alice")
    token = c.cookies.get(SESSION_COOKIE)
    body, sig = token.split(".")
    forged = operator_auth._b64(operator_auth._unb64(body).replace(b'"alice"', b'"bobby"')) + "." + sig
    c.cookies.clear()
    c.cookies.set(SESSION_COOKIE, forged)
    assert c.get("/api/v1/live/scenarios").status_code == 401


def test_session_expires(monkeypatch):
    c = _client("alice")
    later = time.time() + operator_auth.session_hours() * 3600 + 5
    monkeypatch.setattr(operator_auth.time, "time", lambda: later)
    assert c.get("/api/v1/live/scenarios").status_code == 401


def test_password_change_ends_old_sessions(monkeypatch):
    c = _client("alice")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", _users_env(alice=hash_password("a brand new password"), bob=HASHES["bob"]))
    assert c.get("/api/v1/live/scenarios").status_code == 401


def test_removed_user_loses_access(monkeypatch):
    c = _client("alice")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USERS", _users_env(bob=HASHES["bob"]))
    assert c.get("/api/v1/live/scenarios").status_code == 401


def test_logout_clears_session():
    c = _client("alice")
    assert c.post("/api/v1/console/logout").status_code == 204
    assert c.get("/api/v1/live/scenarios").status_code == 401


def test_cross_site_write_refused():
    c = _client("alice")
    body = {"config_name": "baseline"}
    assert c.post("/api/v1/evals/experiments", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/v1/evals/experiments", json=body, headers={"Origin": "http://testserver"}).status_code == 201


# ---------------------------------------------------------------- identity flows into actions
def _approval_run(c: TestClient) -> str:
    r = c.post("/api/v1/live/run", json={
        "agent_id": "agent-deploy", "tenant_id": f"t-auth-{uuid4().hex[:8]}", "roles": ["admin"],
        "action": "critical:rotate_keys", "resource": "kms://prod", "target_region": "us-east-1",
        "payload": "rotate keys", "require_approval": True,
    })
    assert r.status_code == 200 and r.json()["final_state"] == "AWAITING_APPROVAL"
    return r.json()["approval_id"]


def test_quorum_needs_two_different_signed_in_operators():
    alice, bob = _client("alice"), _client("bob")
    approval_id = _approval_run(alice)
    url = f"/api/v1/live/approvals/{approval_id}/sign"

    spoof = alice.post(url, json={"approver_id": "bob", "signature": "sig-x-ok"})
    assert spoof.status_code == 403

    first = alice.post(url, json={"signature": "sig-alice-ok"})
    assert first.status_code == 200 and first.json()["approvals_collected"] == ["alice"]
    assert first.json()["final_state"] == "AWAITING_APPROVAL"
    assert alice.post(url, json={"signature": "sig-alice-ok"}).status_code == 400  # same person twice

    second = bob.post(url, json={"signature": "sig-bob-ok"})
    assert second.status_code == 200
    assert second.json()["final_state"] == "COMPLETED"
    assert sorted(second.json()["approvals_collected"]) == ["alice", "bob"]


def test_eval_review_records_the_reviewer():
    c = _client("bob")
    exp = c.post("/api/v1/evals/experiments", json={"config_name": "baseline"}).json()
    r = c.post(f"/api/v1/evals/experiments/{exp['id']}/reviews/normal-analysis", json={"human_verdict": "pass"})
    assert r.status_code == 200 and r.json()["review"]["reviewer"] == "bob"


# ---------------------------------------------------------------- switches
def test_auth_off_keeps_consoles_open(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    c = _client()
    assert c.get("/evals").status_code == 200
    assert c.get("/api/v1/live/scenarios").status_code == 200
    assert c.get("/login", follow_redirects=False).status_code == 303
    assert c.get("/api/v1/console/me").json()["auth_enabled"] is False


def test_consoles_off_hides_login_too(monkeypatch):
    monkeypatch.setenv("AGENTOPS_ENABLE_LIVE_DASHBOARD", "false")
    c = _client()
    assert c.get("/login").status_code == 404
    assert c.post("/api/v1/console/login", json={"username": "alice", "password": PASSWORDS["alice"]}).status_code == 404


def test_console_stylesheet_is_public_but_follows_the_console_switch(monkeypatch):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "on")
    c = TestClient(app)
    r = c.get("/assets/console.css")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/css")
    assert "--blue" in r.text
    for page in ("index.html", "evals.html", "login.html"):
        assert "/assets/console.css" in (Path(__file__).resolve().parents[2] / "app" / "static" / page).read_text(encoding="utf-8")
    monkeypatch.setenv("AGENTOPS_ENABLE_LIVE_DASHBOARD", "false")
    assert c.get("/assets/console.css").status_code == 404
