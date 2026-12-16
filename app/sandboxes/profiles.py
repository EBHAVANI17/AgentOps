"""
AgentOps Platform — Workload Trust Profiles & Hardware Isolation Manager.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-04 GPU & Hardware Trust Profiles (AUDIT3-04)

Defines and enforces the four explicit Workload Trust Profiles:
- Profile A: CPU-Only Workload (gVisor runsc / Bubblewrap / Job Objects)
- Profile B: Trusted GPU Workload (allowlisted binaries, signed weights, minimal device nodes)
- Profile C: Untrusted User GPU Workload (FAILS CLOSED: 403 Forbidden)
- Profile D: Unsupported Exotic Accelerator (FAILS CLOSED: 501 Not Implemented)
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Dict, List, Optional, Set


class WorkloadTrustProfile(StrEnum):
    PROFILE_A = "PROFILE_A"  # CPU-Only (gVisor / Bubblewrap / Job Objects)
    PROFILE_B = "PROFILE_B"  # Trusted GPU (Signed weights, static binaries)
    PROFILE_C = "PROFILE_C"  # Untrusted User GPU (Fails Closed)
    PROFILE_D = "PROFILE_D"  # Unsupported Accelerator (Fails Closed)


class UntrustedGPUExecutionForbiddenError(Exception):
    """Raised when untrusted code attempts to request GPU access (Profile C)."""
    pass


class UnsupportedHardwareError(Exception):
    """Raised when unsupported accelerator hardware is requested (Profile D)."""
    pass


@dataclass(frozen=True)
class SandboxSecurityConfig:
    profile: WorkloadTrustProfile
    memory_limit_mb: int = 512
    cpu_shares: int = 1024
    network_enabled: bool = False
    device_nodes: tuple[str, ...] = ()
    read_only_root: bool = True
    tmpfs_mounts: tuple[str, ...] = ("/tmp", "/run")


class WorkloadTrustProfileManager:
    """
    Enforces hardware trust profiles and generates sandbox isolation configs.
    """

    ALLOWED_PROFILE_B_BINARIES: Set[str] = {
        "vllm", "tgi", "llama.cpp", "triton-server", "agentops-worker"
    }

    ALLOWED_GPU_DEVICE_NODES: tuple[str, ...] = (
        "/dev/nvidia0",
        "/dev/nvidiactl",
        "/dev/nvidia-uvm",
    )

    @classmethod
    def evaluate_profile(
        cls,
        requested_gpu: bool,
        is_user_code: bool,
        binary_name: Optional[str] = None,
        weights_signature_verified: bool = False,
    ) -> SandboxSecurityConfig:
        """
        Evaluate workload parameters and assign the appropriate SandboxSecurityConfig.
        Fails closed on unauthorized GPU access (Profile C) or unsupported configurations.
        """
        # 1. CPU-Only Workload (Profile A)
        if not requested_gpu:
            return SandboxSecurityConfig(
                profile=WorkloadTrustProfile.PROFILE_A,
                memory_limit_mb=1024,
                cpu_shares=1024,
                network_enabled=False,
                device_nodes=(),
                read_only_root=True,
            )

        # 2. Untrusted User GPU Code (Profile C) -> STRICTLY FAILS CLOSED
        if requested_gpu and is_user_code:
            raise UntrustedGPUExecutionForbiddenError(
                "Profile C Violation: Untrusted user code execution on GPU is strictly forbidden (403 Forbidden)."
            )

        # 3. Trusted GPU Workload (Profile B)
        if requested_gpu and not is_user_code:
            if binary_name not in cls.ALLOWED_PROFILE_B_BINARIES:
                raise ValueError(
                    f"Profile B Violation: Binary '{binary_name}' is not in the trusted GPU allowlist: {cls.ALLOWED_PROFILE_B_BINARIES}"
                )
            if not weights_signature_verified:
                raise ValueError(
                    "Profile B Violation: Model weights must possess verified cryptographic signatures."
                )

            return SandboxSecurityConfig(
                profile=WorkloadTrustProfile.PROFILE_B,
                memory_limit_mb=16384,
                cpu_shares=4096,
                network_enabled=False,  # Revoked network (--unshare-net)
                device_nodes=cls.ALLOWED_GPU_DEVICE_NODES,
                read_only_root=True,
            )

        # 4. Fallback Profile D
        raise UnsupportedHardwareError("Profile D: Unsupported hardware configuration requested.")
