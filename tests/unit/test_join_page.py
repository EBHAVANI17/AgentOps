"""Invited people join from a link: /join page, link format, Google join."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.unit.test_google_login import (  # noqa: F401  (fixtures)
    BASE, ORIGIN, _finish, _login, _me, _user, client, db, google,
)
from app.security import google_login as g
from app.security.invites import create_invite, join_path, preview_invite


def _invite(role="reviewer", **kw):
    return create_invite(f"tenant-join-{uuid4().hex[:8]}", role=role, created_by="ann", **kw)


def _google_join(client, google, token):
    r = client.post(f"{BASE}/join", json={"token": token}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    from urllib.parse import parse_qs, urlsplit

    query = parse_qs(urlsplit(r.json()["url"]).query)
    google.nonce = query["nonce"][0]
    assert token not in r.json()["url"]
    return _finish(client, query["state"][0])


def test_page_is_public_and_the_token_stays_after_the_hash(client):
    r = client.get("/join")
    assert r.status_code == 200 and r.headers["referrer-policy"] == "no-referrer"
    assert join_path("abc") == "/join#abc"


@pytest.mark.parametrize(
    "public,render,expected",
    [("https://a.example/", "https://r.example", "https://a.example"),
     ("", "https://r.example", "https://r.example"), ("", "", "http://127.0.0.1:8010")],
)
def test_email_links_use_the_real_address(monkeypatch, public, render, expected):
    from app.notify.email import public_base_url

    monkeypatch.setenv("AGENTOPS_PUBLIC_URL", public)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", render)
    assert public_base_url() == expected


def test_google_join_is_off_or_refused_from_other_sites(client, monkeypatch):
    evil = {"Origin": "https://evil.example"}
    assert client.post(f"{BASE}/join", json={"token": "x" * 20}, headers=evil).status_code == 403
    monkeypatch.setenv("AGENTOPS_GOOGLE_CLIENT_ID", "")
    assert client.post(f"{BASE}/join", json={"token": "x" * 20}, headers=ORIGIN).status_code == 404


def test_invite_email_has_the_link(client, monkeypatch, db):  # noqa: F811
    sent = []
    monkeypatch.setattr("app.notify.email.send_email", lambda to, subject, body: sent.append(body))
    inv = _invite(email="bob@example.com")
    assert f"https://ops.example/join#{inv.token}" in sent[0]


def test_join_with_google(client, google, db):  # noqa: F811
    tag = uuid4().hex[:8]
    google.claims = {"sub": f"j-{tag}", "email": f"bob.{tag}@gmail.com"}
    inv = _invite()
    r = _google_join(client, google, inv.token)
    assert "url=/\"" in r.text
    me = client.get("/api/v1/console/me").json()
    assert (me["username"], me["tenant_id"], me["role"]) == (f"bob.{tag}", inv.tenant_id, "reviewer")
    with pytest.raises(LookupError):
        preview_invite(inv.token)
    assert client.post(f"{BASE}/join", json={"token": inv.token}, headers=ORIGIN).status_code == 404

    # The same Google account can't take a second invite, and that invite stays open.
    second = _invite(role="admin")
    client.cookies.clear()
    assert "google=has_account" in _google_join(client, google, second.token).text
    assert _me(client) is None and preview_invite(second.token)["status"] == "open"


def test_invite_revoked_while_at_google(client, google, db):  # noqa: F811
    from app.security.invites import revoke_invite

    google.claims = {"sub": f"rv-{uuid4().hex}", "email": f"r{uuid4().hex[:8]}@gmail.com"}
    inv = _invite()
    start = client.post(f"{BASE}/join", json={"token": inv.token}, headers=ORIGIN).json()["url"]
    from urllib.parse import parse_qs, urlsplit

    query = parse_qs(urlsplit(start).query)
    google.nonce = query["nonce"][0]
    revoke_invite(inv.tenant_id, str(inv.invite_id))
    assert "google=invite" in _finish(client, query["state"][0]).text
    assert _me(client) is None and g._db_account(google.claims["sub"]) is None


def test_join_with_password_then_sign_in(client, db):  # noqa: F811
    inv, name = _invite(), f"pw{uuid4().hex[:8]}"
    assert client.post("/api/v1/console/invites/preview", json={"token": inv.token}).json()["role"] == "reviewer"
    body = {"token": inv.token, "username": name, "password": "password-twelve"}
    assert client.post("/api/v1/console/invites/accept", json=body, headers=ORIGIN).status_code == 200
    assert _login(client, name).status_code == 200 and _me(client) == name


def _as(monkeypatch, role):
    """A signed-in database user without a database."""
    from app.security import tenancy

    op = tenancy.ConsoleOperator(uuid4(), "vi", "h", "t-v", role)
    monkeypatch.setattr(tenancy, "lookup_operator", lambda name: op)


def test_viewer_can_look_but_not_decide(client, monkeypatch):
    from app.security import operator_auth

    routes = {
        "/api/v1/guard/console/runs/r1/plan/approve": {"approver_id": "vi"},
        "/api/v1/guard/console/runs/r1/stop": {"approver_id": "vi", "reason": "no"},
        "/api/v1/live/run": {},
    }

    def codes(role):
        _as(monkeypatch, role)
        token, _ = operator_auth.issue_session("vi", password_hash="h", tenant_id="t-v", role=role, source="db")
        client.cookies.set("agentops_session", token)
        assert client.get("/api/v1/console/me").json()["role"] == role
        return [client.post(p, json=b, headers=ORIGIN).status_code for p, b in routes.items()]

    assert codes("viewer") == [403, 403, 403]
    assert client.post("/api/v1/guard/console/grounding/run", json={}, headers=ORIGIN).status_code != 403
    assert 403 not in codes("reviewer")


def test_every_console_write_refuses_a_viewer(client, monkeypatch):
    """Walks the API itself, so a new route can't forget the check."""
    from app.main import app
    from app.security import operator_auth

    _as(monkeypatch, "viewer")
    token, _ = operator_auth.issue_session("vi", password_hash="h", tenant_id="t-v", role="viewer", source="db")
    client.cookies.set("agentops_session", token)
    writes = [
        (method, path)
        for path, item in app.openapi()["paths"].items()
        for method in item
        if method in {"post", "put", "patch", "delete"}
        and path.startswith(("/api/v1/guard/console/", "/api/v1/live/", "/api/v1/evals/"))
        and path not in operator_auth._VIEWER_POSTS
    ]
    assert len(writes) > 15
    allowed = [
        (m, p) for m, p in writes
        if client.request(m, p.replace("{", "").replace("}", ""), json={}, headers=ORIGIN).status_code != 403
    ]
    assert allowed == []
