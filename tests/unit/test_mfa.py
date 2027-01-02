"""Two-step sign-in: code maths, sign-in with password and Google, replay, lockout, recovery."""

from __future__ import annotations

import base64
import time

import pytest

from app.security import mfa, operator_auth
from tests.unit.test_google_login import ORIGIN, _login, _me, _sign_in, client, db, google  # noqa: F401
from tests.unit.test_team import _post, _session, _team, _use

URL = "/api/v1/console/mfa"


@pytest.fixture(autouse=True)
def _reset_lockouts():
    yield
    operator_auth.reset_login_throttle()


@pytest.mark.parametrize("at,code", [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")])
def test_matches_the_published_rfc6238_examples(at, code):
    assert mfa.code_at(b"12345678901234567890", at // 30) == code


def _turn_on(client, name):
    _session(client, name)
    r = _post(client, f"{URL}/setup", {"password": "password-twelve"})
    assert r.status_code == 200, r.text
    assert r.json()["qr"].startswith("data:image/svg+xml") and r.headers["cache-control"] == "no-store"
    secret = base64.b32decode(r.json()["secret"].replace(" ", ""))
    now = int(time.time()) // 30
    # The previous step's code, so the current one is still unused for the sign-in under test.
    r = _post(client, f"{URL}/enable", {"code": mfa.code_at(secret, now - 1)})
    assert r.status_code == 200, r.text
    client.cookies.clear()
    return secret, r.json()["recovery_codes"]


def _now_code(secret, ahead=0):
    return mfa.code_at(secret, int(time.time()) // 30 + ahead)


def test_password_alone_is_not_enough(client, db):
    _, (rev,) = _team("viewer")
    secret, _codes = _turn_on(client, rev)
    r = _login(client, rev)
    assert r.json() == {"mfa_required": True}
    assert "agentops_session=" not in r.headers["set-cookie"] and _me(client) is None
    assert _post(client, f"{URL}/verify", {"code": "000000"}).status_code == 400
    assert _me(client) is None
    code = _now_code(secret)
    assert _post(client, f"{URL}/verify", {"code": f"{code[:3]} {code[3:]}"}).status_code == 200
    assert _me(client) == rev
    # The same code can't be used again.
    client.cookies.clear()
    _login(client, rev)
    assert _post(client, f"{URL}/verify", {"code": code}).status_code == 400
    assert _me(client) is None


def test_google_also_needs_the_code(client, google, db):
    from app.security import google_login as g

    _, (rev,) = _team("reviewer")
    secret, _codes = _turn_on(client, rev)
    google.claims = {"sub": f"m-{rev}", "email": f"{rev}@gmail.com"}
    g.link(rev, g.GoogleIdentity(f"m-{rev}", f"{rev}@gmail.com"))
    r = _sign_in(client, google, "?next=/evals")
    assert "/login?code=1&next=/evals" in r.text and _me(client) is None
    assert int(r.headers["content-length"]) == len(r.content)
    assert _post(client, f"{URL}/verify", {"code": _now_code(secret)}).status_code == 200
    assert _me(client) == rev


def test_recovery_code_works_once(client, db):
    _, (rev,) = _team("reviewer")
    _secret, codes = _turn_on(client, rev)
    assert len(set(codes)) == 10
    _login(client, rev)
    assert _post(client, f"{URL}/verify", {"code": codes[0].lower()}).status_code == 200
    assert client.get(URL).json() == {"available": True, "needs_password": True, "enabled": True, "recovery_left": 9}
    client.cookies.clear()
    _login(client, rev)
    assert _post(client, f"{URL}/verify", {"code": codes[0]}).status_code == 400


def test_wrong_codes_lock_even_the_right_one(client, db):
    _, (rev,) = _team("reviewer")
    secret, _codes = _turn_on(client, rev)
    _login(client, rev)
    for _ in range(operator_auth.MAX_FAILURES):
        _post(client, f"{URL}/verify", {"code": "000000"})
    assert _post(client, f"{URL}/verify", {"code": _now_code(secret)}).status_code == 429
    assert _me(client) is None


def test_first_step_expires_and_ends_with_a_password_change(client, monkeypatch, db):
    from app.security.operator_auth import hash_password
    from app.security.tenancy import upsert_console_user

    assert _post(client, f"{URL}/verify", {"code": "123456"}).status_code == 401
    tenant, (rev,) = _team("reviewer")
    secret, _codes = _turn_on(client, rev)
    _login(client, rev)
    upsert_console_user(rev, hash_password("password-thirteen"), tenant_id=tenant, role="reviewer")
    assert _post(client, f"{URL}/verify", {"code": _now_code(secret)}).status_code == 401
    monkeypatch.setattr(mfa, "PENDING_SECONDS", -1)
    _login(client, rev, "password-thirteen")
    assert _post(client, f"{URL}/verify", {"code": _now_code(secret)}).status_code == 401


def test_setup_needs_the_password_and_a_right_code(client, db):
    _, (rev,) = _team("reviewer")
    _session(client, rev)
    assert _post(client, f"{URL}/setup", {"password": "wrong"}).status_code == 400
    assert _post(client, f"{URL}/enable", {"code": "123456"}).status_code == 400
    _post(client, f"{URL}/setup", {"password": "password-twelve"})
    assert _post(client, f"{URL}/enable", {"code": "000000"}).status_code == 400
    # Not finished: signing in still works without a code.
    client.cookies.clear()
    assert "username" in _login(client, rev).json()


def test_turning_off_needs_a_code_and_setup_cannot_replace_it(client, db):
    from app.audit import chain

    tenant, (rev,) = _team("admin")
    secret, _codes = _turn_on(client, rev)
    _login(client, rev)
    _post(client, f"{URL}/verify", {"code": _now_code(secret)})
    assert client.get("/api/v1/guard/console/members").json()["members"][0]["two_step"] is True
    assert _post(client, f"{URL}/setup", {"password": "password-twelve"}).status_code == 400
    assert _post(client, f"{URL}/disable", {"code": "000000"}).status_code == 400
    assert _post(client, f"{URL}/disable", {"code": _now_code(secret, 1)}).status_code == 200
    assert client.get(URL).json()["enabled"] is False
    events = [e.event_type for e in chain.entries(tenant)]
    assert "team.two_step_on" in events and "team.two_step_off" in events


def test_secret_is_encrypted_and_recovery_survives_a_new_server_secret(client, monkeypatch, db):
    from sqlalchemy import text

    from app.security.tenancy import lookup_operator, owner_transaction

    _, (rev,) = _team("reviewer")
    secret, codes = _turn_on(client, rev)
    with owner_transaction() as conn:
        stored = conn.execute(
            text("SELECT secret_enc FROM public.console_mfa WHERE user_id = :u"), {"u": lookup_operator(rev).user_id}
        ).scalar()
    assert base64.b32encode(secret).decode() not in stored
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "n" * 40)
    _login(client, rev)
    assert _post(client, f"{URL}/verify", {"code": _now_code(secret)}).status_code == 400
    assert _post(client, f"{URL}/verify", {"code": codes[1]}).status_code == 200


def test_sign_in_is_refused_when_the_check_cannot_run(client, monkeypatch, db):
    _, (rev,) = _team("reviewer")

    def broken(result):
        raise RuntimeError("database down")

    monkeypatch.setattr(mfa, "required", broken)
    assert _login(client, rev).status_code == 503 and _me(client) is None


def test_not_offered_to_server_accounts_or_without_a_fixed_secret(client, monkeypatch):
    assert _login(client, "boss", "correct-horse-battery").status_code == 200
    assert client.get(URL).json() == {"available": False}
    assert _post(client, f"{URL}/setup", {"password": "x"}).status_code == 400
    monkeypatch.setenv("AGENTOPS_DASHBOARD_SESSION_SECRET", "")
    assert mfa.available() is False
    evil = {"Origin": "https://evil.example"}
    assert client.post(f"{URL}/verify", json={"code": "123456"}, headers=evil).status_code == 403
