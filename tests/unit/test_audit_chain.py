"""Tamper-evident audit chain and real approval signatures."""

from __future__ import annotations

import base64
import json
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi.testclient import TestClient

from app.approvals import signatures
from app.audit import chain
from app.guard import api_keys
from app.main import app
from scripts import reviewer_sign, verify_audit_chain

client = TestClient(app)


def _grant_key() -> str:
    pem = ed25519.Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    return base64.b64encode(pem).decode()


@pytest.fixture
def memory_chain():
    backend = chain.MemoryBackend()
    chain.use_backend(backend)
    yield backend
    chain.use_backend(None)


@pytest.fixture
def signed(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GRANT_SIGNING_KEY", _grant_key())
    monkeypatch.delenv("AGENTOPS_GRANT_PREVIOUS_KEYS", raising=False)
    for name in ("AGENTOPS_REVIEWER_KEYS", "AGENTOPS_REVIEWER_KEYS_REQUIRED"):
        monkeypatch.delenv(name, raising=False)


def _fill(tenant: str, n: int = 5) -> None:
    for i in range(n):
        assert chain.append(tenant, chain.DECISION_CREATED, f"d{i}", {"i": i, "status": "allow"}) is not None


# ---------------------------------------------------------------- chain
def test_intact_chain_verifies(memory_chain):
    _fill("t1")
    report = chain.verify("t1")
    assert report["ok"] and report["entries"] == 5 and report["head_seq"] == 5
    first = chain.entries("t1")[0]
    assert first.prev_hash == chain.GENESIS and first.seq == 1
    assert chain.verify("someone-else")["entries"] == 0


@pytest.mark.parametrize("field,value", [("body", '{"i":2,"status":"deny"}'), ("subject", "d9"), ("event_type", "decision.updated")])
def test_edited_entry_is_caught(memory_chain, field, value):
    _fill("t1")
    memory_chain.tamper("t1", 2, **{field: value})
    report = chain.verify("t1")
    assert not report["ok"] and report["broken_at"] == 3
    assert "edited" in report["problem"]


def test_rehashed_edit_breaks_the_next_link(memory_chain):
    _fill("t1")
    e = chain.entries("t1")[1]
    forged_body = '{"i":1,"status":"deny"}'
    forged = chain.compute_hash(e.prev_hash, e.tenant_id, e.seq, e.event_type, e.subject, e.recorded_at, forged_body)
    memory_chain.tamper("t1", 1, body=forged_body, entry_hash=forged)
    report = chain.verify("t1")
    assert not report["ok"] and report["broken_at"] == 3 and "previous-hash" in report["problem"]


def test_deleted_middle_entry_is_caught(memory_chain):
    _fill("t1")
    memory_chain.drop("t1", 2)
    report = chain.verify("t1")
    assert not report["ok"] and report["broken_at"] == 3 and "missing" in report["problem"]


def test_cut_tail_needs_a_checkpoint(memory_chain, signed):
    _fill("t1")
    cp = chain.checkpoint("t1")
    assert cp["seq"] == 5 and cp["signature"]["alg"] == "EdDSA"
    assert chain.verify("t1", cp)["ok"] and chain.verify("t1", cp)["checkpoint"]["matches"]
    memory_chain.drop("t1", 4)
    alone = chain.verify("t1")
    assert alone["ok"]  # a shorter chain is valid on its own...
    with_cp = chain.verify("t1", cp)
    assert not with_cp["ok"] and "cut back" in with_cp["problem"]  # ...but not against the checkpoint


def test_rewritten_chain_differs_from_checkpoint(memory_chain, signed):
    _fill("t1", 3)
    cp = chain.checkpoint("t1")
    # Someone rebuilds the whole chain with different history (valid links, new hashes).
    chain.use_backend(chain.MemoryBackend())
    for i in range(4):
        chain.append("t1", chain.DECISION_CREATED, f"x{i}", {"i": i})
    report = chain.verify("t1", cp)
    assert not report["ok"] and "rewritten" in report["problem"]


def test_checkpoint_signature_is_checked(memory_chain, signed):
    _fill("t1", 2)
    cp = chain.checkpoint("t1")
    assert chain.verify_checkpoint_signature(cp) == "valid"
    forged = {**cp, "seq": 1}
    assert chain.verify_checkpoint_signature(forged) == "invalid"
    other = {**cp, "tenant_id": "t2"}
    assert not chain.verify("t1", other)["ok"]


def test_hmac_fallback_and_unsigned(memory_chain, monkeypatch):
    monkeypatch.delenv("AGENTOPS_GRANT_SIGNING_KEY", raising=False)
    monkeypatch.setenv("AGENTOPS_APPROVAL_SECRET", "s3cret-for-tests")
    _fill("t1", 1)
    cp = chain.checkpoint("t1")
    assert cp["signature"]["alg"] == "HS256" and chain.verify_checkpoint_signature(cp) == "valid"
    monkeypatch.delenv("AGENTOPS_APPROVAL_SECRET")
    assert chain.checkpoint("t1")["signature"]["alg"] == "none"


def test_append_never_raises(monkeypatch):
    class Broken(chain.MemoryBackend):
        def append(self, *a, **k):
            raise RuntimeError("db down")

    chain.use_backend(Broken())
    try:
        assert chain.append("t1", chain.DECISION_CREATED, "d", {}) is None
        assert chain.append("t1", "Bad Event!", "d", {}) is None
        assert chain.append_failures() == 2
        assert chain.verify("t1")["append_failures_this_process"] == 2
    finally:
        chain.use_backend(None)


def test_offline_verifier_matches(memory_chain, signed, tmp_path):
    _fill("t1", 4)
    exported = [e.public() for e in chain.entries("t1")]
    cp = chain.checkpoint("t1")
    assert verify_audit_chain.verify(exported, cp) == (True, f"4 entries, head {cp['entry_hash']}")
    exported[1]["body"] = exported[1]["body"].replace("allow", "deny")
    ok, message = verify_audit_chain.verify(exported, cp)
    assert not ok and "entry 2" in message
    path = tmp_path / "entries.json"
    path.write_text(json.dumps({"entries": exported[:3]}))
    cp_path = tmp_path / "cp.json"
    cp_path.write_text(json.dumps(cp))
    assert verify_audit_chain.main(["--entries", str(path), "--checkpoint", str(cp_path)]) == 1


# ---------------------------------------------------------------- approval signatures
class _Req:
    approval_id = "11111111-1111-1111-1111-111111111111"
    tenant_id = "t1"
    tool_name = "payments:refund"
    tool_version = "1.0.0"
    risk_tier = "HIGH"
    args_digest = "ab" * 32
    nonce = "n-1"


def test_server_attestation_binds_the_arguments(signed):
    claims, record = signatures.attest(_Req(), "Alice", "console")
    assert claims["approver_id"] == "alice"
    assert signatures.verify_record(claims, record) == {"server": "valid", "reviewer": "none"}
    for change in ({"args_digest": "cd" * 32}, {"approver_id": "mallory"}, {"nonce": "n-2"}):
        assert signatures.verify_record({**claims, **change}, record)["server"] == "invalid"
    forged = json.loads(record)
    forged["channel"] = "slack"
    assert signatures.verify_record(claims, forged)["server"] == "invalid"


def _reviewer(tmp_path, monkeypatch, name: str = "alice"):
    path = tmp_path / f"{name}.pem"
    assert reviewer_sign.keygen(path, name) == 0
    private = serialization.load_pem_private_key(path.read_bytes(), password=None)
    raw = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    monkeypatch.setenv("AGENTOPS_REVIEWER_KEYS", json.dumps({name: base64.b64encode(raw).decode()}))
    return path, private


def test_reviewer_key_signature(signed, tmp_path, monkeypatch, capsys):
    path, _ = _reviewer(tmp_path, monkeypatch)
    with pytest.raises(signatures.SignatureError) as missing:
        signatures.attest(_Req(), "alice", "console")
    assert missing.value.status_code == 400
    text = signatures.signing_text(signatures.claims_for(_Req(), "alice"))
    capsys.readouterr()
    assert reviewer_sign.sign(path, base64.b64encode(text.encode()).decode()) == 0
    sig = capsys.readouterr().out.strip()
    claims, record = signatures.attest(_Req(), "alice", "console", sig)
    assert signatures.verify_record(claims, record) == {"server": "valid", "reviewer": "valid"}
    # The same signature can't approve anything else.
    other = type("R", (_Req,), {"args_digest": "ef" * 32})()
    with pytest.raises(signatures.SignatureError) as wrong:
        signatures.attest(other, "alice", "console", sig)
    assert wrong.value.status_code == 403
    # The script refuses to sign arbitrary text.
    assert reviewer_sign.sign(path, base64.b64encode(b"pay mallory").decode()) == 1


def test_keys_required_refuses_reviewers_without_one(signed, tmp_path, monkeypatch):
    _reviewer(tmp_path, monkeypatch)
    monkeypatch.setenv("AGENTOPS_REVIEWER_KEYS_REQUIRED", "true")
    with pytest.raises(signatures.SignatureError) as exc:
        signatures.attest(_Req(), "bob", "slack")
    assert exc.value.status_code == 403


# ---------------------------------------------------------------- end to end through the API
@pytest.fixture
def api(monkeypatch, signed, memory_chain):
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    for name in ("AGENTOPS_GUARD_DENY", "AGENTOPS_GUARD_REQUIRE_APPROVAL", "AGENTOPS_GUARD_ALLOWED_REGIONS"):
        monkeypatch.delenv(name, raising=False)
    suffix = uuid4().hex[:6]
    key = api_keys.generate_key()
    other = api_keys.generate_key()
    monkeypatch.setenv(
        "AGENTOPS_API_KEYS",
        ",".join(
            [
                api_keys.config_entry("bot", f"tenant-ac-{suffix}", key, ("agent",)),
                api_keys.config_entry("other", f"tenant-ox-{suffix}", other, ("agent",)),
            ]
        ),
    )
    return {"key": key, "other": other, "tenant": f"tenant-ac-{suffix}"}


def _h(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _check(key: str, **body) -> dict:
    r = client.post(
        "/api/v1/guard/check",
        json={"agent_id": "billing-bot", "action": "k8s:restart", "risk": "high", **body},
        headers=_h(key),
    )
    assert r.status_code == 200, r.text
    return r.json()


def _sign(approval_id: str, who: str, **extra):
    return client.post(f"/api/v1/live/approvals/{approval_id}/sign", json={"approver_id": who, **extra})


def test_approval_flow_is_chained_and_signed(api):
    d = _check(api["key"])
    assert _sign(d["approval_id"], "alice", signature="sig-verified-rsa-pss").status_code == 200
    assert _sign(d["approval_id"], "bob").status_code == 200
    got = client.get(f"/api/v1/guard/decisions/{d['decision_id']}", headers=_h(api["key"])).json()
    assert got["status"] == "allow"

    entries = client.get("/api/v1/guard/audit/entries", headers=_h(api["key"])).json()["entries"]
    kinds = [e["event_type"] for e in entries]
    assert kinds[0] == "decision.created"
    assert kinds.count("approval.signed") == 2 and "approval.approved" in kinds
    assert kinds[-1] == "decision.updated" and entries[-1]["data"]["status"] == "allow"
    signed_entries = [e["data"] for e in entries if e["event_type"] == "approval.signed"]
    assert {s["claims"]["approver_id"] for s in signed_entries} == {"alice", "bob"}
    for s in signed_entries:
        assert s["claims"]["tool_name"] and len(s["claims"]["args_digest"]) == 64
        assert s["record"]["server"]["alg"] == "EdDSA"
        assert signatures.verify_record(s["claims"], s["record"])["server"] == "valid"
    # Payload text is not copied into the chain, only its hash.
    assert all("payload" not in e["data"] for e in entries if e["event_type"].startswith("decision."))

    report = client.get("/api/v1/guard/audit/verify", headers=_h(api["key"])).json()
    assert report["ok"] and report["entries"] == len(entries) and not report["signature_problems"]
    cp = client.get("/api/v1/guard/audit/checkpoint", headers=_h(api["key"])).json()
    again = client.post("/api/v1/guard/audit/verify", json={"checkpoint": cp}, headers=_h(api["key"])).json()
    assert again["ok"] and again["checkpoint"] == {"seq": cp["seq"], "signature": "valid", "matches": True}

    # The JWKS key verifies the server signatures (anyone can check them).
    kids = {k["kid"] for k in client.get("/.well-known/jwks.json").json()["keys"]}
    assert signed_entries[0]["record"]["server"]["kid"] in kids

    # The other tenant sees none of it.
    theirs = client.get("/api/v1/guard/audit/entries", headers=_h(api["other"])).json()["entries"]
    assert theirs == []


def test_forged_signature_in_chain_is_reported(api, memory_chain):
    d = _check(api["key"])
    assert _sign(d["approval_id"], "alice").status_code == 200
    entries = chain.entries(api["tenant"])
    idx = next(i for i, e in enumerate(entries) if e.event_type == chain.APPROVAL_SIGNED)
    e = entries[idx]
    data = json.loads(e.body)
    data["claims"]["approver_id"] = "mallory"
    body = chain.canonical_body(data)
    # A forger with storage access re-hashes this entry and everything after it.
    prev = e.prev_hash
    for i, cur in enumerate(entries[idx:], start=idx):
        b = body if i == idx else cur.body
        h = chain.compute_hash(prev, cur.tenant_id, cur.seq, cur.event_type, cur.subject, cur.recorded_at, b)
        memory_chain.tamper(api["tenant"], i, body=b, prev_hash=prev, entry_hash=h)
        prev = h
    report = chain.verify(api["tenant"])
    assert not report["ok"]
    assert report["signature_problems"] and "does not verify" in report["signature_problems"][0]["problem"]


def test_rejection_and_result_are_chained(api):
    d = _check(api["key"])
    r = client.post(f"/api/v1/live/approvals/{d['approval_id']}/reject", json={"approver_id": "carol", "reason": "no"})
    assert r.status_code == 200
    allowed = _check(api["key"], action="data:analyze", risk="low")
    assert allowed["status"] == "allow"
    res = client.post(
        f"/api/v1/guard/decisions/{allowed['decision_id']}/result",
        json={"status": "succeeded", "output": "done"},
        headers=_h(api["key"]),
    )
    assert res.status_code == 200
    kinds = [e.event_type for e in chain.entries(api["tenant"])]
    assert "approval.rejected" in kinds and kinds[-1] == "decision.result"
    assert chain.verify(api["tenant"])["ok"]


def test_reviewer_key_flow_through_the_api(api, tmp_path, monkeypatch, capsys):
    path, _ = _reviewer(tmp_path, monkeypatch, "alice")
    d = _check(api["key"])
    assert _sign(d["approval_id"], "alice").status_code == 400  # has a key, sent no signature
    payload = client.get(
        f"/api/v1/live/approvals/{d['approval_id']}/signing-payload", params={"approver_id": "alice"}
    ).json()
    assert payload["reviewer_key_registered"] and payload["claims"]["tenant_id"] == api["tenant"]
    capsys.readouterr()
    assert reviewer_sign.sign(path, payload["signing_text_b64"]) == 0
    sig = capsys.readouterr().out.strip()
    assert _sign(d["approval_id"], "alice", signature="A" * 86).status_code in (400, 403)
    assert _sign(d["approval_id"], "alice", signature=sig).status_code == 200
    data = next(json.loads(e.body) for e in chain.entries(api["tenant"]) if e.event_type == chain.APPROVAL_SIGNED)
    assert signatures.verify_record(data["claims"], data["record"]) == {"server": "valid", "reviewer": "valid"}


def test_signing_payload_is_tenant_scoped(api):
    d = _check(api["key"])
    missing = client.get(f"/api/v1/live/approvals/{uuid4()}/signing-payload", params={"approver_id": "alice"})
    assert missing.status_code == 404
    assert client.get(f"/api/v1/live/approvals/{d['approval_id']}/signing-payload").status_code == 400


# ---------------------------------------------------------------- Postgres
@pytest.fixture
def pg_chain(monkeypatch, signed):
    from app.db.session import get_default_session_factory

    try:
        backend = chain.PostgresBackend(get_default_session_factory())
        backend.head(f"probe-{uuid4().hex[:6]}")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"audit chain functions not available: {exc}")
    chain.use_backend(backend)
    yield backend
    chain.use_backend(None)


def test_postgres_chain_detects_tampering(pg_chain):
    import sqlalchemy as sa

    from app.db.config import create_migrator_engine
    from app.db.session import create_admin_session_factory, tenant_session

    tenant = f"tenant-pg-{uuid4().hex[:8]}"
    _fill(tenant, 4)
    report = chain.verify(tenant)
    assert report["ok"] and report["entries"] == 4 and report["storage"] == "postgres"
    # Hashes computed by the database match the Python definition.
    assert [e.seq for e in chain.entries(tenant)] == [1, 2, 3, 4]

    denied = (sa.exc.DBAPIError, sa.exc.ProgrammingError)
    # The runtime role can't touch the table directly, even for its own tenant...
    with pytest.raises(denied, match="permission denied"):
        with tenant_session(tenant) as s:
            s.execute(sa.text("UPDATE public.audit_chain SET body = '{}' WHERE tenant_id = :t"), {"t": tenant})
    with pytest.raises(denied, match="permission denied"):
        with tenant_session(tenant) as s:
            s.execute(
                sa.text(
                    "INSERT INTO public.audit_chain (tenant_id, seq, event_type, subject, recorded_at, body,"
                    " prev_hash, entry_hash) VALUES (:t, 99, 'x', 'x', 'x', '{}', :h, :h)"
                ),
                {"t": tenant, "h": "0" * 64},
            )
    # ...nor read another tenant's chain through the functions.
    with pytest.raises(denied, match="tenant does not match"):
        with tenant_session(tenant) as s:
            s.execute(sa.text("SELECT * FROM public.fn_audit_read('someone-else', 0, 10)")).all()

    engine = create_migrator_engine()
    admin = create_admin_session_factory(engine)
    try:
        # Even the owner is stopped by the triggers...
        with pytest.raises(denied, match="append-only"):
            with admin() as s, s.begin():
                s.execute(sa.text("SET LOCAL ROLE agentops_db_owner"))
                s.execute(sa.text("DELETE FROM public.audit_chain WHERE tenant_id = :t AND seq = 2"), {"t": tenant})
        # ...and someone who switches them off is caught by verify.
        with admin() as s, s.begin():
            s.execute(sa.text("SET LOCAL ROLE agentops_db_owner"))
            s.execute(sa.text("ALTER TABLE public.audit_chain DISABLE TRIGGER trg_audit_chain_no_update"))
            s.execute(
                sa.text("UPDATE public.audit_chain SET body = :b WHERE tenant_id = :t AND seq = 2"),
                {"t": tenant, "b": '{"i":1,"status":"deny"}'},
            )
            s.execute(sa.text("ALTER TABLE public.audit_chain ENABLE TRIGGER trg_audit_chain_no_update"))
        tampered = chain.verify(tenant)
        assert not tampered["ok"] and tampered["broken_at"] == 2
    finally:
        engine.dispose()
