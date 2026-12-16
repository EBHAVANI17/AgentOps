"""
Unit Test Suite for Phase 4.4 Execution Sandboxing & Containment.
Architecture Baseline: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)

Covers:
1. Workload Trust Profiles A-D (ADR-04)
2. Untrusted User GPU Execution Strict Fail-Closed Guard (Profile C)
3. Process Watchdog Execution Deadline & Two-Phase Escalation (ADR-08)
4. Multi-Model Domestic Sovereignty Routing & Confined Failover (ADR-05)
5. Tenant Token Rate Limiter & Quota Management
"""

import time
import pytest

from app.sandboxes.profiles import (
    UntrustedGPUExecutionForbiddenError,
    UnsupportedHardwareError,
    WorkloadTrustProfile,
    WorkloadTrustProfileManager,
)
from app.sandboxes.watchdog import ProcessWatchdog
from app.models.router import (
    ModelProviderEndpoint,
    MultiModelRouter,
    NoCompliantProviderError,
    SovereigntyViolationError,
)
from app.models.quotas import QuotaExceededError, TenantQuotaManager


class TestPhase44TrustProfiles:
    def test_profile_a_cpu_workload(self):
        config = WorkloadTrustProfileManager.evaluate_profile(
            requested_gpu=False,
            is_user_code=True,
        )
        assert config.profile == WorkloadTrustProfile.PROFILE_A
        assert config.network_enabled is False
        assert len(config.device_nodes) == 0

    def test_profile_b_trusted_gpu_workload(self):
        config = WorkloadTrustProfileManager.evaluate_profile(
            requested_gpu=True,
            is_user_code=False,
            binary_name="vllm",
            weights_signature_verified=True,
        )
        assert config.profile == WorkloadTrustProfile.PROFILE_B
        assert "/dev/nvidiactl" in config.device_nodes
        assert config.network_enabled is False  # Revoked network (--unshare-net)

    def test_profile_b_rejects_unverified_weights(self):
        with pytest.raises(ValueError, match="must possess verified cryptographic signatures"):
            WorkloadTrustProfileManager.evaluate_profile(
                requested_gpu=True,
                is_user_code=False,
                binary_name="vllm",
                weights_signature_verified=False,
            )

    def test_profile_c_untrusted_gpu_strictly_fails_closed(self):
        """Security Guard: Untrusted user GPU execution must raise 403 Forbidden."""
        with pytest.raises(UntrustedGPUExecutionForbiddenError, match="Profile C Violation"):
            WorkloadTrustProfileManager.evaluate_profile(
                requested_gpu=True,
                is_user_code=True,  # User code requesting GPU
            )


class TestPhase44ProcessWatchdog:
    def test_watchdog_escalation(self):
        actions = []
        # Fast timers for unit test: 0.05s deadline, 0.05s grace
        watchdog = ProcessWatchdog(
            deadline_seconds=0.05,
            grace_period_seconds=0.05,
            on_graceful_terminate=lambda: actions.append("TERM"),
            on_force_kill=lambda: actions.append("KILL"),
        )
        watchdog.start()
        time.sleep(0.15)

        assert watchdog.has_timed_out is True
        assert watchdog.has_escalated_to_kill is True
        assert actions == ["TERM", "KILL"]

    def test_watchdog_normal_cancel(self):
        actions = []
        watchdog = ProcessWatchdog(
            deadline_seconds=0.2,
            grace_period_seconds=0.1,
            on_graceful_terminate=lambda: actions.append("TERM"),
        )
        watchdog.start()
        # Simulated fast completion
        time.sleep(0.05)
        watchdog.cancel()
        time.sleep(0.2)

        assert watchdog.has_timed_out is False
        assert len(actions) == 0


class TestPhase44SovereigntyRouter:
    def test_domestic_routing_and_confined_failover(self):
        router = MultiModelRouter()
        # EU endpoints
        router.register_endpoint(ModelProviderEndpoint("eu-primary", "gpt-4", "eu-central-1", is_healthy=True, priority=1))
        router.register_endpoint(ModelProviderEndpoint("eu-fallback", "claude-3", "eu-central-1", is_healthy=True, priority=2))
        # US endpoint
        router.register_endpoint(ModelProviderEndpoint("us-primary", "gemini-pro", "us-east-1", is_healthy=True, priority=1))

        # 1. Primary EU routed
        ep = router.route_request("eu-central-1")
        assert ep.provider_id == "eu-primary"

        # 2. Mark primary EU unhealthy -> Failover to fallback EU
        router._endpoints[0].is_healthy = False
        ep_fallback = router.route_request("eu-central-1")
        assert ep_fallback.provider_id == "eu-fallback"

        # 3. Mark both EU unhealthy -> Cannot cross border to US! Must fail closed!
        router._endpoints[1].is_healthy = False
        with pytest.raises(NoCompliantProviderError, match="Failover across borders forbidden"):
            router.route_request("eu-central-1")


class TestPhase44TenantQuotas:
    def test_token_bucket_rate_limiting(self):
        qm = TenantQuotaManager(default_capacity=1000, default_fill_rate=100.0)

        # Consume 800 tokens
        assert qm.consume_tokens("tenant-a", 800) is True

        # Attempt to consume 500 more -> Exceeds capacity!
        with pytest.raises(QuotaExceededError, match="quota exceeded"):
            qm.consume_tokens("tenant-a", 500)
