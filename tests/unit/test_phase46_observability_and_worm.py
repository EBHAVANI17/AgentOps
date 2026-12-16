"""
Unit Test Suite for Phase 4.6 Observability, WORM Audit & Cryptographic Anchoring.
Architecture Baseline: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)

Covers:
1. Multi-Layer Sensitive Data Scrubber (Credentials, PII, Connection strings)
2. Append-Only Cryptographic Audit WAL & Tamper-Evident Chaining (ADR-09)
3. S3 WORM Micro-Anchoring with Full-Object SHA-256 (AUDIT3-03)
4. Disaster Recovery Contiguous Rehydration Pipeline (DAY5-CC-09)
5. RFC 3161 Time-Stamp Authority (TSA) Token Minting & Verification
"""

import pytest

from app.observability.scrubber import SensitiveDataScrubber
from app.audit.wal import AuditWALBuffer
from app.audit.s3_anchor import S3MicroAnchorEngine, S3MicroAnchorManifest
from app.audit.rehydration import (
    DisasterRecoveryRehydrationPipeline,
    SequenceGapDetectedError,
    SequenceOverlapDetectedError,
)
from app.audit.tsa import RFC3161TimestampService


class TestPhase46Scrubber:
    def test_scrubber_redacts_credentials_and_pii(self):
        raw = {
            "auth_header": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.secretpayloaddata12345",
            "db_url": "postgresql://admin:superSecretPass123@db.internal:5432/agentops",
            "api_key": "api_key = 'sk-live-abcdef1234567890'",
            "card": "Payment card: 4532 1122 3344 5566",
            "ssn": "SSN is 123-45-6789",
            "safe_field": "Normal tool output without secrets.",
        }

        cleaned = SensitiveDataScrubber.scrub_data(raw)
        assert "[REDACTED_BEARER_TOKEN]" in cleaned["auth_header"]
        assert "[REDACTED_CREDENTIALS]" in cleaned["db_url"]
        assert "superSecretPass123" not in cleaned["db_url"]
        assert "[REDACTED_API_KEY]" in cleaned["api_key"]
        assert "[REDACTED_CREDIT_CARD]" in cleaned["card"]
        assert "[REDACTED_SSN]" in cleaned["ssn"]
        assert cleaned["safe_field"] == "Normal tool output without secrets."


class TestPhase46AuditWAL:
    def test_wal_chaining_and_integrity_verification(self):
        wal = AuditWALBuffer(hmac_key="test-audit-key")
        e1 = wal.append("t1", "task_created", {"task": "A"})
        e2 = wal.append("t1", "tool_invoked", {"tool": "search"})
        e3 = wal.append("t1", "task_completed", {"status": "SUCCESS"})

        assert e1.sequence_number == 1
        assert e2.sequence_number == 2
        assert e3.sequence_number == 3
        assert e2.prev_hmac == e1.current_hmac
        assert e3.prev_hmac == e2.current_hmac

        # Verified pristine chain
        assert wal.verify_integrity() is True

    def test_wal_tamper_detection(self):
        wal = AuditWALBuffer(hmac_key="test-audit-key")
        wal.append("t1", "event_1", {"data": "original"})
        wal.append("t1", "event_2", {"data": "original"})

        # Adversarially tamper with payload of first entry
        tampered_entry = wal._entries[0]
        object.__setattr__(tampered_entry, "payload", {"data": "tampered_by_attacker"})

        # Integrity verification must catch tampering
        assert wal.verify_integrity() is False


class TestPhase46S3MicroAnchoring:
    def test_s3_micro_anchor_full_object_sha256(self):
        wal = AuditWALBuffer()
        e1 = wal.append("t1", "event_1", {"v": 1})
        e2 = wal.append("t1", "event_2", {"v": 2})

        engine = S3MicroAnchorEngine(bucket_name="compliance-vault")
        anchor = engine.create_anchor([e1, e2], retention_years=7)

        assert anchor.bucket == "compliance-vault"
        assert anchor.seq_start == 1
        assert anchor.seq_end == 2
        assert anchor.entry_count == 2
        assert anchor.object_lock_mode == "COMPLIANCE"
        assert len(anchor.full_object_sha256) == 64  # Valid SHA-256 hex digest


class TestPhase46DisasterRecoveryRehydration:
    def test_contiguous_rehydration_success(self):
        a1 = S3MicroAnchorManifest("a1", "b", "k1", 1, 100, 100, "hash1", "COMPLIANCE", "2033", "2026")
        a2 = S3MicroAnchorManifest("a2", "b", "k2", 101, 250, 150, "hash2", "COMPLIANCE", "2033", "2026")
        a3 = S3MicroAnchorManifest("a3", "b", "k3", 251, 500, 250, "hash3", "COMPLIANCE", "2033", "2026")

        report = DisasterRecoveryRehydrationPipeline.rehydrate_and_validate([a2, a1, a3])
        assert report.contiguous is True
        assert report.total_events == 500
        assert report.min_sequence == 1
        assert report.max_sequence == 500

    def test_rehydration_detects_sequence_gap(self):
        """DAY5-CC-09: Sequence gap must fail rehydration; naive max seq barred."""
        a1 = S3MicroAnchorManifest("a1", "b", "k1", 1, 100, 100, "hash1", "COMPLIANCE", "2033", "2026")
        # Missing 101..199!
        a2 = S3MicroAnchorManifest("a2", "b", "k2", 200, 300, 101, "hash2", "COMPLIANCE", "2033", "2026")

        with pytest.raises(SequenceGapDetectedError, match="DAY5-CC-09 Violation: Sequence gaps detected"):
            DisasterRecoveryRehydrationPipeline.rehydrate_and_validate([a1, a2])


class TestPhase46RFC3161TSA:
    def test_tsa_mint_and_verify(self):
        tsa = RFC3161TimestampService()
        data_hash = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

        token = tsa.request_timestamp(data_hash)
        assert token.digest_algorithm == "SHA-256"
        assert token.hashed_message == data_hash

        assert tsa.verify_timestamp(token, data_hash) is True
        assert tsa.verify_timestamp(token, "wrong_hash" * 4) is False
