"""Team management: role changes and removals take effect at once; own password change."""

from __future__ import annotations

from uuid import uuid4

from tests.unit.test_google_login import BASE, ORIGIN, _login, _me, _sign_in, client, db, google  # noqa: F401

MEMBERS = "/api/v1/guard/console/members"


def _team(*roles):
    from app.security.operator_auth import hash_password
    from app.security.tenancy import upsert_console_user

    tag = uuid4().hex[:8]
    names = [f"{role[:2]}{i}{tag}" for i, role in enumerate(roles)]
    for name, role in zip(names, roles):
        upsert_console_user(name, hash_password("password-twelve"), tenant_id=f"tenant-team-{tag}", role=role)
    return f"tenant-team-{tag}", names


def _session(client, name):
    client.cookies.clear()
    assert _login(client, name).status_code == 200
    return client.cookies.get("agentops_session")


def _use(client, token):
    client.cookies.clear()
    client.cookies.set("agentops_session", token)


def _post(client, path, body=None):
    return client.post(path, json=body or {}, headers=ORIGIN)


def test_role_change_works_on_the_open_session(client, db):
    tenant, (boss, rev) = _team("admin", "reviewer")
    rev_token = _session(client, rev)
    boss_token = _session(client, boss)
    assert _post(client, f"{MEMBERS}/{rev}/role", {"role": "viewer"}).status_code == 200
    _use(client, rev_token)
    assert client.get("/api/v1/console/me").json()["role"] == "viewer"
    _use(client, boss_token)
    _post(client, f"{MEMBERS}/{rev}/role", {"role": "admin"})
    _use(client, rev_token)
    listed = {m["username"]: m["role"] for m in client.get(MEMBERS).json()["members"]}
    assert listed == {boss: "admin", rev: "admin"}
    assert _post(client, f"{MEMBERS}/{boss}/role", {"role": "king"}).status_code == 422


def test_removal_signs_out_and_is_in_the_audit_log(client, db):
    from app.audit import chain

    tenant, (boss, rev) = _team("admin", "reviewer")
    rev_token = _session(client, rev)
    _session(client, boss)
    assert _post(client, f"{MEMBERS}/{rev}/remove").status_code == 200
    assert _post(client, f"{MEMBERS}/{rev}/remove").status_code == 404
    events = [(e.event_type, e.subject) for e in chain.entries(tenant)]
    assert ("team.member_removed", rev) in events
    _use(client, rev_token)
    assert _me(client) is None
    assert _login(client, rev).status_code == 401
    # They can be invited again under the same name, and the old session stays dead.
    from app.security.invites import accept_invite, create_invite

    accept_invite(create_invite(tenant, role="viewer").token, rev, "password-thirteen")
    _use(client, rev_token)
    assert _me(client) is None


def test_removed_google_user_cannot_come_back(client, google, db):
    from app.security import google_login as g

    tenant, (boss, rev) = _team("admin", "reviewer")
    google.claims = {"sub": f"t-{rev}", "email": f"{rev}@gmail.com"}
    g.link(rev, g.GoogleIdentity(f"t-{rev}", f"{rev}@gmail.com"))
    _session(client, boss)
    _post(client, f"{MEMBERS}/{rev}/remove")
    client.cookies.clear()
    assert "google=no_account" in _sign_in(client, google).text


def test_only_admins_only_others_only_own_tenant(client, db):
    tenant, (boss, rev) = _team("admin", "reviewer")
    _, (stranger,) = _team("admin")
    _session(client, rev)
    assert client.get(MEMBERS).status_code == 403
    assert _post(client, f"{MEMBERS}/{boss}/remove").status_code == 403
    _session(client, stranger)
    assert _post(client, f"{MEMBERS}/{rev}/remove").status_code == 404
    assert _post(client, f"{MEMBERS}/{rev}/role", {"role": "admin"}).status_code == 404
    _session(client, boss)
    for path, body in ((f"{MEMBERS}/{boss}/remove", {}), (f"{MEMBERS}/{boss.upper()}/role", {"role": "viewer"})):
        assert _post(client, path, body).status_code == 400
    evil = {"Origin": "https://evil.example"}
    assert client.post(f"{MEMBERS}/{rev}/remove", json={}, headers=evil).status_code == 403


def test_server_accounts_are_listed_but_not_editable(client, monkeypatch, db):
    tenant, (rev,) = _team("reviewer")
    monkeypatch.setenv("AGENTOPS_DASHBOARD_USER_TENANTS", f"boss:{tenant}")
    assert _login(client, "boss", "correct-horse-battery").status_code == 200
    listed = client.get(MEMBERS).json()["members"]
    assert [(m["username"], m["editable"]) for m in listed] == [("boss", False), (rev, True)]
    assert _post(client, f"{MEMBERS}/boss/remove").status_code == 404
    assert _post(client, f"{MEMBERS}/{rev}/remove").status_code == 200
    assert client.get("/api/v1/console/me").json()["can_change_password"] is False
    body = {"current": "correct-horse-battery", "new": "password-thirteen"}
    assert _post(client, "/api/v1/console/password", body).status_code == 400


def test_change_password(client, db):
    _, (rev,) = _team("viewer")  # even a viewer may change their own
    other_device = _session(client, rev)
    _session(client, rev)
    url = "/api/v1/console/password"
    assert _post(client, url, {"current": "wrong", "new": "password-thirteen"}).status_code == 400
    assert _post(client, url, {"current": "password-twelve", "new": "short"}).status_code == 422
    assert _post(client, url, {"current": "password-twelve", "new": "password-thirteen"}).status_code == 200
    assert _me(client) == rev
    _use(client, other_device)
    assert _me(client) is None
    assert _login(client, rev).status_code == 401
    assert _login(client, rev, "password-thirteen").status_code == 200


def test_guessing_the_current_password_locks(client, db):
    from app.security import operator_auth

    _, (rev,) = _team("reviewer")
    _session(client, rev)
    codes = [
        _post(client, "/api/v1/console/password", {"current": "nope", "new": "password-thirteen"}).status_code
        for _ in range(7)
    ]
    operator_auth.reset_login_throttle()
    assert codes[0] == 400 and codes[-1] == 429


def test_password_needs_a_session(client):
    assert _post(client, "/api/v1/console/password", {"current": "a", "new": "password-thirteen"}).status_code == 401
