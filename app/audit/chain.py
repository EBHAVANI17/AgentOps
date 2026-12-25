"""
Tamper-evident audit log: one hash chain per tenant.

Each entry's hash covers the previous entry's hash, so changing, deleting or reordering
any past entry breaks every later link and `verify()` reports the first broken one.
Removing the newest entries leaves a shorter chain that is still valid on its own; that
is caught by comparing with a checkpoint (`checkpoint()`: the head hash signed by the
server) kept somewhere the database's admins can't change: a ticket, an object store
with retention, a customer's own log.

Storage:
- Postgres (migration e2e5021, table audit_chain): the database picks the sequence
  number and previous hash and computes the hash itself, under a per-tenant lock.
  The runtime role can only append and read through SECURITY DEFINER functions, and
  triggers refuse UPDATE/DELETE/TRUNCATE.
- Memory, when there's no database (demos, tests). Lost on restart.
Same switch as the other durable stores (AGENTOPS_GUARD_DURABLE).

Hash (hex SHA-256 over UTF-8, fields joined by "\\n"):
    "agentops-audit-v1", prev_hash, tenant_id, seq, event_type, subject, recorded_at, body
`body` is RFC 8785 canonical JSON, which never contains a raw newline.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Iterator, Optional, Protocol

from agentops_client.canonical import canonicalize_json_rfc8785

logger = logging.getLogger("agentops.audit.chain")

GENESIS = "0" * 64
DOMAIN = "agentops-audit-v1"
EVENT_RE = re.compile(r"^[a-z][a-z0-9_.]{0,63}$")
MAX_BODY = 65536
PAGE = 1000
MEMORY_CAP = 20_000  # per tenant, memory backend only

# Event types
DECISION_CREATED = "decision.created"
DECISION_UPDATED = "decision.updated"
DECISION_RESULT = "decision.result"
APPROVAL_SIGNED = "approval.signed"
APPROVAL_APPROVED = "approval.approved"
APPROVAL_REJECTED = "approval.rejected"
RUN_CREATED = "run.created"
RUN_PLAN_SUBMITTED = "run.plan_submitted"
RUN_PLAN_APPROVED = "run.plan_approved"
RUN_PLAN_REJECTED = "run.plan_rejected"
RUN_STOPPED = "run.stopped"
RUN_FINISHED = "run.finished"


@dataclass(frozen=True)
class Entry:
    tenant_id: str
    seq: int
    event_type: str
    subject: str
    recorded_at: str
    body: str
    prev_hash: str
    entry_hash: str

    def public(self) -> dict[str, Any]:
        data = asdict(self)
        try:
            data["data"] = json.loads(self.body)
        except ValueError:
            data["data"] = None
        return data


def canonical_body(data: dict[str, Any]) -> str:
    return canonicalize_json_rfc8785(data).decode("utf-8")


def compute_hash(
    prev_hash: str, tenant_id: str, seq: int, event_type: str, subject: str, recorded_at: str, body: str
) -> str:
    text = "\n".join([DOMAIN, prev_hash, tenant_id, str(seq), event_type, subject, recorded_at, body])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _clean(value: Any, limit: int) -> str:
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


# ----------------------------------------------------------------------
# Backends
# ----------------------------------------------------------------------
class Backend(Protocol):
    name: str

    def append(self, tenant_id: str, event_type: str, subject: str, recorded_at: str, body: str) -> Entry: ...

    def read(self, tenant_id: str, after_seq: int, limit: int) -> list[Entry]: ...

    def head(self, tenant_id: str) -> tuple[int, str, int]: ...


class MemoryBackend:
    name = "memory"

    def __init__(self) -> None:
        self._chains: dict[str, list[Entry]] = {}
        self._lock = threading.Lock()

    def append(self, tenant_id: str, event_type: str, subject: str, recorded_at: str, body: str) -> Entry:
        with self._lock:
            chain = self._chains.setdefault(tenant_id, [])
            seq = chain[-1].seq + 1 if chain else 1
            prev = chain[-1].entry_hash if chain else GENESIS
            entry = Entry(
                tenant_id, seq, event_type, subject, recorded_at, body, prev,
                compute_hash(prev, tenant_id, seq, event_type, subject, recorded_at, body),
            )
            chain.append(entry)
            if len(chain) > MEMORY_CAP:
                del chain[: len(chain) - MEMORY_CAP]
            return entry

    def read(self, tenant_id: str, after_seq: int, limit: int) -> list[Entry]:
        with self._lock:
            chain = list(self._chains.get(tenant_id, []))
        return [e for e in chain if e.seq > after_seq][:limit]

    def head(self, tenant_id: str) -> tuple[int, str, int]:
        with self._lock:
            chain = self._chains.get(tenant_id) or []
            if not chain:
                return 0, GENESIS, 0
            return chain[-1].seq, chain[-1].entry_hash, len(chain)

    # Tests only: simulate someone with write access to storage.
    def tamper(self, tenant_id: str, index: int, **changes: Any) -> None:
        with self._lock:
            chain = self._chains[tenant_id]
            chain[index] = Entry(**{**asdict(chain[index]), **changes})

    def drop(self, tenant_id: str, index: int) -> None:
        with self._lock:
            del self._chains[tenant_id][index]


class PostgresBackend:
    name = "postgres"

    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    def append(self, tenant_id: str, event_type: str, subject: str, recorded_at: str, body: str) -> Entry:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text("SELECT * FROM public.fn_audit_append(:t, :e, :s, :a, :b)"),
                {"t": tenant_id, "e": event_type, "s": subject, "a": recorded_at, "b": body},
            ).mappings().one()
        return Entry(
            tenant_id, int(row["seq"]), event_type, subject, recorded_at, body,
            str(row["prev_hash"]), str(row["entry_hash"]),
        )

    def read(self, tenant_id: str, after_seq: int, limit: int) -> list[Entry]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            rows = session.execute(
                sa.text("SELECT * FROM public.fn_audit_read(:t, :after, :lim)"),
                {"t": tenant_id, "after": after_seq, "lim": limit},
            ).mappings().all()
        return [
            Entry(
                tenant_id, int(r["seq"]), str(r["event_type"]), str(r["subject"]), str(r["recorded_at"]),
                str(r["body"]), str(r["prev_hash"]).strip(), str(r["entry_hash"]).strip(),
            )
            for r in rows
        ]

    def head(self, tenant_id: str) -> tuple[int, str, int]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text("SELECT * FROM public.fn_audit_head(:t)"), {"t": tenant_id}
            ).mappings().one()
        return int(row["seq"]), str(row["entry_hash"]).strip(), int(row["entries"])


def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


_MEMORY = MemoryBackend()
_BACKEND: Optional[Backend] = None
_BACKEND_FOR: Optional[tuple] = None
_FORCED = False
_INIT_LOCK = threading.Lock()
_FAILURES = {"append": 0}


def _setting() -> tuple:
    return (durable_mode(), bool(os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip()))


def _probe() -> Backend:
    mode = durable_mode()
    if mode == "off" or (mode == "auto" and not os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip()):
        return _MEMORY
    try:
        import sqlalchemy as sa

        from app.db.session import get_default_session_factory

        factory = get_default_session_factory()
        session = factory()
        try:
            with session.begin():
                session.execute(
                    sa.text("SELECT 1 FROM pg_proc WHERE proname = 'fn_audit_append'")
                ).one()
        finally:
            session.close()
        logger.info("audit chain in postgres")
        return PostgresBackend(factory)
    except Exception as exc:  # noqa: BLE001
        if mode == "on":
            logger.exception("AGENTOPS_GUARD_DURABLE=on but the audit chain table is missing")
            raise
        logger.warning("audit chain unavailable in postgres; using this process's memory: %s", exc)
        return _MEMORY


def backend() -> Backend:
    """Postgres when durable mode is on and the table exists, else this process's memory.
    Chosen again if the durable setting changes."""
    global _BACKEND, _BACKEND_FOR
    with _INIT_LOCK:
        if _FORCED and _BACKEND is not None:
            return _BACKEND
        setting = _setting()
        if _BACKEND is None or _BACKEND_FOR != setting:
            _BACKEND = _probe()
            _BACKEND_FOR = setting
        return _BACKEND


def use_backend(new: Optional[Backend]) -> None:
    """Tests: force a backend (None = choose again on next use, with fresh memory)."""
    global _BACKEND, _BACKEND_FOR, _FORCED, _MEMORY
    with _INIT_LOCK:
        if new is None:
            _MEMORY = MemoryBackend()
        _BACKEND = new
        _BACKEND_FOR = None
        _FORCED = new is not None
        _FAILURES["append"] = 0


def append_failures() -> int:
    return _FAILURES["append"]


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------
def append(tenant_id: str, event_type: str, subject: str, data: dict[str, Any]) -> Optional[Entry]:
    """Add one entry. Never raises: the guard keeps working if the audit store is down,
    and the failure is logged and counted (shown by verify())."""
    try:
        if not EVENT_RE.match(event_type):
            raise ValueError(f"invalid audit event type {event_type!r}")
        body = canonical_body(data)
        if len(body) > MAX_BODY:
            body = canonical_body({"truncated": True, "sha256": hashlib.sha256(body.encode()).hexdigest()})
        recorded_at = datetime.now(timezone.utc).isoformat()
        return backend().append(_clean(tenant_id, 128), event_type, _clean(subject, 200), recorded_at, body)
    except Exception:  # noqa: BLE001
        _FAILURES["append"] += 1
        logger.exception("audit chain append failed (%s for tenant %s)", event_type, tenant_id)
        return None


def entries(tenant_id: str, after_seq: int = 0, limit: int = 100) -> list[Entry]:
    return backend().read(tenant_id, max(0, after_seq), max(1, min(limit, PAGE)))


def iter_entries(tenant_id: str, after_seq: int = 0) -> Iterator[Entry]:
    after = after_seq
    while True:
        page = backend().read(tenant_id, after, PAGE)
        if not page:
            return
        yield from page
        after = page[-1].seq
        if len(page) < PAGE:
            return


def _checkpoint_claims(tenant_id: str, seq: int, entry_hash: str, issued_at: str) -> dict[str, Any]:
    return {"tenant_id": tenant_id, "seq": seq, "entry_hash": entry_hash, "issued_at": issued_at}


def checkpoint(tenant_id: str) -> dict[str, Any]:
    """The current head, signed by the server. Keep it outside the database."""
    from app.audit import signing

    seq, head_hash, count = backend().head(tenant_id)
    claims = _checkpoint_claims(tenant_id, seq, head_hash, datetime.now(timezone.utc).isoformat())
    return {**claims, "entries": count, "signature": signing.sign("audit-checkpoint", claims)}


def verify_checkpoint_signature(cp: dict[str, Any]) -> str:
    from app.audit import signing

    try:
        claims = _checkpoint_claims(str(cp["tenant_id"]), int(cp["seq"]), str(cp["entry_hash"]), str(cp["issued_at"]))
    except (KeyError, TypeError, ValueError):
        return "invalid"
    return signing.verify("audit-checkpoint", claims, cp.get("signature"))


def _check_signature_entry(entry: Entry) -> Optional[str]:
    """Approval signatures are re-verified too. Returns a problem, or None."""
    if entry.event_type != APPROVAL_SIGNED:
        return None
    from app.approvals import signatures

    try:
        data = json.loads(entry.body)
        result = signatures.verify_record(data["claims"], data["record"])
    except (ValueError, KeyError, TypeError):
        return "approval signature entry is unreadable"
    if result["server"] in {"invalid"} or result["reviewer"] == "invalid":
        return f"approval signature does not verify (server: {result['server']}, reviewer: {result['reviewer']})"
    return None


def verify(tenant_id: str, checkpoint_in: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Walk the whole chain. Reports the first broken link, if any."""
    report: dict[str, Any] = {
        "tenant_id": tenant_id,
        "ok": True,
        "entries": 0,
        "head_seq": 0,
        "head_hash": GENESIS,
        "first_seq": None,
        "broken_at": None,
        "problem": None,
        "signature_problems": [],
        "checkpoint": None,
        "storage": backend().name,
        "append_failures_this_process": append_failures(),
    }
    expected_seq: Optional[int] = None
    prev_hash = GENESIS
    seen_checkpoint = False
    cp_seq = None
    if checkpoint_in is not None:
        sig_state = verify_checkpoint_signature(checkpoint_in)
        cp_seq = int(checkpoint_in.get("seq") or 0)
        report["checkpoint"] = {"seq": cp_seq, "signature": sig_state, "matches": None}
        if str(checkpoint_in.get("tenant_id")) != tenant_id:
            report["checkpoint"]["matches"] = False
            report.update(ok=False, problem="checkpoint is for another tenant")
            return report

    def fail(seq: int, problem: str) -> dict[str, Any]:
        report.update(ok=False, broken_at=seq, problem=problem)
        return report

    for entry in iter_entries(tenant_id):
        if expected_seq is None:
            report["first_seq"] = entry.seq
            if entry.seq != 1:
                if backend().name == "postgres":
                    return fail(entry.seq, f"chain starts at {entry.seq}: entries 1..{entry.seq - 1} are missing")
                # Memory backend keeps only the newest entries; start from what is kept.
                prev_hash = entry.prev_hash
            expected_seq = entry.seq
        if entry.seq != expected_seq:
            return fail(expected_seq, f"entry {expected_seq} is missing (next present is {entry.seq})")
        if entry.prev_hash != prev_hash:
            return fail(entry.seq, "previous-hash link does not match the entry before it")
        recomputed = compute_hash(
            entry.prev_hash, entry.tenant_id, entry.seq, entry.event_type, entry.subject, entry.recorded_at, entry.body
        )
        if recomputed != entry.entry_hash:
            return fail(entry.seq, "entry content does not match its hash (edited)")
        problem = _check_signature_entry(entry)
        if problem and len(report["signature_problems"]) < 20:
            report["signature_problems"].append({"seq": entry.seq, "problem": problem})
        if cp_seq is not None and entry.seq == cp_seq:
            seen_checkpoint = True
            report["checkpoint"]["matches"] = entry.entry_hash == str(checkpoint_in.get("entry_hash"))
        prev_hash = entry.entry_hash
        report["entries"] += 1
        report["head_seq"] = entry.seq
        report["head_hash"] = entry.entry_hash
        expected_seq = entry.seq + 1

    if report["signature_problems"]:
        report.update(ok=False, problem=report["problem"] or "one or more approval signatures do not verify")
    if checkpoint_in is not None:
        cp = report["checkpoint"]
        if cp_seq == 0:
            cp["matches"] = str(checkpoint_in.get("entry_hash")) == GENESIS
        elif not seen_checkpoint:
            cp["matches"] = False
            report.update(
                ok=False,
                broken_at=cp_seq,
                problem=f"checkpoint entry {cp_seq} is gone: the chain was cut back to {report['head_seq']}",
            )
        if cp["matches"] is False and report["problem"] is None:
            report.update(ok=False, broken_at=cp_seq, problem="chain differs from the checkpoint (rewritten)")
        if cp["signature"] == "invalid":
            report.update(ok=False, problem=report["problem"] or "checkpoint signature is invalid")
    return report
