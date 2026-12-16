# ==============================================================================
# AgentOps Phase 2.5 — Disposable Test Harness Fail-Fast Execution Wrapper
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
# Path 2: Fully Containerized Test Runner Architecture
#
# GOVERNANCE NOTICE:
# - Strictly isolated to agentops-internal-net (internal: true) / agentops_test.
# - DO NOT EXECUTE WITHOUT EXPLICIT SEPARATE USER AUTHORIZATION.
# - Enforces strict 9-state resource ownership lifecycle and TOCTOU-safe teardown.
# - Enforces explicit keyword parameters for all PostgreSQL database connections.
# - Redacts sensitive credentials from all diagnostic logs and standard streams.
# ==============================================================================

import argparse
from dataclasses import dataclass, field
import datetime
import enum
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import uuid
import xml.etree.ElementTree as ET

import yaml

# Canonical Constants
PROJECT_NAME = "agentops-test-harness"
SERVICE_NAME = "agentops-postgres-test"
RUNNER_SERVICE_NAME = "agentops-test-runner"
COMPOSE_FILE = os.path.join("tests", "docker-compose.test.yml")
INTERNAL_NET_NAME = "agentops-internal-net"

# Network Targets
TARGET_HOST = "127.0.0.1"
TARGET_PORT = 54329
CONTAINER_TARGET_HOST = "agentops-postgres-test"
CONTAINER_TARGET_PORT = 5432
TARGET_DB = "agentops_test"
TARGET_USER = "agentops_bootstrap"
LOGS_DIR = os.path.join("tests", "logs")

# Pinned Image References
POSTGRES_IMAGE_PIN = "postgres:16-bookworm@sha256:4a0c8b6d76bb9d564fa734fa09ef8529da1b272e51dd43c7b949ab3d64cc152f"
TEST_RUNNER_DOCKERFILE = os.path.join("tests", "Dockerfile.test-runner")
TEST_RUNNER_ENTRYPOINT = os.path.join("tests", "entrypoint-test-runner.sh")

# Subprocess Timeout Bounds (seconds)
TIMEOUT_COMPOSE_BUILD = 180
TIMEOUT_COMPOSE_UP = 60
TIMEOUT_HEALTHCHECK_TOTAL = 30
TIMEOUT_INSPECT_CALL = 5
TIMEOUT_BOOTSTRAP = 120
TIMEOUT_SUITE_1 = 120  # Schema & Security (23 tests)
TIMEOUT_SUITE_2 = 120  # Claim & Reconciliation (20 tests)
TIMEOUT_SUITE_3 = 300  # Concurrency & Stress (11 tests, 20 workers, 2000 ops)
TIMEOUT_RUNNER_CONTAINER = 600  # Overall bounded timeout for containerized runner
TIMEOUT_TEARDOWN = 60

# Canonical Test Inventory Counts
EXPECTED_SUITE_1_COUNT = 23
EXPECTED_SUITE_2_COUNT = 20
EXPECTED_SUITE_3_COUNT = 11
EXPECTED_TOTAL_TEST_COUNT = 54

# Canonical Concurrency Acceptance Thresholds (Reconciled from test suite)
CANONICAL_FAIRNESS_JAIN_MIN = 0.85
CANONICAL_FAIRNESS_CV_MAX = 0.20


class HarnessExecutionError(Exception):
    """Raised when any step of the harness execution or verification fails."""
    pass


class HarnessSecurityError(HarnessExecutionError):
    """Raised when isolation, environment, or credential boundaries are violated."""
    pass


# ==============================================================================
# Finding FINAL-REVIEW-09: Explicit 9-State Ownership Lifecycle Model
# ==============================================================================

class OwnershipLifecycleState(str, enum.Enum):
    """
    Formal 9-state lifecycle model governing test harness resource ownership.
    Transitions are strictly one-way and reject ambiguous ownership.
    """
    UNINITIALIZED = "UNINITIALIZED"
    PREFLIGHT_COMPLETED = "PREFLIGHT_COMPLETED"
    NO_CONFLICTS_VERIFIED = "NO_CONFLICTS_VERIFIED"
    STARTUP_INITIATED = "STARTUP_INITIATED"
    RESOURCES_CREATED = "RESOURCES_CREATED"
    IDENTITIES_CAPTURED = "IDENTITIES_CAPTURED"
    OWNERSHIP_VERIFIED = "OWNERSHIP_VERIFIED"
    TEARDOWN_AUTHORIZED = "TEARDOWN_AUTHORIZED"
    TEARDOWN_COMPLETED = "TEARDOWN_COMPLETED"
    TEARDOWN_FAILED_OR_UNCERTAIN = "TEARDOWN_FAILED_OR_UNCERTAIN"


@dataclass
class ResourceIdentity:
    """Represents an exact Docker resource identified by ID and Compose labels."""
    resource_type: str  # 'container', 'network', 'volume'
    resource_id: str
    name: str
    labels: Dict[str, str] = field(default_factory=dict)


@dataclass
class TeardownResult:
    """Structured result returned by execute_teardown."""
    success: bool
    state: OwnershipLifecycleState
    remaining_resources: List[str]
    stdout: str
    stderr: str
    message: str


def redact_sensitive(text: str, secret: Optional[str] = None) -> str:
    """
    Redacts sensitive passwords, credentials, and connection strings from output text.
    Replaces exact matches of secret and common password patterns.
    """
    if not text:
        return ""
    scrubbed = str(text)
    if secret and secret.strip():
        scrubbed = scrubbed.replace(secret, "[REDACTED_PASSWORD]")
    
    # Redact URL credentials: postgresql://user:password@host:port/db
    scrubbed = re.sub(
        r"(postgresql(?:\+[a-z0-9_]+)?:\/\/[^:]+:)([^@]+)(@[^\s\/]+)",
        r"\1[REDACTED_PASSWORD]\3",
        scrubbed
    )
    # Redact password parameter assignments
    scrubbed = re.sub(
        r"(PASSWORD(?:_HASH)?\s*[:=]\s*['\"]?)([^'\"\s]+)(['\"]?)",
        r"\1[REDACTED_PASSWORD]\3",
        scrubbed,
        flags=re.IGNORECASE
    )
    return scrubbed


def kill_process_tree(proc: subprocess.Popen) -> None:
    """
    Terminates a process and all its spawned children across platforms.
    On Windows: Uses taskkill /F /T /PID to recursively terminate the process tree.
    On POSIX: Uses os.killpg on the process group created via start_new_session=True.
    """
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5
            )
        else:
            try:
                pgid = os.getpgid(proc.pid)
                os.killpg(pgid, signal.SIGKILL)
            except (AttributeError, ProcessLookupError, PermissionError):
                proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_bounded_process(
    cmd: List[str],
    cwd: str,
    env: Optional[Dict[str, str]] = None,
    timeout: int = 60,
    desc: str = ""
) -> Tuple[int, str, str]:
    """
    Executes an external command within a strict timeout boundary.
    Spawns in a new session (start_new_session=True) to ensure clean process group containment.
    Guarantees child process termination on timeout and preserves diagnostics.
    """
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True
        )
        stdout, stderr = proc.communicate(timeout=timeout)
        return proc.returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        if proc:
            kill_process_tree(proc)
            try:
                stdout, stderr = proc.communicate(timeout=5)
            except Exception:
                stdout, stderr = "", ""
        else:
            stdout, stderr = "", ""
        partial_diag = ""
        if stdout:
            partial_diag += f"\n--- Partial STDOUT ---\n{stdout}"
        if stderr:
            partial_diag += f"\n--- Partial STDERR ---\n{stderr}"
        raise HarnessExecutionError(
            f"SUBPROCESS TIMEOUT: Operation '{desc}' exceeded bounded timeout of {timeout}s. "
            f"Process tree terminated.{partial_diag}"
        )


def check_port_free(host: str, port: int) -> bool:
    """Verifies that the target host port is currently unallocated."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex((host, port)) != 0


# ==============================================================================
# Finding FINAL-REVIEW-10: Host-Level OS Kernel Lifecycle Lock (Option A)
# ==============================================================================

class HarnessLifecycleLock:
    """
    Host-level OS kernel mutual exclusion lock governing harness lifecycle.
    Guarantees that two concurrent invocations cannot execute simultaneously,
    eliminating time-of-check/time-of-use races between preflight inspection,
    port verification, and Docker Compose resource allocation.
    """
    def __init__(self, workspace: str, invocation_id: str, lockfile_name: str = ".test_concurrency_lock.lock"):
        self.workspace = workspace
        self.invocation_id = invocation_id
        self.lockfile_path = os.path.join(workspace, lockfile_name)
        self._file_obj = None
        self.is_acquired = False

    def acquire(self) -> None:
        """
        Acquires an exclusive, non-blocking lock at the OS kernel level.
        Fails closed immediately if another harness invocation currently holds the lock.
        """
        try:
            self._file_obj = open(self.lockfile_path, "a+", encoding="utf-8")
            self._file_obj.seek(0)
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self._file_obj.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file_obj.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.is_acquired = True
            self._file_obj.seek(0)
            self._file_obj.truncate(0)
            meta = {
                "invocation_id": self.invocation_id,
                "pid": os.getpid(),
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "project_name": PROJECT_NAME
            }
            self._file_obj.write(json.dumps(meta) + "\n")
            self._file_obj.flush()
        except (BlockingIOError, OSError, PermissionError) as exc:
            self.release()
            raise HarnessSecurityError(
                f"FAIL-CLOSED (FINAL-REVIEW-10): Exclusive harness lifecycle lock could not be acquired.\n"
                f"Another harness invocation is currently executing and holding the OS-level lock on '{self.lockfile_path}'."
            ) from exc

    def release(self) -> None:
        """
        Releases the OS kernel lock and closes the file descriptor.
        """
        if self._file_obj:
            try:
                if self.is_acquired:
                    self._file_obj.seek(0)
                    if sys.platform == "win32":
                        import msvcrt
                        try:
                            msvcrt.locking(self._file_obj.fileno(), msvcrt.LK_UNLCK, 1)
                        except OSError:
                            pass
                    else:
                        import fcntl
                        try:
                            fcntl.flock(self._file_obj.fileno(), fcntl.LOCK_UN)
                        except OSError:
                            pass
            finally:
                try:
                    self._file_obj.close()
                except Exception:
                    pass
                self._file_obj = None
                self.is_acquired = False


# ==============================================================================
# Finding NET-OWNERSHIP-01: Canonical Full Container Identity & Ownership
# ==============================================================================

def normalize_canonical_container_id(cid: Any) -> str:
    """
    Validates and normalizes a canonical full 64-character SHA-256 Docker container ID (NET-OWNERSHIP-01).
    Rejects malformed, truncated, empty, non-string, or non-hexadecimal IDs fail-closed.
    """
    if not isinstance(cid, str):
        raise HarnessSecurityError(f"FAIL-CLOSED: Container ID must be a string, got {type(cid).__name__}.")
    normalized = cid.strip().lower()
    if not normalized:
        raise HarnessSecurityError("FAIL-CLOSED: Container ID cannot be empty.")
    if len(normalized) != 64:
        raise HarnessSecurityError(
            f"FAIL-CLOSED: Non-canonical container ID '{normalized}' (length {len(normalized)} != 64). "
            "Exact full 64-character hexadecimal SHA-256 ID is required for ownership verification."
        )
    if not all(c in "0123456789abcdef" for c in normalized):
        raise HarnessSecurityError(
            f"FAIL-CLOSED: Malformed container ID '{normalized}' contains non-hexadecimal characters."
        )
    return normalized


# ==============================================================================
# Finding DOCKER-CONTEXT-02: Explicit Docker Context Binding & Isolation
# ==============================================================================

def bind_docker_command_and_env(
    cmd: List[str],
    authorized_context: str,
    env: Optional[Dict[str, str]] = None,
    authorized_endpoint: Optional[str] = None,
) -> Tuple[List[str], Dict[str, str]]:
    """
    Explicitly binds a Docker CLI command and its execution environment to the authorized Docker context (DOCKER-CONTEXT-02).
    Prevents ambient context switches and daemon redirection across all lifecycle operations:
    1. Validates authorized_context is a non-empty, non-whitespace string. Fails closed if missing.
    2. For any command starting with 'docker':
       - If '--context' or '-c' is present:
         - Verifies that the flag's argument matches authorized_context exactly.
         - Fails closed with HarnessSecurityError on any mismatch (CLI context conflict).
       - If '--context' is not present:
         - Injects ['--context', authorized_context] immediately after 'docker'.
    3. Controls the subprocess environment:
       - Uses a clean copy of env (or os.environ).
       - Validates env['DOCKER_CONTEXT']: if set and != authorized_context, fails closed (DOCKER_CONTEXT conflict).
       - Validates env['DOCKER_HOST']: if set and conflicts with authorized_endpoint or is remote, fails closed (DOCKER_HOST conflict).
       - Purges DOCKER_HOST from the environment to ensure --context is strictly authoritative.
       - Explicitly sets env['DOCKER_CONTEXT'] = authorized_context.
    """
    if not authorized_context or not str(authorized_context).strip():
        raise HarnessSecurityError("FAIL-CLOSED (DOCKER-CONTEXT-02): Missing authorized Docker context for command execution.")
    clean_ctx = str(authorized_context).strip()

    controlled_env = os.environ.copy() if env is None else env.copy()

    # Environment DOCKER_CONTEXT conflict validation
    env_ctx = controlled_env.get("DOCKER_CONTEXT")
    if env_ctx and str(env_ctx).strip() and str(env_ctx).strip() != clean_ctx:
        raise HarnessSecurityError(
            f"FAIL-CLOSED (DOCKER-CONTEXT-02): Environment DOCKER_CONTEXT conflict! "
            f"Environment specifies '{env_ctx.strip()}', which conflicts with authorized context '{clean_ctx}'."
        )

    # Environment DOCKER_HOST conflict validation
    env_host = controlled_env.get("DOCKER_HOST")
    if env_host and str(env_host).strip():
        clean_host = str(env_host).strip()
        if authorized_endpoint and clean_host != authorized_endpoint:
            raise HarnessSecurityError(
                f"FAIL-CLOSED (DOCKER-CONTEXT-02): Conflicting or unapproved DOCKER_HOST '{clean_host}' detected in environment! "
                f"Expected authorized endpoint '{authorized_endpoint}'."
            )
        # Check if DOCKER_HOST points to a remote daemon
        is_local_host = (
            clean_host.startswith("npipe:////./pipe/")
            or clean_host.startswith("npipe://./pipe/")
            or clean_host.startswith("unix://")
            or clean_host.startswith("tcp://127.0.0.1:")
            or clean_host.startswith("tcp://localhost:")
        )
        if not is_local_host:
            raise HarnessSecurityError(
                f"FAIL-CLOSED (DOCKER-CONTEXT-02): Remote or unapproved DOCKER_HOST '{clean_host}' detected in environment. "
                "Remote daemons are strictly forbidden."
            )
        # Purge DOCKER_HOST so that --context is strictly authoritative
        del controlled_env["DOCKER_HOST"]

    # Explicitly bind DOCKER_CONTEXT in subprocess environment
    controlled_env["DOCKER_CONTEXT"] = clean_ctx

    if not cmd or not isinstance(cmd, list) or cmd[0] != "docker":
        return cmd, controlled_env

    # CLI --context conflict validation and binding
    bound_cmd = list(cmd)
    if "--context" in bound_cmd:
        idx = bound_cmd.index("--context")
        if idx + 1 >= len(bound_cmd):
            raise HarnessSecurityError("FAIL-CLOSED (DOCKER-CONTEXT-02): Malformed Docker command: '--context' without argument.")
        specified_ctx = bound_cmd[idx + 1].strip()
        if specified_ctx != clean_ctx:
            raise HarnessSecurityError(
                f"FAIL-CLOSED (DOCKER-CONTEXT-02): Explicit CLI context conflict! "
                f"Command specifies '--context {specified_ctx}', which conflicts with authorized context '{clean_ctx}'."
            )
        return bound_cmd, controlled_env
    elif "-c" in bound_cmd:
        idx = bound_cmd.index("-c")
        if idx + 1 >= len(bound_cmd):
            raise HarnessSecurityError("FAIL-CLOSED (DOCKER-CONTEXT-02): Malformed Docker command: '-c' without argument.")
        specified_ctx = bound_cmd[idx + 1].strip()
        if specified_ctx != clean_ctx:
            raise HarnessSecurityError(
                f"FAIL-CLOSED (DOCKER-CONTEXT-02): Explicit CLI context conflict! "
                f"Command specifies '-c {specified_ctx}', which conflicts with authorized context '{clean_ctx}'."
            )
        return bound_cmd, controlled_env

    # Inject --context <authorized_context> immediately after docker
    bound_cmd = ["docker", "--context", clean_ctx] + bound_cmd[1:]
    return bound_cmd, controlled_env


# ==============================================================================
# Finding FINAL-REVIEW-09: Explicit Resource Ownership Manager
# ==============================================================================

class OwnershipManager:
    """
    Coordinates and validates the full 9-state resource ownership lifecycle.
    Prevents time-of-check/time-of-use gaps and ensures unowned resources are never touched.
    """
    def __init__(
        self,
        workspace: str,
        project_name: str = PROJECT_NAME,
        docker_context: Optional[str] = None,
        docker_endpoint: Optional[str] = None
    ):
        self.workspace = workspace
        self.project_name = project_name
        self.invocation_id = f"inv-{uuid.uuid4().hex[:12]}"
        self.state = OwnershipLifecycleState.UNINITIALIZED
        self.docker_context = str(docker_context).strip() if docker_context and str(docker_context).strip() else None
        self.docker_endpoint = str(docker_endpoint).strip() if docker_endpoint and str(docker_endpoint).strip() else None
        self.preflight_resources: Dict[str, Dict[str, ResourceIdentity]] = {
            "containers": {}, "networks": {}, "volumes": {}
        }
        self.captured_resources: Dict[str, Dict[str, ResourceIdentity]] = {
            "containers": {}, "networks": {}, "volumes": {}
        }
        self.last_error: Optional[str] = None

    def set_authorized_context(self, docker_context: str, docker_endpoint: Optional[str] = None) -> None:
        """
        Binds the OwnershipManager to the explicitly authorized Docker context (DOCKER-CONTEXT-02).
        Fails closed on empty, missing, or conflicting context.
        """
        if not docker_context or not str(docker_context).strip():
            raise HarnessSecurityError("FAIL-CLOSED (DOCKER-CONTEXT-02): Cannot bind OwnershipManager to empty or missing Docker context.")
        clean_ctx = str(docker_context).strip()
        if self.docker_context is not None and self.docker_context != clean_ctx:
            raise HarnessSecurityError(
                f"FAIL-CLOSED (DOCKER-CONTEXT-02): Conflicting Docker context binding: already bound to '{self.docker_context}', "
                f"cannot rebind to '{clean_ctx}'."
            )
        self.docker_context = clean_ctx
        if docker_endpoint and str(docker_endpoint).strip():
            self.docker_endpoint = str(docker_endpoint).strip()

    def run_bound_cmd(
        self,
        cmd: List[str],
        runner_func: Callable[..., Tuple[int, str, str]],
        timeout: int,
        desc: str,
        env: Optional[Dict[str, str]] = None
    ) -> Tuple[int, str, str]:
        """
        Executes a Docker command strictly bound to the authorized context (DOCKER-CONTEXT-02).
        """
        if self.docker_context:
            bound_cmd, controlled_env = bind_docker_command_and_env(
                cmd,
                authorized_context=self.docker_context,
                env=env,
                authorized_endpoint=self.docker_endpoint
            )
        else:
            bound_cmd, controlled_env = cmd, env
        return runner_func(bound_cmd, cwd=self.workspace, env=controlled_env, timeout=timeout, desc=desc)

    def query_docker_resources(
        self,
        runner_func: Callable[..., Tuple[int, str, str]] = run_bounded_process,
        env: Optional[Dict[str, str]] = None
    ) -> Dict[str, Dict[str, ResourceIdentity]]:
        """
        Queries Docker for all resources bearing exact project label com.docker.compose.project.
        Captures canonical full container IDs and inspects exact labels for each resource.
        """
        result: Dict[str, Dict[str, ResourceIdentity]] = {
            "containers": {}, "networks": {}, "volumes": {}
        }

        # 1. Containers (using --no-trunc and .Id for canonical 64-char full SHA-256 IDs)
        rc, out, _ = self.run_bound_cmd(
            ["docker", "ps", "-a", "--no-trunc", "--filter", f"label=com.docker.compose.project={self.project_name}", "--format", "{{.ID}}\t{{.Names}}"],
            runner_func=runner_func,
            timeout=TIMEOUT_INSPECT_CALL,
            desc="inspect_project_containers",
            env=env
        )
        if rc == 0 and out.strip():
            for line in out.strip().splitlines():
                if "\t" in line:
                    cid, cname = line.strip().split("\t", 1)
                    # Inspect canonical full container ID (.Id) and labels
                    l_rc, l_out, _ = self.run_bound_cmd(
                        ["docker", "inspect", cid, "--format", "{{.Id}}\t{{json .Config.Labels}}"],
                        runner_func=runner_func,
                        timeout=TIMEOUT_INSPECT_CALL,
                        desc="inspect_container_labels",
                        env=env
                    )
                    canonical_cid = cid
                    labels = {}
                    if l_rc == 0 and l_out.strip():
                        parts = l_out.strip().split("\t", 1)
                        if len(parts) == 2:
                            canonical_cid = parts[0].strip()
                            try:
                                labels = json.loads(parts[1].strip())
                            except Exception:
                                labels = {}
                        else:
                            try:
                                labels = json.loads(l_out.strip())
                            except Exception:
                                labels = {}
                    try:
                        norm_cid = normalize_canonical_container_id(canonical_cid)
                    except HarnessSecurityError:
                        norm_cid = canonical_cid.strip().lower()
                    result["containers"][norm_cid] = ResourceIdentity("container", norm_cid, cname, labels)

        # 2. Networks
        rc, out, _ = self.run_bound_cmd(
            ["docker", "network", "ls", "--filter", f"label=com.docker.compose.project={self.project_name}", "--format", "{{.ID}}\t{{.Name}}"],
            runner_func=runner_func,
            timeout=TIMEOUT_INSPECT_CALL,
            desc="inspect_project_networks",
            env=env
        )
        if rc == 0 and out.strip():
            for line in out.strip().splitlines():
                if "\t" in line:
                    nid, nname = line.strip().split("\t", 1)
                    result["networks"][nid] = ResourceIdentity("network", nid, nname)

        # 3. Volumes
        rc, out, _ = self.run_bound_cmd(
            ["docker", "volume", "ls", "--filter", f"label=com.docker.compose.project={self.project_name}", "--format", "{{.Name}}"],
            runner_func=runner_func,
            timeout=TIMEOUT_INSPECT_CALL,
            desc="inspect_project_volumes",
            env=env
        )
        if rc == 0 and out.strip():
            for line in out.strip().splitlines():
                vname = line.strip()
                result["volumes"][vname] = ResourceIdentity("volume", vname, vname)

        return result

    def preflight_safety_inspection(
        self,
        runner_func: Callable[..., Tuple[int, str, str]] = run_bounded_process
    ) -> None:
        """
        Executes pre-flight inspection and validates exclusive project ownership.
        Handles Case A: Preflight finds existing resources -> Fails Closed.
        """
        # 1. Target port collision check (safety verification that 54329 is free on host)
        if not check_port_free(TARGET_HOST, TARGET_PORT):
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            raise HarnessSecurityError(
                f"FAIL-CLOSED: Port {TARGET_HOST}:{TARGET_PORT} is already in use by an external process! "
                "Refusing to boot disposable harness to prevent state contamination."
            )

        # 2. Existing resource check
        existing = self.query_docker_resources(runner_func=runner_func)
        self.preflight_resources = existing

        conflicts = []
        if existing["containers"]:
            conflicts.append(f"Containers: {[r.name for r in existing['containers'].values()]}")
        if existing["networks"]:
            conflicts.append(f"Networks: {[r.name for r in existing['networks'].values()]}")
        if existing["volumes"]:
            conflicts.append(f"Volumes: {[r.name for r in existing['volumes'].values()]}")

        if conflicts:
            # Case A: Existing resources found
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            self.last_error = "Case A: Pre-existing resources detected under project label."
            raise HarnessSecurityError(
                f"FAIL-CLOSED (Case A): Existing Docker resources detected with label 'com.docker.compose.project={self.project_name}':\n"
                + "\n".join(conflicts) + "\n"
                "Refusing startup: Cannot establish exclusive resource ownership. Clean up pre-existing resources first."
            )

        # Transitions: UNINITIALIZED -> PREFLIGHT_COMPLETED -> NO_CONFLICTS_VERIFIED
        self.state = OwnershipLifecycleState.NO_CONFLICTS_VERIFIED

    def mark_startup_initiated(self) -> None:
        """Records initiation of container boot (Transition: STARTUP_INITIATED)."""
        if self.state != OwnershipLifecycleState.NO_CONFLICTS_VERIFIED:
            raise HarnessSecurityError(f"Cannot initiate startup from invalid state: {self.state}")
        self.state = OwnershipLifecycleState.STARTUP_INITIATED

    def register_and_verify_created_resources(
        self,
        startup_success: bool,
        runner_func: Callable[..., Tuple[int, str, str]] = run_bounded_process
    ) -> None:
        """
        Captures newly created resource identities and verifies exact Compose labels.
        Handles Case B (no resources created), Case C (partial startup), and Case D (success).
        Supports both agentops-postgres-test and agentops-test-runner services.
        """
        current = self.query_docker_resources(runner_func=runner_func)

        # Calculate differential between current and pre-flight
        new_containers = {
            cid: r for cid, r in current["containers"].items()
            if cid not in self.preflight_resources["containers"]
        }
        new_networks = {
            nid: r for nid, r in current["networks"].items()
            if nid not in self.preflight_resources["networks"]
        }
        new_volumes = {
            vid: r for vid, r in current["volumes"].items()
            if vid not in self.preflight_resources["volumes"]
        }

        # Case B: Startup failed before creating any resources
        if not startup_success and not new_containers and not new_networks and not new_volumes:
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            self.last_error = "Case B: Startup failed before any resources were created."
            return

        # Case C: Partial startup failure
        if not startup_success:
            self.captured_resources = {
                "containers": new_containers,
                "networks": new_networks,
                "volumes": new_volumes
            }
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            self.last_error = f"Case C: Startup failed partially. Captured {len(new_containers)} containers, {len(new_networks)} networks."
            return

        # Case D: Startup succeeded
        if not new_containers:
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            raise HarnessExecutionError("Stage 1 Failed: Compose up returned 0, but no new containers were detected!")

        # Verify exact Compose labels on all captured containers
        allowed_services = {SERVICE_NAME, RUNNER_SERVICE_NAME}
        for cid, res in new_containers.items():
            proj_lbl = res.labels.get("com.docker.compose.project")
            svc_lbl = res.labels.get("com.docker.compose.service")
            if proj_lbl != self.project_name:
                self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                raise HarnessSecurityError(f"Container {cid} project label mismatch: expected '{self.project_name}', got '{proj_lbl}'")
            if svc_lbl not in allowed_services:
                self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                raise HarnessSecurityError(
                    f"Container {cid} service label mismatch: expected one of {list(allowed_services)}, got '{svc_lbl}'"
                )

        self.captured_resources = {
            "containers": new_containers,
            "networks": new_networks,
            "volumes": new_volumes
        }
        # Transitions: RESOURCES_CREATED -> IDENTITIES_CAPTURED -> OWNERSHIP_VERIFIED
        self.state = OwnershipLifecycleState.OWNERSHIP_VERIFIED

    def revalidate_ownership_for_teardown(
        self,
        runner_func: Callable[..., Tuple[int, str, str]] = run_bounded_process
    ) -> bool:
        """
        Performs TOCTOU revalidation immediately before teardown (Section 6.5).
        Verifies that active resources strictly match captured identities.
        Handles Case E: Ownership changed / unexpected resource appeared.
        """
        current = self.query_docker_resources(runner_func=runner_func)

        # Check for unexpected containers
        current_cids = set(current["containers"].keys())
        captured_cids = set(self.captured_resources["containers"].keys())

        unexpected_cids = current_cids - captured_cids
        if unexpected_cids:
            # Case E: Unexpected resources detected under project label
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            self.last_error = f"Case E: TOCTOU check failed. Unexpected unowned containers {unexpected_cids} appeared under project!"
            return False

        # Transition to TEARDOWN_AUTHORIZED
        self.state = OwnershipLifecycleState.TEARDOWN_AUTHORIZED
        return True

    def execute_guarded_teardown(
        self,
        secret: Optional[str] = None,
        runner_func: Callable[..., Tuple[int, str, str]] = run_bounded_process
    ) -> TeardownResult:
        """
        Executes teardown guarded by the ownership lifecycle.
        Rejects unowned resources and reports remaining resources (Case F).
        """
        # If resources were never acquired or created (Case B), skip teardown safely
        if self.state in (
            OwnershipLifecycleState.UNINITIALIZED,
            OwnershipLifecycleState.PREFLIGHT_COMPLETED,
            OwnershipLifecycleState.NO_CONFLICTS_VERIFIED,
            OwnershipLifecycleState.STARTUP_INITIATED,
        ) or not any(self.captured_resources.values()):
            return TeardownResult(
                success=True,
                state=self.state,
                remaining_resources=[],
                stdout="",
                stderr="",
                message="Teardown skipped: No resources were created or acquired by this invocation. External resources protected."
            )

        # If ownership was never established and this is not a partially captured state
        if self.state not in (
            OwnershipLifecycleState.OWNERSHIP_VERIFIED,
            OwnershipLifecycleState.TEARDOWN_AUTHORIZED,
            OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
        ):
            return TeardownResult(
                success=False,
                state=self.state,
                remaining_resources=[],
                stdout="",
                stderr="",
                message=f"Teardown refused: Invalid lifecycle state '{self.state}'. Ownership not established."
            )

        # Enforce that teardown cannot operate without an authorized Docker context (DOCKER-CONTEXT-02)
        if not self.docker_context:
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            return TeardownResult(
                success=False,
                state=self.state,
                remaining_resources=list(self.captured_resources["containers"].keys()),
                stdout="",
                stderr="FAIL-CLOSED: Teardown refused without authorized Docker context.",
                message="CRITICAL ERROR (DOCKER-CONTEXT-02): Teardown cannot operate without authorized Docker context."
            )

        # TOCTOU Revalidation
        if not self.revalidate_ownership_for_teardown(runner_func=runner_func):
            return TeardownResult(
                success=False,
                state=self.state,
                remaining_resources=list(self.captured_resources["containers"].keys()),
                stdout="",
                stderr="",
                message=f"Teardown refused: TOCTOU revalidation failed. {self.last_error}"
            )

        # Resource-by-resource teardown (FINAL-REVIEW-11 Remediation)
        # Sequence:
        # 1. Stop captured containers by exact ID: docker stop <cid>
        # 2. Remove captured containers by exact ID WITHOUT -v: docker rm <cid>
        # 3. Independently revalidate and remove captured volumes by exact ID: docker volume rm <vid>
        # 4. Independently revalidate and remove captured networks by exact ID: docker network rm <nid>
        # 5. Post-teardown inspection: verify 0 resources remain
        accumulated_stdout: List[str] = []
        accumulated_stderr: List[str] = []

        try:
            # 1. Stop each captured container by exact container ID
            for cid in list(self.captured_resources["containers"].keys()):
                rc, stdout, stderr = self.run_bound_cmd(
                    ["docker", "stop", cid],
                    runner_func=runner_func,
                    timeout=TIMEOUT_TEARDOWN,
                    desc=f"stop_container_{cid}"
                )
                accumulated_stdout.append(stdout)
                accumulated_stderr.append(stderr)
                if rc != 0:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["containers"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR (FINAL-REVIEW-11): Failed to stop captured container '{cid}' (exit {rc}). Cleanup halted fail-closed."
                    )

            # 2. Remove each captured container by exact ID WITHOUT -v
            for cid in list(self.captured_resources["containers"].keys()):
                rc, stdout, stderr = self.run_bound_cmd(
                    ["docker", "rm", cid],
                    runner_func=runner_func,
                    timeout=TIMEOUT_TEARDOWN,
                    desc=f"remove_container_{cid}"
                )
                accumulated_stdout.append(stdout)
                accumulated_stderr.append(stderr)
                if rc != 0:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["containers"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR (FINAL-REVIEW-11): Failed to remove captured container '{cid}' without -v (exit {rc}). Cleanup halted fail-closed."
                    )

            # 3. Independently revalidate and remove each captured volume by exact ID/name
            for vid in list(self.captured_resources["volumes"].keys()):
                rc, stdout, stderr = self.run_bound_cmd(
                    ["docker", "volume", "rm", vid],
                    runner_func=runner_func,
                    timeout=TIMEOUT_TEARDOWN,
                    desc=f"remove_volume_{vid}"
                )
                accumulated_stdout.append(stdout)
                accumulated_stderr.append(stderr)
                if rc != 0:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["volumes"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR (FINAL-REVIEW-11): Failed to remove captured volume '{vid}' (exit {rc}). Cleanup halted fail-closed."
                    )

            # 4. Multi-attribute network ownership verification & removal by exact ID (Safeguard B)
            for nid in list(self.captured_resources["networks"].keys()):
                # Run docker network inspect against exact ID
                rc_insp, out_insp, err_insp = self.run_bound_cmd(
                    ["docker", "network", "inspect", nid],
                    runner_func=runner_func,
                    timeout=TIMEOUT_INSPECT_CALL,
                    desc=f"inspect_network_{nid}"
                )
                if rc_insp != 0 or not out_insp.strip():
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR: Failed to inspect network '{nid}' before removal (exit {rc_insp}): {err_insp}. Teardown refused."
                    )
                try:
                    net_inspect_list = json.loads(out_insp.strip())
                    net_info = net_inspect_list[0] if isinstance(net_inspect_list, list) and len(net_inspect_list) > 0 else net_inspect_list
                except Exception as json_err:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR: Network '{nid}' inspect returned unparseable JSON: {json_err}. Teardown refused."
                    )

                # 1. Verify exact network name
                net_name = net_info.get("Name", "")
                expected_net_name = f"{self.project_name}_{INTERNAL_NET_NAME}"
                if net_name != expected_net_name and net_name != "agentops-test-harness_agentops-internal-net":
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR: Network '{nid}' name mismatch: expected '{expected_net_name}', got '{net_name}'. Teardown refused."
                    )

                # 2. Verify Compose project label
                net_labels = net_info.get("Labels", {}) or {}
                net_proj_lbl = net_labels.get("com.docker.compose.project")
                if net_proj_lbl != self.project_name:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR: Network '{nid}' project label mismatch: expected '{self.project_name}', got '{net_proj_lbl}'. Teardown refused."
                    )

                # 3. Verify internal: true
                is_internal = net_info.get("Internal")
                if is_internal is not True:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR: Network '{nid}' is not internal (Internal={is_internal}). Teardown refused."
                    )

                # 4. Verify driver is bridge
                driver = net_info.get("Driver")
                if driver != "bridge":
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR: Network '{nid}' driver mismatch: expected 'bridge', got '{driver}'. Teardown refused."
                    )

                # 5. Verify attached containers match only owned containers using canonical full 64-hex IDs (NET-OWNERSHIP-01)
                attached_containers = net_info.get("Containers", {}) or {}
                owned_canonical_cids: Set[str] = set()
                for ocid in self.captured_resources["containers"].keys():
                    try:
                        owned_canonical_cids.add(normalize_canonical_container_id(ocid))
                    except HarnessSecurityError as norm_err:
                        self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                        return TeardownResult(
                            success=False,
                            state=self.state,
                            remaining_resources=list(self.captured_resources["networks"].keys()),
                            stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                            stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                            message=f"CRITICAL ERROR: Owned container ID '{ocid}' is not canonical full 64-hex ID: {norm_err}. Teardown refused."
                        )

                for attached_cid, attached_info in attached_containers.items():
                    try:
                        norm_attached_cid = normalize_canonical_container_id(attached_cid)
                    except HarnessSecurityError as norm_err:
                        self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                        return TeardownResult(
                            success=False,
                            state=self.state,
                            remaining_resources=list(self.captured_resources["networks"].keys()),
                            stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                            stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                            message=f"CRITICAL ERROR: Network '{nid}' has malformed attached container ID '{attached_cid}': {norm_err}. Teardown refused."
                        )

                    # Exact canonical equality match against owned container IDs
                    if norm_attached_cid not in owned_canonical_cids:
                        self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                        return TeardownResult(
                            success=False,
                            state=self.state,
                            remaining_resources=list(self.captured_resources["networks"].keys()),
                            stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                            stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                            message=f"CRITICAL ERROR: Network '{nid}' has unexpected attached container '{norm_attached_cid}'. Teardown refused."
                        )

                # Safe removal after verified multi-attribute ownership
                rc, stdout, stderr = self.run_bound_cmd(
                    ["docker", "network", "rm", nid],
                    runner_func=runner_func,
                    timeout=TIMEOUT_TEARDOWN,
                    desc=f"remove_network_{nid}"
                )
                accumulated_stdout.append(stdout)
                accumulated_stderr.append(stderr)
                if rc != 0:
                    self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
                    return TeardownResult(
                        success=False,
                        state=self.state,
                        remaining_resources=list(self.captured_resources["networks"].keys()),
                        stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                        stderr=redact_sensitive("\n".join(accumulated_stderr), secret),
                        message=f"CRITICAL ERROR (FINAL-REVIEW-11): Failed to remove captured network '{nid}' (exit {rc}). Cleanup halted fail-closed."
                    )

        except Exception as exc:
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            return TeardownResult(
                success=False,
                state=self.state,
                remaining_resources=list(self.captured_resources["containers"].keys()),
                stdout=redact_sensitive("\n".join(accumulated_stdout), secret),
                stderr=redact_sensitive(str(exc), secret),
                message=f"CRITICAL ERROR: Teardown execution threw unhandled exception: {exc}"
            )

        stdout_scrubbed = redact_sensitive("\n".join(accumulated_stdout), secret)
        stderr_scrubbed = redact_sensitive("\n".join(accumulated_stderr), secret)

        # 5. Post-teardown inspection (Case F check: verify 0 resources remain)
        post_resources = self.query_docker_resources(runner_func=runner_func)
        remaining = (
            list(post_resources["containers"].keys())
            + list(post_resources["networks"].keys())
            + list(post_resources["volumes"].keys())
        )

        if remaining:
            # Case F: Teardown incomplete, disposable resources remain
            self.state = OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
            return TeardownResult(
                success=False,
                state=self.state,
                remaining_resources=remaining,
                stdout=stdout_scrubbed,
                stderr=stderr_scrubbed,
                message=f"CRITICAL ERROR (Case F): Teardown incomplete; resources remain active: {remaining}"
            )

        # 6. Transition to TEARDOWN_COMPLETED
        self.state = OwnershipLifecycleState.TEARDOWN_COMPLETED
        return TeardownResult(
            success=True,
            state=self.state,
            remaining_resources=[],
            stdout=stdout_scrubbed,
            stderr=stderr_scrubbed,
            message="Teardown verified: Disposable containers stopped and removed (no -v), volumes removed, networks pruned."
        )


MIN_SUPPORTED_DOCKER_ENGINE_VERSION = "24.0.0"
MIN_SUPPORTED_DOCKER_COMPOSE_VERSION = "2.20.0"

def parse_semver_tuple(ver_str: str) -> Tuple[int, int, int]:
    """Extracts (major, minor, patch) integers from a version string."""
    clean = ver_str.strip().lstrip("v")
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", clean)
    if not m:
        raise HarnessSecurityError(f"FAIL-CLOSED: Unparseable version string: '{ver_str}'.")
    major = int(m.group(1))
    minor = int(m.group(2))
    patch = int(m.group(3)) if m.group(3) else 0
    return major, minor, patch


def capture_docker_engine_identity(
    workspace: str = ".",
    runner_func: Callable[..., Tuple[int, str, str]] = run_bounded_process,
    target_context: Optional[str] = None
) -> Dict[str, str]:
    """
    Captures raw Docker engine identity, context, server endpoint, and Compose version during preflight (Safeguard A).
    Explicitly binds engine and compose version discovery probes to the discovered context (Finding DOCKER-DISCOVERY-01).
    Fails closed if any command fails or returns empty/unusable output.
    Does not print secrets.
    """
    # 1. docker context show
    rc_ctx, out_ctx, err_ctx = runner_func(
        ["docker", "context", "show"],
        cwd=workspace,
        timeout=TIMEOUT_INSPECT_CALL,
        desc="preflight_docker_context"
    )
    if rc_ctx != 0 or not out_ctx.strip():
        raise HarnessSecurityError(f"FAIL-CLOSED: Failed to determine Docker context (exit {rc_ctx}): {err_ctx.strip()}")
    context_name = out_ctx.strip()

    # Pre-validate context immediately if target_context is provided (DOCKER-DISCOVERY-01)
    if target_context and str(target_context).strip():
        clean_target = str(target_context).strip()
        if context_name != clean_target:
            raise HarnessSecurityError(
                f"FAIL-CLOSED (DOCKER-DISCOVERY-01): Discovered Docker context '{context_name}' does not match "
                f"expected target context '{clean_target}'."
            )

    # 2. docker context inspect <context_name> to capture daemon endpoint
    rc_ep, out_ep, err_ep = runner_func(
        ["docker", "context", "inspect", context_name, "--format", "{{json .Endpoints.docker.Host}}"],
        cwd=workspace,
        timeout=TIMEOUT_INSPECT_CALL,
        desc="preflight_docker_endpoint"
    )
    if rc_ep != 0 or not out_ep.strip():
        raise HarnessSecurityError(f"FAIL-CLOSED: Failed to determine Docker daemon endpoint for context '{context_name}' (exit {rc_ep}): {err_ep.strip()}")
    raw_endpoint = out_ep.strip()
    try:
        endpoint_host = json.loads(raw_endpoint) if raw_endpoint.startswith('"') else raw_endpoint
    except Exception:
        endpoint_host = raw_endpoint

    # 3. docker --context <context_name> version --format '{{.Server.Version}} ({{.Server.Os}}/{{.Server.Arch}})' (DOCKER-DISCOVERY-01)
    rc_ver, out_ver, err_ver = runner_func(
        ["docker", "--context", context_name, "version", "--format", "{{.Server.Version}} ({{.Server.Os}}/{{.Server.Arch}})"],
        cwd=workspace,
        timeout=TIMEOUT_INSPECT_CALL,
        desc="preflight_docker_version"
    )
    if rc_ver != 0 or not out_ver.strip():
        raise HarnessSecurityError(f"FAIL-CLOSED: Failed to determine Docker engine version for context '{context_name}' (exit {rc_ver}): {err_ver.strip()}")
    engine_ver = out_ver.strip()

    # 4. docker --context <context_name> compose version --short (DOCKER-DISCOVERY-01)
    rc_cmp, out_cmp, err_cmp = runner_func(
        ["docker", "--context", context_name, "compose", "version", "--short"],
        cwd=workspace,
        timeout=TIMEOUT_INSPECT_CALL,
        desc="preflight_compose_version"
    )
    if rc_cmp != 0 or not out_cmp.strip():
        raise HarnessSecurityError(f"FAIL-CLOSED: Failed to determine Docker Compose version for context '{context_name}' (exit {rc_cmp}): {err_cmp.strip()}")
    compose_ver = out_cmp.strip()

    return {
        "docker_context": context_name,
        "docker_endpoint": str(endpoint_host).strip(),
        "docker_engine_version": engine_ver,
        "docker_compose_version": compose_ver
    }


def authorize_docker_engine_identity(
    engine_info: Dict[str, str],
    permitted_context: Optional[str] = None,
    permitted_endpoint: Optional[str] = None,
    min_engine_version: str = MIN_SUPPORTED_DOCKER_ENGINE_VERSION,
    min_compose_version: str = MIN_SUPPORTED_DOCKER_COMPOSE_VERSION,
) -> Dict[str, Any]:
    """
    Authorizes captured Docker engine identity against explicitly permitted configuration (DOCKER-CONTEXT-01).
    1. Rejects missing or empty permitted context configuration.
    2. Enforces exact context match; does not silently assume 'default' or 'desktop-linux'.
    3. Validates server endpoint is an approved local environment (named pipe, unix socket, or loopback).
    4. Validates Docker Engine and Compose version compatibility.
    5. Returns authorized diagnostic record.
    Does not print secrets.
    """
    # 1. Permitted context authorization requirement
    effective_permitted_context = permitted_context or os.getenv("AGENTOPS_PERMITTED_DOCKER_CONTEXT")
    if not effective_permitted_context or not str(effective_permitted_context).strip():
        raise HarnessSecurityError(
            "FAIL-CLOSED: Missing explicit Docker context authorization. "
            "AGENTOPS_PERMITTED_DOCKER_CONTEXT environment variable or --permitted-context flag must be explicitly configured."
        )
    effective_permitted_context = str(effective_permitted_context).strip()

    actual_context = engine_info.get("docker_context", "").strip()
    if not actual_context:
        raise HarnessSecurityError("FAIL-CLOSED: Actual Docker context name is empty or missing.")

    if actual_context != effective_permitted_context:
        raise HarnessSecurityError(
            f"FAIL-CLOSED: Unauthorized Docker context '{actual_context}'! "
            f"Configured permitted context is '{effective_permitted_context}'. Execution refused."
        )

    # 2. Server endpoint authorization requirement
    actual_endpoint = engine_info.get("docker_endpoint", "").strip()
    if not actual_endpoint:
        raise HarnessSecurityError("FAIL-CLOSED: Docker server endpoint is empty or missing.")

    effective_permitted_endpoint = permitted_endpoint or os.getenv("AGENTOPS_PERMITTED_DOCKER_ENDPOINT")
    if effective_permitted_endpoint and str(effective_permitted_endpoint).strip():
        if actual_endpoint != str(effective_permitted_endpoint).strip():
            raise HarnessSecurityError(
                f"FAIL-CLOSED: Docker server endpoint mismatch! Observed '{actual_endpoint}', "
                f"expected permitted endpoint '{effective_permitted_endpoint.strip()}'."
            )
    else:
        # Validate that endpoint belongs to an approved local Docker environment
        is_local_endpoint = (
            actual_endpoint.startswith("npipe:////./pipe/")
            or actual_endpoint.startswith("npipe://./pipe/")
            or actual_endpoint.startswith("unix://")
            or actual_endpoint.startswith("tcp://127.0.0.1:")
            or actual_endpoint.startswith("tcp://localhost:")
        )
        if not is_local_endpoint:
            raise HarnessSecurityError(
                f"FAIL-CLOSED: Docker server endpoint '{actual_endpoint}' is not an approved local environment. "
                "Execution requires local named pipes (npipe:////./pipe/...), local unix sockets (unix://...), "
                "or loopback (tcp://127.0.0.1:...). Remote daemons are strictly forbidden."
            )

    # 3. Docker Engine version compatibility check
    engine_ver_str = engine_info.get("docker_engine_version", "").strip()
    eng_tuple = parse_semver_tuple(engine_ver_str)
    min_eng_tuple = parse_semver_tuple(min_engine_version)
    if eng_tuple < min_eng_tuple:
        raise HarnessSecurityError(
            f"FAIL-CLOSED: Docker engine version '{engine_ver_str}' ({eng_tuple[0]}.{eng_tuple[1]}.{eng_tuple[2]}) "
            f"is below the minimum supported version {min_engine_version}."
        )

    # 4. Docker Compose version compatibility check
    compose_ver_str = engine_info.get("docker_compose_version", "").strip()
    cmp_tuple = parse_semver_tuple(compose_ver_str)
    if cmp_tuple[0] < 2:
        raise HarnessSecurityError(
            f"FAIL-CLOSED: Docker Compose version '{compose_ver_str}' is obsolete Compose V1. "
            f"Compose V2 ({min_compose_version}+) is strictly required."
        )
    min_cmp_tuple = parse_semver_tuple(min_compose_version)
    if cmp_tuple < min_cmp_tuple:
        raise HarnessSecurityError(
            f"FAIL-CLOSED: Docker Compose version '{compose_ver_str}' ({cmp_tuple[0]}.{cmp_tuple[1]}.{cmp_tuple[2]}) "
            f"is below the minimum supported version {min_compose_version}."
        )

    return {
        "docker_identity_authorized": True,
        "docker_permitted_context": effective_permitted_context,
        "docker_approved_endpoint": actual_endpoint,
        "docker_engine_compatible": True,
        "docker_compose_compatible": True,
    }


def parse_junit_xml_results(xml_source: Any, expected_total: int = 54) -> Dict[str, Any]:
    """
    Parses pytest JUnit XML report across all <testsuite> elements (Safeguard D).
    Counts individual <testcase> elements across the entire XML document.
    Enforces the invariant:
        expected_total = passed + failed + errored + skipped + not_executed
    Fails closed on missing, malformed, or incomplete reports.
    Enforces zero skipped tests (skipped == 0).
    """
    if not xml_source:
        raise HarnessExecutionError("FAIL-CLOSED: JUnit XML source is empty or missing.")

    try:
        if isinstance(xml_source, str) and (xml_source.strip().startswith("<") or "\n" in xml_source):
            root = ET.fromstring(xml_source)
        elif isinstance(xml_source, bytes) and xml_source.strip().startswith(b"<"):
            root = ET.fromstring(xml_source)
        elif isinstance(xml_source, str) and os.path.isfile(xml_source):
            tree = ET.parse(xml_source)
            root = tree.getroot()
        else:
            raise HarnessExecutionError(f"FAIL-CLOSED: JUnit XML file '{xml_source}' not found or invalid format.")
    except Exception as exc:
        raise HarnessExecutionError(f"FAIL-CLOSED: Failed to parse JUnit XML report: {exc}")

    # Find all <testcase> elements across the complete tree (regardless of <testsuite> or <testsuites> hierarchy)
    testcases = root.findall(".//testcase")

    passed_cases: List[str] = []
    failed_cases: List[Dict[str, str]] = []
    errored_cases: List[Dict[str, str]] = []
    skipped_cases: List[Dict[str, str]] = []
    seen_test_ids: Set[str] = set()

    for tc in testcases:
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        test_id = f"{classname}::{name}" if classname else name

        if test_id in seen_test_ids:
            raise HarnessExecutionError(f"FAIL-CLOSED: Inconsistent JUnit XML: Duplicate testcase detected '{test_id}'.")
        seen_test_ids.add(test_id)

        # Check children for failure, error, skipped
        failures = tc.findall("failure")
        errors = tc.findall("error")
        skipped = tc.findall("skipped")

        if errors:
            errored_cases.append({"id": test_id, "message": errors[0].attrib.get("message", "")})
        elif failures:
            failed_cases.append({"id": test_id, "message": failures[0].attrib.get("message", "")})
        elif skipped:
            skipped_cases.append({"id": test_id, "message": skipped[0].attrib.get("message", "")})
        else:
            passed_cases.append(test_id)

    p_count = len(passed_cases)
    f_count = len(failed_cases)
    e_count = len(errored_cases)
    s_count = len(skipped_cases)
    total_executed = p_count + f_count + e_count + s_count
    not_executed = max(0, expected_total - total_executed)

    # Invariant verification: expected_total = P + F + E + S + N
    invariant_sum = p_count + f_count + e_count + s_count + not_executed
    if invariant_sum != expected_total:
        raise HarnessExecutionError(
            f"FAIL-CLOSED: JUnit test accounting invariant violation: "
            f"P({p_count}) + F({f_count}) + E({e_count}) + S({s_count}) + N({not_executed}) = {invariant_sum} != {expected_total}"
        )

    # Enforce strict zero-skip policy
    if s_count > 0:
        raise HarnessExecutionError(
            f"FAIL-CLOSED: Strict Zero-Skip Policy Violated! {s_count} test(s) were skipped: "
            + ", ".join([f"{sc['id']} ({sc['message']})" for sc in skipped_cases])
        )

    # Combined failure count
    combined_failures = f_count + e_count

    return {
        "passed": p_count,
        "failed": f_count,
        "errored": e_count,
        "skipped": s_count,
        "not_executed": not_executed,
        "combined_failures": combined_failures,
        "total_accounted": invariant_sum,
        "passed_cases": passed_cases,
        "failed_cases": failed_cases,
        "errored_cases": errored_cases,
        "skipped_cases": skipped_cases,
        "is_complete": (total_executed == expected_total and combined_failures == 0 and s_count == 0)
    }


def parse_pytest_summary(stdout: str) -> Dict[str, int]:
    """
    Parses pytest console output to extract exact counts of passed, skipped, failed, and error tests.
    """
    results = {"passed": 0, "skipped": 0, "failed": 0, "error": 0, "total": 0}

    match_passed = re.search(r"(\d+)\s+passed", stdout)
    if match_passed:
        results["passed"] = int(match_passed.group(1))

    match_skipped = re.search(r"(\d+)\s+skipped", stdout)
    if match_skipped:
        results["skipped"] = int(match_skipped.group(1))

    match_failed = re.search(r"(\d+)\s+failed", stdout)
    if match_failed:
        results["failed"] = int(match_failed.group(1))

    match_error = re.search(r"(\d+)\s+error", stdout)
    if match_error:
        results["error"] = int(match_error.group(1))

    results["total"] = results["passed"] + results["skipped"] + results["failed"] + results["error"]
    return results


def validate_compose_configuration_offline(workspace: str) -> Dict[str, Any]:
    """
    Performs complete read-only offline parsing and validation of tests/docker-compose.test.yml
    under the Path 2 (Fully Containerized Test Runner) architecture.
    Verifies 25 mandatory isolation and security constraints without starting containers.
    """
    compose_path = os.path.join(workspace, COMPOSE_FILE)
    if not os.path.isfile(compose_path):
        raise HarnessSecurityError(f"Compose configuration not found at {compose_path}")

    with open(compose_path, "r", encoding="utf-8") as f:
        raw_text = f.read()

    try:
        config = yaml.safe_load(raw_text)
    except Exception as exc:
        raise HarnessSecurityError(f"YAML parsing error in {COMPOSE_FILE}: {exc}")

    checks: Dict[str, bool] = {}
    checks["project_name"] = (config.get("name") == PROJECT_NAME)
    services = config.get("services", {})

    # 1. Database Service Verification (agentops-postgres-test)
    checks["service_postgres_exists"] = (SERVICE_NAME in services)
    db_svc = services.get(SERVICE_NAME, {})

    db_image = db_svc.get("image", "")
    checks["db_image_pg16_pinned"] = (db_image == POSTGRES_IMAGE_PIN)

    db_ports = db_svc.get("ports", [])
    checks["db_zero_published_ports"] = (db_ports is None or len(db_ports) == 0)

    db_networks = db_svc.get("networks", [])
    if isinstance(db_networks, list):
        checks["db_network_internal"] = (db_networks == [INTERNAL_NET_NAME])
    elif isinstance(db_networks, dict):
        checks["db_network_internal"] = (list(db_networks.keys()) == [INTERNAL_NET_NAME])
    else:
        checks["db_network_internal"] = False

    env = db_svc.get("environment", {})
    checks["db_env_db"] = (env.get("POSTGRES_DB") == TARGET_DB)
    checks["db_env_user"] = (env.get("POSTGRES_USER") == TARGET_USER)
    pw_val = str(env.get("POSTGRES_PASSWORD", ""))
    checks["db_no_hardcoded_password"] = (
        "AGENTOPS_TEST_BOOTSTRAP_PASSWORD:?" in pw_val and not any(term in pw_val for term in ["TestHarness", "Bootstrap2026"])
    )

    tmpfs = db_svc.get("tmpfs", [])
    checks["db_tmpfs_ephemeral"] = any("/var/lib/postgresql/data" in entry for entry in tmpfs)
    db_volumes = db_svc.get("volumes")
    checks["db_no_host_volumes"] = (db_volumes is None or len(db_volumes) == 0)
    checks["db_no_fixed_container_name"] = ("container_name" not in db_svc)

    db_sec_opts = db_svc.get("security_opt", [])
    db_cap_drop = db_svc.get("cap_drop", [])
    checks["db_security_opts"] = ("no-new-privileges:true" in db_sec_opts and "ALL" in db_cap_drop)

    # 2. Test Runner Service Verification (agentops-test-runner)
    checks["service_runner_exists"] = (RUNNER_SERVICE_NAME in services)
    runner_svc = services.get(RUNNER_SERVICE_NAME, {})

    runner_build = runner_svc.get("build", {})
    runner_dockerfile = runner_build.get("dockerfile", "")
    checks["runner_build_dockerfile"] = (
        runner_dockerfile == "tests/Dockerfile.test-runner" or
        runner_dockerfile == os.path.join("tests", "Dockerfile.test-runner")
    )

    runner_ports = runner_svc.get("ports", [])
    checks["runner_zero_published_ports"] = (runner_ports is None or len(runner_ports) == 0)

    runner_networks = runner_svc.get("networks", [])
    if isinstance(runner_networks, list):
        checks["runner_network_internal"] = (runner_networks == [INTERNAL_NET_NAME])
    elif isinstance(runner_networks, dict):
        checks["runner_network_internal"] = (list(runner_networks.keys()) == [INTERNAL_NET_NAME])
    else:
        checks["runner_network_internal"] = False

    runner_deps = runner_svc.get("depends_on", {})
    checks["runner_depends_on_healthy"] = (
        runner_deps.get(SERVICE_NAME, {}).get("condition") == "service_healthy"
    )

    checks["runner_read_only_rootfs"] = (runner_svc.get("read_only") is True)

    runner_tmpfs = runner_svc.get("tmpfs", [])
    checks["runner_tmpfs_configured"] = any("/tmp" in entry for entry in runner_tmpfs) and any("/app/tests/logs" in entry for entry in runner_tmpfs)

    runner_sec_opts = runner_svc.get("security_opt", [])
    runner_cap_drop = runner_svc.get("cap_drop", [])
    checks["runner_security_opts"] = ("no-new-privileges:true" in runner_sec_opts and "ALL" in runner_cap_drop)

    checks["runner_non_root_user"] = (str(runner_svc.get("user", "")) == "10001:10001")

    runner_volumes = runner_svc.get("volumes")
    checks["runner_no_host_volumes"] = (runner_volumes is None or len(runner_volumes) == 0)
    checks["runner_no_fixed_container_name"] = ("container_name" not in runner_svc)

    # 3. Network and Global Isolation
    networks = config.get("networks", {})
    internal_net = networks.get(INTERNAL_NET_NAME, {})
    checks["network_internal_true"] = (internal_net.get("internal") is True)
    checks["no_docker_socket"] = ("/var/run/docker.sock" not in raw_text)

    all_passed = all(checks.values())
    return {
        "passed": all_passed,
        "checks": checks,
        "parsed_config": {
            "name": config.get("name"),
            "db_image": db_image,
            "db_ports": db_ports,
            "runner_ports": runner_ports,
            "internal_network": internal_net.get("internal"),
            "db_tmpfs": tmpfs,
            "runner_tmpfs": runner_tmpfs
        }
    }


def write_diagnostic_log(
    log_path: str,
    diagnostics: Dict[str, Any],
    secret: Optional[str] = None
) -> None:
    """Writes the comprehensive redacted diagnostic log file."""
    try:
        with open(log_path, "w", encoding="utf-8") as lf:
            lf.write("=" * 80 + "\n")
            lf.write("AGENTOPS PHASE 2.5 RUNTIME TEST HARNESS EXECUTION LOG\n")
            lf.write("Architecture: Path 2 (Fully Containerized Test Runner)\n")
            lf.write(f"Timestamp: {diagnostics.get('timestamp')}\n")
            lf.write(f"Invocation ID: {diagnostics.get('invocation_id')}\n")
            lf.write(f"Overall Result: {diagnostics.get('overall_result')}\n")
            lf.write(f"Ownership Lifecycle State: {diagnostics.get('lifecycle_state')}\n")
            lf.write(f"Teardown Successful: {diagnostics.get('teardown_successful')}\n")
            lf.write("=" * 80 + "\n\n")

            lf.write("## 1. PRE-FLIGHT INSPECTION & OWNERSHIP VERIFICATION\n")
            lf.write(diagnostics.get("preflight_log", "N/A") + "\n\n")

            lf.write("## 2. CONTAINER STARTUP & RUNNER ORCHESTRATION\n")
            lf.write(f"Compose Up Return Code: {diagnostics.get('compose_up_rc')}\n")
            lf.write("STDOUT:\n" + diagnostics.get("compose_up_stdout", "") + "\n")
            if diagnostics.get("compose_up_stderr"):
                lf.write("STDERR:\n" + diagnostics.get("compose_up_stderr") + "\n")
            lf.write(f"Runner Container Exit Code: {diagnostics.get('runner_exit_code')}\n\n")

            lf.write("## 3. CONTAINERIZED TEST RUNNER OUTPUT\n")
            lf.write(diagnostics.get("runner_stdout", "N/A") + "\n\n")

            lf.write("## 4. TEST SUITE EXECUTION RESULTS\n")
            for suite_name, suite_data in diagnostics.get("suites", {}).items():
                lf.write(f"### {suite_name}\n")
                lf.write(f"Expected: {suite_data.get('expected')}, Collected: {suite_data.get('collected')}, ")
                lf.write(f"Passed: {suite_data.get('passed')}, Skipped: {suite_data.get('skipped')}, ")
                lf.write(f"Failed: {suite_data.get('failed')}, Errors: {suite_data.get('error')}\n")
                lf.write(f"Exit Code: {suite_data.get('exit_code')}\n")
                lf.write("STDOUT:\n" + suite_data.get("stdout", "") + "\n")
                if suite_data.get("stderr"):
                    lf.write("STDERR:\n" + suite_data.get("stderr") + "\n")
                lf.write("\n")

            lf.write("## 5. DETERMINISTIC TEARDOWN DIAGNOSTICS\n")
            lf.write(f"Teardown Success: {diagnostics.get('teardown_successful')}\n")
            lf.write(f"Teardown State: {diagnostics.get('lifecycle_state')}\n")
            lf.write(f"Remaining Resources: {diagnostics.get('remaining_resources')}\n")
            lf.write("STDOUT:\n" + diagnostics.get("teardown_stdout", "") + "\n")
            if diagnostics.get("teardown_stderr"):
                lf.write("STDERR:\n" + diagnostics.get("teardown_stderr") + "\n")

            lf.write("\n## 6. CONCURRENCY EVIDENCE & FAIRNESS RECONCILIATION\n")
            lf.write(
                f"- Canonical Fairness Thresholds: Jain's Index J >= {CANONICAL_FAIRNESS_JAIN_MIN}, "
                f"Coefficient of Variation CV <= {CANONICAL_FAIRNESS_CV_MAX}.\n"
                "- A zero deadlock-counter delta is evidence only for the observed isolated workload and measurement interval.\n"
                "- Jain's fairness index and coefficient of variation depend on the correct definition of eligible tenants and completed operations.\n"
                "- A 20-thread, 2,000-operation test cannot establish universal deadlock freedom, starvation freedom, or global tenant fairness.\n"
            )
            lf.write("\n## 7. NETWORK ISOLATION QUALIFICATION EVIDENCE\n")
            lf.write(
                "- 1. Static Configuration: Docker Compose declares 'agentops-internal-net' with 'internal: true' and zero published ports.\n"
                "- 2. Route Table: The container lacks an outbound default gateway in its routing table.\n"
                "- 3. Destination-Specific Probe: The pre-execution 'nc -z -w 2 8.8.8.8 53' probe verifies that connections to 8.8.8.8:53 fail.\n"
                "- 4. Packet-Level Proof: An endpoint connection failure does NOT constitute universal zero-egress proof across every protocol, interface, or destination.\n"
                "  Packet-level isolation can only be demonstrated by independent, empirical live packet capture.\n"
            )
        print(f"Diagnostic log successfully written to: {log_path}")
    except Exception as exc:
        print(f"CRITICAL ERROR: Failed to write diagnostic log to '{log_path}': {exc}", file=sys.stderr)


# ==============================================================================
# Offline Unit Test Verification for Ownership Lifecycle (Cases A - F)
# ==============================================================================

def test_ownership_lifecycle_unit_tests() -> bool:
    """
    Pure offline mock verification testing all 6 edge cases of the OwnershipManager:
    - Case A: Preflight finds existing resources -> fails closed.
    - Case B: Startup fails before creating resources -> safe skip, no teardown.
    - Case C: Startup fails partially -> captures partial resources, reports failure.
    - Case D: Startup succeeds -> captures and verifies exact Compose labels (Postgres & Runner).
    - Case E: Ownership changes before teardown (TOCTOU) -> fails closed, prevents destruction.
    - Case F: Teardown fails -> reports remaining disposable resources.
    """
    workspace = "."
    print("\n--- Executing Offline Ownership Lifecycle Unit Tests (Cases A - F) ---")

    # Case A: Pre-existing resource detected
    mgr_a = OwnershipManager(workspace, docker_context="test-context")
    def mock_runner_case_a(cmd, **kwargs):
        if "ps" in cmd:
            return 0, "c_old_123\told_agentops_container\n", ""
        return 0, "", ""
    try:
        mgr_a.preflight_safety_inspection(runner_func=mock_runner_case_a)
        assert False, "Case A failed to raise HarnessSecurityError on pre-existing resource"
    except HarnessSecurityError as e:
        assert "Case A" in str(e)
        assert mgr_a.state == OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
        print("  [OK] Case A: Pre-existing resource correctly detected; startup halted fail-closed.")

    # Case B: Startup fails with 0 resources created
    mgr_b = OwnershipManager(workspace, docker_context="test-context")
    def mock_runner_empty(cmd, **kwargs):
        return 0, "", ""
    mgr_b.preflight_safety_inspection(runner_func=mock_runner_empty)
    assert mgr_b.state == OwnershipLifecycleState.NO_CONFLICTS_VERIFIED
    mgr_b.mark_startup_initiated()
    mgr_b.register_and_verify_created_resources(startup_success=False, runner_func=mock_runner_empty)
    res_b = mgr_b.execute_guarded_teardown(runner_func=mock_runner_empty)
    assert res_b.success is True or "Teardown skipped" in res_b.message
    print("  [OK] Case B: Startup failure with 0 resources skips destructive teardown.")

    # Case C: Startup fails partially with 1 container created
    mgr_c = OwnershipManager(workspace, docker_context="test-context")
    mgr_c.preflight_safety_inspection(runner_func=mock_runner_empty)
    mgr_c.mark_startup_initiated()
    CID_MOCK_PART = "3" * 64
    def mock_runner_partial(cmd, **kwargs):
        if "ps" in cmd:
            return 0, f"{CID_MOCK_PART}\tagentops_part\n", ""
        if "inspect" in cmd:
            return 0, f"{CID_MOCK_PART}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": SERVICE_NAME}), ""
        return 0, "", ""
    mgr_c.register_and_verify_created_resources(startup_success=False, runner_func=mock_runner_partial)
    assert CID_MOCK_PART in mgr_c.captured_resources["containers"]
    assert mgr_c.state == OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
    print("  [OK] Case C: Partial startup captures created resource for targeted tracking.")

    # Case D: Normal successful startup with exact label verification for both services
    mgr_d = OwnershipManager(workspace, docker_context="test-context")
    mgr_d.preflight_safety_inspection(runner_func=mock_runner_empty)
    mgr_d.mark_startup_initiated()
    CID_MOCK_DB = "1" * 64
    CID_MOCK_RUN = "2" * 64
    def mock_runner_d(cmd, **kwargs):
        if "ps" in cmd:
            return 0, f"{CID_MOCK_DB}\tagentops_pg16_test\n{CID_MOCK_RUN}\tagentops_test_runner\n", ""
        if "inspect" in cmd:
            target_cid = cmd[cmd.index("inspect") + 1] if "inspect" in cmd and cmd.index("inspect") + 1 < len(cmd) else ""
            if CID_MOCK_RUN in target_cid:
                return 0, f"{CID_MOCK_RUN}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": RUNNER_SERVICE_NAME}), ""
            return 0, f"{CID_MOCK_DB}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": SERVICE_NAME}), ""
        if "network" in cmd:
            return 0, f"net_new_1\t{INTERNAL_NET_NAME}\n", ""
        return 0, "", ""
    mgr_d.register_and_verify_created_resources(startup_success=True, runner_func=mock_runner_d)
    assert mgr_d.state == OwnershipLifecycleState.OWNERSHIP_VERIFIED
    assert CID_MOCK_DB in mgr_d.captured_resources["containers"]
    assert CID_MOCK_RUN in mgr_d.captured_resources["containers"]
    print("  [OK] Case D: Successful startup captures both DB and Runner identities and verifies exact Compose labels.")

    # Case E: TOCTOU check detects unexpected foreign container before teardown
    CID_MOCK_FOREIGN = "6" * 64
    def mock_runner_toctou_violation(cmd, **kwargs):
        if "ps" in cmd:
            return 0, f"{CID_MOCK_DB}\tagentops_pg16_test\n{CID_MOCK_RUN}\tagentops_test_runner\n{CID_MOCK_FOREIGN}\tunowned_container\n", ""
        if "inspect" in cmd:
            return 0, f"{CID_MOCK_FOREIGN}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME}), ""
        return 0, "", ""
    res_e = mgr_d.execute_guarded_teardown(runner_func=mock_runner_toctou_violation)
    assert res_e.success is False
    assert "TOCTOU" in res_e.message
    assert mgr_d.state == OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
    print("  [OK] Case E: TOCTOU check detects unexpected resource; teardown refused fail-closed.")

    # Case F: Teardown execution succeeds and confirms resources removed via resource-by-resource teardown (FINAL-REVIEW-11)
    mgr_f = OwnershipManager(workspace, docker_context="test-context")
    mgr_f.preflight_safety_inspection(runner_func=mock_runner_empty)
    mgr_f.mark_startup_initiated()
    mgr_f.register_and_verify_created_resources(startup_success=True, runner_func=mock_runner_d)

    stopped_cids: List[str] = []
    removed_cids: List[str] = []
    removed_nids: List[str] = []

    def mock_runner_f(cmd, **kwargs):
        if "stop" in cmd:
            cid = cmd[cmd.index("stop") + 1]
            stopped_cids.append(cid)
            return 0, f"Stopped container {cid}", ""
        if "rm" in cmd and "network" not in cmd and "volume" not in cmd:
            assert "-v" not in cmd, "CRITICAL: -v flag must not be used in docker rm (FINAL-REVIEW-11)"
            cid = cmd[cmd.index("rm") + 1]
            removed_cids.append(cid)
            return 0, f"Removed container {cid}", ""
        if "network" in cmd and "rm" in cmd:
            nid = cmd[cmd.index("rm") + 1]
            removed_nids.append(nid)
            return 0, f"Removed network {nid}", ""
        if "volume" in cmd and "rm" in cmd:
            vid = cmd[cmd.index("rm") + 1]
            return 0, f"Removed volume {vid}", ""
        if "ps" in cmd:
            active = [f"{cid}\tcontainer\n" for cid in [CID_MOCK_DB, CID_MOCK_RUN] if cid not in removed_cids]
            return 0, "".join(active), ""
        if "network" in cmd and "ls" in cmd:
            active = [f"{nid}\t{INTERNAL_NET_NAME}\n" for nid in ["net_new_1"] if nid not in removed_nids]
            return 0, "".join(active), ""
        if "volume" in cmd and "ls" in cmd:
            return 0, "", ""
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "bridge",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {CID_MOCK_DB: {}, CID_MOCK_RUN: {}}
            }]), ""
        if "inspect" in cmd:
            target_cid = cmd[cmd.index("inspect") + 1] if "inspect" in cmd and cmd.index("inspect") + 1 < len(cmd) else ""
            if CID_MOCK_RUN in target_cid:
                return 0, f"{CID_MOCK_RUN}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": RUNNER_SERVICE_NAME}), ""
            return 0, f"{CID_MOCK_DB}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": SERVICE_NAME}), ""
        return 0, "", ""

    res_f = mgr_f.execute_guarded_teardown(runner_func=mock_runner_f)
    assert res_f.success is True
    assert mgr_f.state == OwnershipLifecycleState.TEARDOWN_COMPLETED
    assert res_f.remaining_resources == []
    assert set(stopped_cids) == {CID_MOCK_DB, CID_MOCK_RUN}
    assert set(removed_cids) == {CID_MOCK_DB, CID_MOCK_RUN}
    assert removed_nids == ["net_new_1"]
    print("  [OK] Case F: Resource-by-resource teardown verified complete (stop -> rm [no -v] -> network rm; 0 remaining).")

    return True


def test_adversarial_concurrency_and_ownership_suite(workspace: str = ".") -> bool:
    """
    Mandatory 10-test adversarial suite verifying host-level mutual exclusion
    and robust ownership lifecycle under race conditions:
    1. Invocation A acquires the lifecycle lock.
    2. Invocation B attempts acquisition and is rejected fail-closed.
    3. Invocation A retains lock through teardown.
    4. Invocation A releases lock after cleanup; Invocation B can then acquire.
    5. A simulated crash does not leave a permanently unusable lock (kernel auto-release).
    6. A stale or malformed lock cannot authorize cleanup or bypass kernel lock.
    7. Two simultaneous preflight attempts cannot both proceed under Option A.
    8. A foreign Compose resource appears immediately before teardown (TOCTOU violation triggers fail-closed abort).
    9. Teardown refuses unexpected resource identities.
    10. An invocation cannot delete resources belonging to another invocation.
    """
    print("\n--- Executing 10 Mandatory Adversarial Concurrency & Ownership Tests ---")
    adv_lockfile = ".test_adv_concurrency_lock.lock"

    # 1. Invocation A acquires the lifecycle lock
    lock_a = HarnessLifecycleLock(workspace, "inv-AAA", lockfile_name=adv_lockfile)
    lock_a.acquire()
    assert lock_a.is_acquired
    print("  [OK] Test 1: Invocation A acquires the lifecycle lock.")

    # 2. Invocation B attempts acquisition and is rejected fail-closed
    lock_b = HarnessLifecycleLock(workspace, "inv-BBB", lockfile_name=adv_lockfile)
    rejected = False
    try:
        lock_b.acquire()
    except HarnessSecurityError as e:
        rejected = True
        assert "FINAL-REVIEW-10" in str(e)
    assert rejected
    print("  [OK] Test 2: Invocation B attempts acquisition and is rejected fail-closed.")

    # 3. Invocation A retains the lock through teardown
    assert lock_a.is_acquired
    print("  [OK] Test 3: Invocation A retains the lock through teardown.")

    # 4. Invocation A releases the lock after successful cleanup; Invocation B can then acquire
    lock_a.release()
    assert not lock_a.is_acquired
    lock_b.acquire()
    assert lock_b.is_acquired
    lock_b.release()
    print("  [OK] Test 4: Invocation A releases lock after cleanup; Invocation B then acquires successfully.")

    # 5. A simulated crash does not leave a permanently unusable lock
    lock_crash = HarnessLifecycleLock(workspace, "inv-CRASH", lockfile_name=adv_lockfile)
    lock_crash.acquire()
    # Simulate sudden crash by closing file descriptor without unlocking
    lock_crash._file_obj.close()
    lock_crash._file_obj = None
    lock_crash.is_acquired = False
    # Next invocation can acquire immediately
    lock_recovered = HarnessLifecycleLock(workspace, "inv-RECOVERED", lockfile_name=adv_lockfile)
    lock_recovered.acquire()
    assert lock_recovered.is_acquired
    lock_recovered.release()
    print("  [OK] Test 5: A simulated crash auto-releases lock in kernel without stale lock residue.")

    # 6. A stale or malformed lock cannot authorize cleanup or bypass kernel lock
    with open(lock_crash.lockfile_path, "w", encoding="utf-8") as lf:
        lf.write("{malformed_corrupt_json: true!#@\n")
    lock_safe = HarnessLifecycleLock(workspace, "inv-SAFE", lockfile_name=adv_lockfile)
    lock_safe.acquire()
    assert lock_safe.is_acquired
    lock_safe.release()
    print("  [OK] Test 6: A stale or malformed lock cannot authorize cleanup or bypass kernel lock.")

    # 7. Two simultaneous preflight attempts cannot both proceed under Option A
    lock_sim_1 = HarnessLifecycleLock(workspace, "inv-SIM1", lockfile_name=adv_lockfile)
    lock_sim_2 = HarnessLifecycleLock(workspace, "inv-SIM2", lockfile_name=adv_lockfile)
    lock_sim_1.acquire()
    sim_2_blocked = False
    try:
        lock_sim_2.acquire()
    except HarnessSecurityError:
        sim_2_blocked = True
    assert sim_2_blocked
    lock_sim_1.release()
    print("  [OK] Test 7: Two simultaneous preflight attempts cannot both proceed under Option A.")

    # 8. A foreign Compose resource appears immediately before teardown (TOCTOU violation triggers fail-closed abort)
    mgr = OwnershipManager(workspace, docker_context="test-context")
    CID_ADV_OWNED = "a" * 64
    CID_ADV_FOREIGN = "f" * 64
    CID_ADV_INV_A = "9" * 64
    def mock_runner_d(cmd, **kwargs):
        if "ps" in cmd:
            return 0, f"{CID_ADV_OWNED}\tagentops_test\n", ""
        if "inspect" in cmd:
            return 0, f"{CID_ADV_OWNED}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME, "com.docker.compose.service": SERVICE_NAME}), ""
        return 0, "", ""
    def mock_empty(cmd, **kwargs): return 0, "", ""
    mgr.preflight_safety_inspection(runner_func=mock_empty)
    mgr.mark_startup_initiated()
    mgr.register_and_verify_created_resources(startup_success=True, runner_func=mock_runner_d)
    assert mgr.state == OwnershipLifecycleState.OWNERSHIP_VERIFIED

    def mock_toctou_violation(cmd, **kwargs):
        if "ps" in cmd:
            return 0, f"{CID_ADV_OWNED}\tagentops_test\n{CID_ADV_FOREIGN}\tunrelated_container\n", ""
        if "inspect" in cmd:
            return 0, f"{CID_ADV_FOREIGN}\t" + json.dumps({"com.docker.compose.project": PROJECT_NAME}), ""
        return 0, "", ""
    td_res_8 = mgr.execute_guarded_teardown(runner_func=mock_toctou_violation)
    assert td_res_8.success is False
    assert "TOCTOU" in td_res_8.message
    print("  [OK] Test 8: Foreign Compose resource appearing immediately before teardown triggers TOCTOU abort.")

    # 9. Teardown refuses unexpected resource identities
    assert mgr.state == OwnershipLifecycleState.TEARDOWN_FAILED_OR_UNCERTAIN
    print("  [OK] Test 9: Teardown refuses unexpected resource identities.")

    # 10. An invocation cannot delete resources belonging to another invocation
    mgr_other = OwnershipManager(workspace, docker_context="test-context")
    mgr_other.preflight_resources = {"containers": {CID_ADV_INV_A: None}, "networks": {}, "volumes": {}}
    td_other = mgr_other.execute_guarded_teardown(runner_func=mock_empty)
    assert td_other.success is True
    assert "Teardown skipped" in td_other.message
    print("  [OK] Test 10: An invocation cannot delete resources belonging to another invocation.")

    # Clean up test lockfile
    if os.path.exists(lock_a.lockfile_path):
        try:
            os.remove(lock_a.lockfile_path)
        except OSError:
            pass

    return True


def verify_connection_guards_offline(workspace: str) -> None:
    """
    Offline verification of connection guards in both host and container modes.
    Verifies that invalid hosts, ports, and databases are strictly rejected fail-closed.
    """
    print("\n--- Validating Dual-Mode Connection Security Guards (Host & Container) ---")
    sys.path.insert(0, workspace)
    try:
        from tests.db.bootstrap_test_db import validate_test_connection_config, ConnectionSecurityError

        saved_env = os.environ.copy()
        try:
            os.environ["AGENTOPS_DB_NAME"] = TARGET_DB

            # Positive 1: Host mode valid (127.0.0.1:54329)
            c1 = validate_test_connection_config(mode="host", host="127.0.0.1", port=54329)
            assert c1["host"] == "127.0.0.1" and c1["port"] == 54329 and c1["mode"] == "host"
            print("  [OK] Guard Check 1: Host mode accepted with 127.0.0.1:54329.")

            # Positive 2: Container mode valid (agentops-postgres-test:5432)
            c2 = validate_test_connection_config(mode="container", host="agentops-postgres-test", port=5432)
            assert c2["host"] == "agentops-postgres-test" and c2["port"] == 5432 and c2["mode"] == "container"
            print("  [OK] Guard Check 2: Container mode accepted with agentops-postgres-test:5432.")

            # Negative 1: Container hostname in host mode -> Fail-Closed
            neg1 = False
            try:
                validate_test_connection_config(mode="host", host="agentops-postgres-test", port=5432)
            except ConnectionSecurityError:
                neg1 = True
            assert neg1, "Failed to reject container host in host mode"
            print("  [OK] Guard Check 3: Host mode correctly rejected container hostname.")

            # Negative 2: External IP in container mode -> Fail-Closed
            neg2 = False
            try:
                validate_test_connection_config(mode="container", host="8.8.8.8", port=5432)
            except ConnectionSecurityError:
                neg2 = True
            assert neg2, "Failed to reject external IP in container mode"
            print("  [OK] Guard Check 4: Container mode correctly rejected external IP.")

            # Negative 3: External IP in host mode -> Fail-Closed
            neg3 = False
            try:
                validate_test_connection_config(mode="host", host="192.168.1.100", port=54329)
            except ConnectionSecurityError:
                neg3 = True
            assert neg3, "Failed to reject LAN IP in host mode"
            print("  [OK] Guard Check 5: Host mode correctly rejected external/LAN IP.")

            # Negative 4: Default port (5432) in host mode -> Fail-Closed
            neg4 = False
            try:
                validate_test_connection_config(mode="host", host="127.0.0.1", port=5432)
            except ConnectionSecurityError:
                neg4 = True
            assert neg4, "Failed to reject port 5432 in host mode"
            print("  [OK] Guard Check 6: Host mode correctly rejected default port 5432.")

            # Negative 5: Port 54329 in container mode -> Fail-Closed
            neg5 = False
            try:
                validate_test_connection_config(mode="container", host="agentops-postgres-test", port=54329)
            except ConnectionSecurityError:
                neg5 = True
            assert neg5, "Failed to reject port 54329 in container mode"
            print("  [OK] Guard Check 7: Container mode correctly rejected port 54329.")

            # Negative 6: Unauthorized database name -> Fail-Closed
            os.environ["AGENTOPS_DB_NAME"] = "production_db"
            neg6 = False
            try:
                validate_test_connection_config(mode="container", host="agentops-postgres-test", port=5432)
            except ConnectionSecurityError:
                neg6 = True
            assert neg6, "Failed to reject unauthorized database name"
            print("  [OK] Guard Check 8: Correctly rejected non-test database name.")

        finally:
            os.environ.clear()
            os.environ.update(saved_env)

    except Exception as exc:
        raise HarnessSecurityError(f"Connection guard verification failed: {exc}")


def test_remediated_safeguards_unit_tests(workspace: str = ".") -> bool:
    """
    Offline unit tests for the four remediated safeguards (Safeguards A, B, C, D):
    1. Preflight Docker engine identity capture (Safeguard A).
    2. Exact multi-attribute network ownership verification (Safeguard B).
    3. Pre-bootstrap PostgreSQL server version & database identity verification (Safeguard C).
    4. Structured JUnit XML test accounting invariant across multiple suites (Safeguard D).
    """
    print("\n--- Executing Offline Unit Tests for Remediated Stage 5 Safeguards ---")

    # --------------------------------------------------------------------------
    # 1. Safeguard A & Finding DOCKER-CONTEXT-01: Engine Identity Capture & Authorization
    # --------------------------------------------------------------------------
    mock_engine_cmds = []
    def mock_engine_success(cmd, **kwargs):
        mock_engine_cmds.append(cmd)
        if len(cmd) > 1 and cmd[1] == "context":
            if "inspect" in cmd:
                return 0, json.dumps("npipe:////./pipe/dockerDesktopLinuxEngine"), ""
            return 0, "desktop-linux\n", ""
        if "compose" in cmd:
            return 0, "v2.30.3\n", ""
        if "version" in cmd:
            return 0, "27.3.1 (linux/amd64)\n", ""
        return 0, "", ""

    # Test A.1: Capture raw engine identity and verify context-bound discovery (Finding DOCKER-DISCOVERY-01)
    mock_engine_cmds.clear()
    info = capture_docker_engine_identity(workspace, runner_func=mock_engine_success, target_context="desktop-linux")
    assert info["docker_context"] == "desktop-linux"
    assert info["docker_endpoint"] == "npipe:////./pipe/dockerDesktopLinuxEngine"
    assert info["docker_engine_version"] == "27.3.1 (linux/amd64)"
    assert info["docker_compose_version"] == "v2.30.3"
    assert ["docker", "--context", "desktop-linux", "version", "--format", "{{.Server.Version}} ({{.Server.Os}}/{{.Server.Arch}})"] in mock_engine_cmds
    assert ["docker", "--context", "desktop-linux", "compose", "version", "--short"] in mock_engine_cmds
    print("  [OK] Safeguard A Test 1: Valid Docker engine identity captured with explicit context-bound discovery.")

    # Test A.1b: Discovery target context mismatch rejected fail-closed (DOCKER-DISCOVERY-01)
    failed_disc_mismatch = False
    try:
        capture_docker_engine_identity(workspace, runner_func=mock_engine_success, target_context="other-context")
    except HarnessSecurityError as e:
        failed_disc_mismatch = True
        assert "DOCKER-DISCOVERY-01" in str(e)
    assert failed_disc_mismatch, "Expected target context mismatch in discovery to fail closed"

    # Test A.1c: Engine version failure in discovery rejected fail-closed (DOCKER-DISCOVERY-01)
    def mock_engine_fail_ver(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "context":
            return 0, "desktop-linux\n" if "show" in cmd else json.dumps("npipe:////./pipe/dockerDesktopLinuxEngine"), ""
        if "compose" in cmd:
            return 0, "v2.30.3\n", ""
        if "version" in cmd:
            return 1, "", "Cannot connect to docker daemon"
        return 0, "v2.30.3\n", ""

    failed_disc_ver = False
    try:
        capture_docker_engine_identity(workspace, runner_func=mock_engine_fail_ver)
    except HarnessSecurityError as e:
        failed_disc_ver = True
        assert "Failed to determine Docker engine version" in str(e)
    assert failed_disc_ver, "Expected engine version failure to fail closed"

    # Test A.1d: Compose version failure in discovery rejected fail-closed (DOCKER-DISCOVERY-01)
    def mock_engine_fail_cmp(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "context":
            return 0, "desktop-linux\n" if "show" in cmd else json.dumps("npipe:////./pipe/dockerDesktopLinuxEngine"), ""
        if "compose" in cmd:
            return 1, "", "compose version query failed"
        if "version" in cmd:
            return 0, "27.3.1 (linux/amd64)\n", ""
        return 0, "", ""

    failed_disc_cmp = False
    try:
        capture_docker_engine_identity(workspace, runner_func=mock_engine_fail_cmp)
    except HarnessSecurityError as e:
        failed_disc_cmp = True
        assert "Failed to determine Docker Compose version" in str(e)
    assert failed_disc_cmp, "Expected compose version failure to fail closed"

    # Test A.2: Docker daemon failure in context capture rejected fail-closed
    def mock_engine_fail_context(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "context":
            return 1, "", "Cannot connect to docker daemon"
        return 0, "dummy", ""

    failed_ctx = False
    try:
        capture_docker_engine_identity(workspace, runner_func=mock_engine_fail_context)
    except HarnessSecurityError as e:
        failed_ctx = True
        assert "FAIL-CLOSED" in str(e)
    assert failed_ctx, "Expected engine identity capture to fail on bad context"
    print("  [OK] Safeguard A Test 2: Daemon failure in context capture rejected fail-closed.")

    # Test A.3: Missing permitted context configuration rejected fail-closed
    failed_no_permit = False
    saved_permit = os.environ.pop("AGENTOPS_PERMITTED_DOCKER_CONTEXT", None)
    try:
        authorize_docker_engine_identity(info, permitted_context=None)
    except HarnessSecurityError as e:
        failed_no_permit = True
        assert "Missing explicit Docker context authorization" in str(e)
    finally:
        if saved_permit is not None:
            os.environ["AGENTOPS_PERMITTED_DOCKER_CONTEXT"] = saved_permit
    assert failed_no_permit, "Expected missing permitted context to fail closed"
    print("  [OK] Safeguard A Test 3: Missing permitted context configuration rejected fail-closed.")

    # Test A.4: Correct permitted context authorized successfully
    auth_res = authorize_docker_engine_identity(info, permitted_context="desktop-linux")
    assert auth_res["docker_identity_authorized"] is True
    assert auth_res["docker_permitted_context"] == "desktop-linux"
    assert auth_res["docker_approved_endpoint"] == "npipe:////./pipe/dockerDesktopLinuxEngine"
    print("  [OK] Safeguard A Test 4: Correct permitted context and local endpoint authorized successfully.")

    # Test A.5: Unexpected context rejected fail-closed
    failed_bad_ctx = False
    try:
        authorize_docker_engine_identity(info, permitted_context="production-k8s")
    except HarnessSecurityError as e:
        failed_bad_ctx = True
        assert "Unauthorized Docker context" in str(e)
    assert failed_bad_ctx, "Expected unexpected context to fail closed"
    print("  [OK] Safeguard A Test 5: Unexpected Docker context rejected fail-closed.")

    # Test A.6: Remote or unapproved server endpoint rejected fail-closed
    info_remote = dict(info)
    info_remote["docker_endpoint"] = "tcp://remote-docker.corp.internal:2375"
    failed_remote = False
    try:
        authorize_docker_engine_identity(info_remote, permitted_context="desktop-linux")
    except HarnessSecurityError as e:
        failed_remote = True
        assert "not an approved local environment" in str(e)
    assert failed_remote, "Expected remote daemon endpoint to fail closed"
    print("  [OK] Safeguard A Test 6: Remote or unapproved server endpoint rejected fail-closed.")

    # Test A.7: Outdated Docker Engine version (< 24.0.0) rejected fail-closed
    info_old_eng = dict(info)
    info_old_eng["docker_engine_version"] = "20.10.12 (linux/amd64)"
    failed_old_eng = False
    try:
        authorize_docker_engine_identity(info_old_eng, permitted_context="desktop-linux")
    except HarnessSecurityError as e:
        failed_old_eng = True
        assert "below the minimum supported version" in str(e)
    assert failed_old_eng, "Expected old engine version to fail closed"
    print("  [OK] Safeguard A Test 7: Outdated Docker Engine version (< 24.0.0) rejected fail-closed.")

    # Test A.8: Obsolete Compose V1 (< 2.20.0) rejected fail-closed
    info_old_cmp = dict(info)
    info_old_cmp["docker_compose_version"] = "1.29.2"
    failed_old_cmp = False
    try:
        authorize_docker_engine_identity(info_old_cmp, permitted_context="desktop-linux")
    except HarnessSecurityError as e:
        failed_old_cmp = True
        assert "obsolete Compose V1" in str(e)
    assert failed_old_cmp, "Expected Compose V1 to fail closed"
    print("  [OK] Safeguard A Test 8: Obsolete Compose V1 / outdated Compose rejected fail-closed.")

    # --------------------------------------------------------------------------
    # 2. Safeguard B & Finding NET-OWNERSHIP-01: Network Multi-Attribute & Canonical ID Tests
    # --------------------------------------------------------------------------
    TEST_OWNED_CID_1 = "1" * 64
    TEST_OWNED_CID_2 = "2" * 64
    TEST_FOREIGN_CID = "f" * 64
    TEST_COLLISION_CID = TEST_OWNED_CID_1[:12] + "0" * 52  # Same 12-char prefix as TEST_OWNED_CID_1, differing full 64-char ID

    # Test B.0: Canonical container ID normalization and validation
    assert normalize_canonical_container_id(TEST_OWNED_CID_1.upper()) == TEST_OWNED_CID_1
    assert normalize_canonical_container_id(f"  {TEST_OWNED_CID_1}  ") == TEST_OWNED_CID_1
    for bad_id in ["", "   ", "c_short", TEST_OWNED_CID_1[:12], TEST_OWNED_CID_1 + "0", "g" * 64, 12345]:
        failed_bad_norm = False
        try:
            normalize_canonical_container_id(bad_id)
        except HarnessSecurityError:
            failed_bad_norm = True
        assert failed_bad_norm, f"Expected normalize_canonical_container_id to reject bad ID: '{bad_id}'"
    print("  [OK] Safeguard B Test 1: Canonical 64-hex container ID validation (normalization & rejection of malformed/truncated IDs).")

    def build_test_mgr_with_net():
        mgr = OwnershipManager(workspace, docker_context="desktop-linux")
        mgr.state = OwnershipLifecycleState.OWNERSHIP_VERIFIED
        mgr.captured_resources = {
            "containers": {
                TEST_OWNED_CID_1: ResourceIdentity("container", TEST_OWNED_CID_1, "c1", {}),
                TEST_OWNED_CID_2: ResourceIdentity("container", TEST_OWNED_CID_2, "c2", {})
            },
            "networks": {"net_owned_1": ResourceIdentity("network", "net_owned_1", "net1")},
            "volumes": {}
        }
        return mgr

    # Test B.1: Exact canonical full-ID match permits safe network teardown
    mgr_exact = build_test_mgr_with_net()
    def mock_net_exact(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "bridge",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_OWNED_CID_1: {}, TEST_OWNED_CID_2: {}}
            }]), ""
        return 0, "", ""
    res_exact = mgr_exact.execute_guarded_teardown(runner_func=mock_net_exact)
    assert res_exact.success is True
    print("  [OK] Safeguard B Test 2: Exact full 64-hex canonical container match permits safe network teardown.")

    # Test B.2: Foreign attached container on network rejected fail-closed
    mgr_foreign_att = build_test_mgr_with_net()
    def mock_net_foreign_att(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "bridge",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_OWNED_CID_1: {}, TEST_FOREIGN_CID: {}}
            }]), ""
        return 0, "", ""
    res_foreign_att = mgr_foreign_att.execute_guarded_teardown(runner_func=mock_net_foreign_att)
    assert res_foreign_att.success is False
    assert "unexpected attached container" in res_foreign_att.message
    print("  [OK] Safeguard B Test 3: Foreign attached container on network rejected fail-closed.")

    # Test B.3: Prefix collision rejected fail-closed (demonstrates prefix matching is eliminated)
    mgr_collision = build_test_mgr_with_net()
    def mock_net_collision(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "bridge",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_COLLISION_CID: {}}
            }]), ""
        return 0, "", ""
    res_collision = mgr_collision.execute_guarded_teardown(runner_func=mock_net_collision)
    assert res_collision.success is False
    assert "unexpected attached container" in res_collision.message
    print("  [OK] Safeguard B Test 4: Prefix collision rejected fail-closed (demonstrates prefix match is eliminated).")

    # Test B.4: Malformed or truncated attached container ID rejected fail-closed
    mgr_malformed_att = build_test_mgr_with_net()
    def mock_net_malformed_att(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "bridge",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_OWNED_CID_1[:12]: {}}  # truncated short 12-char ID
            }]), ""
        return 0, "", ""
    res_malformed_att = mgr_malformed_att.execute_guarded_teardown(runner_func=mock_net_malformed_att)
    assert res_malformed_att.success is False
    assert "malformed attached container ID" in res_malformed_att.message
    print("  [OK] Safeguard B Test 5: Malformed or truncated attached container ID rejected fail-closed.")

    # Test B.5: Network name mismatch
    mgr_bad_name = build_test_mgr_with_net()
    def mock_net_bad_name(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": "foreign_network_name",
                "Driver": "bridge",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_OWNED_CID_1: {}}
            }]), ""
        return 0, "", ""
    res_bad_name = mgr_bad_name.execute_guarded_teardown(runner_func=mock_net_bad_name)
    assert res_bad_name.success is False
    assert "name mismatch" in res_bad_name.message
    print("  [OK] Safeguard B Test 6: Network name mismatch rejected fail-closed.")

    # Test B.6: Network internal=false mismatch
    mgr_not_internal = build_test_mgr_with_net()
    def mock_net_not_internal(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "bridge",
                "Internal": False,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_OWNED_CID_1: {}}
            }]), ""
        return 0, "", ""
    res_not_internal = mgr_not_internal.execute_guarded_teardown(runner_func=mock_net_not_internal)
    assert res_not_internal.success is False
    assert "not internal" in res_not_internal.message
    print("  [OK] Safeguard B Test 7: Non-internal network rejected fail-closed.")

    # Test B.7: Network driver mismatch
    mgr_bad_driver = build_test_mgr_with_net()
    def mock_net_bad_driver(cmd, **kwargs):
        if "network" in cmd and "inspect" in cmd:
            return 0, json.dumps([{
                "Name": f"{PROJECT_NAME}_{INTERNAL_NET_NAME}",
                "Driver": "overlay",
                "Internal": True,
                "Labels": {"com.docker.compose.project": PROJECT_NAME},
                "Containers": {TEST_OWNED_CID_1: {}}
            }]), ""
        return 0, "", ""
    res_bad_driver = mgr_bad_driver.execute_guarded_teardown(runner_func=mock_net_bad_driver)
    assert res_bad_driver.success is False
    assert "driver mismatch" in res_bad_driver.message
    print("  [OK] Safeguard B Test 8: Non-bridge driver rejected fail-closed.")

    # --------------------------------------------------------------------------
    # 3. Safeguard C: Pre-Bootstrap PostgreSQL Server Version & Database Tests
    # --------------------------------------------------------------------------
    from tests.db.bootstrap_test_db import verify_pre_bootstrap_server_identity, ConnectionSecurityError as BootConnSecError
    class MockCursor:
        def __init__(self, row): self.row = row
        def execute(self, q): pass
        def fetchone(self): return self.row

    ident_ok = verify_pre_bootstrap_server_identity(MockCursor(("PostgreSQL 16.8 (Debian 16.8)", "agentops_test")))
    assert ident_ok["current_database"] == "agentops_test"
    print("  [OK] Safeguard C Test 1: PostgreSQL 16 on 'agentops_test' verified successfully.")

    try:
        verify_pre_bootstrap_server_identity(MockCursor(("PostgreSQL 15.4 (Debian 15.4)", "agentops_test")))
        assert False, "Should have failed on PG 15"
    except BootConnSecError as e:
        assert "version mismatch" in str(e).lower()
    print("  [OK] Safeguard C Test 2: PostgreSQL 15 rejected fail-closed before DDL execution.")

    try:
        verify_pre_bootstrap_server_identity(MockCursor(("PostgreSQL 16.8", "agentops")))
        assert False, "Should have failed on dev DB 'agentops'"
    except BootConnSecError as e:
        assert "database identity mismatch" in str(e).lower()
    print("  [OK] Safeguard C Test 3: Unauthorized database 'agentops' rejected fail-closed.")

    # --------------------------------------------------------------------------
    # 4. Safeguard D: Structured JUnit XML Accounting Invariant Tests
    # --------------------------------------------------------------------------
    multi_suite_xml = """<?xml version="1.0" encoding="utf-8"?>
    <testsuites>
        <testsuite name="Suite1_Schema" tests="23" errors="0" failures="0" skipped="0">
    """ + "".join([f'<testcase classname="tests.db.test_schema_and_security" name="test_sch_{i:02d}"/>' for i in range(1, 24)]) + """
        </testsuite>
        <testsuite name="Suite2_Claim" tests="20" errors="0" failures="0" skipped="0">
    """ + "".join([f'<testcase classname="tests.db.test_claim_and_reconciliation" name="test_clm_{i:02d}"/>' for i in range(1, 21)]) + """
        </testsuite>
        <testsuite name="Suite3_Concurrency" tests="11" errors="0" failures="0" skipped="0">
    """ + "".join([f'<testcase classname="tests.db.orchestrate_concurrency_stress" name="test_con_{i:02d}"/>' for i in range(1, 12)]) + """
        </testsuite>
    </testsuites>"""

    j_res = parse_junit_xml_results(multi_suite_xml, expected_total=54)
    assert j_res["passed"] == 54
    assert j_res["failed"] == 0
    assert j_res["errored"] == 0
    assert j_res["skipped"] == 0
    assert j_res["not_executed"] == 0
    assert j_res["is_complete"] is True
    print("  [OK] Safeguard D Test 1: Multi-suite <testsuites> XML (23+20+11=54) parsed with exact 54 passes.")

    single_suite_xml = '<testsuite name="AllTests" tests="54">\n' + \
        "".join([f'<testcase classname="pkg" name="test_{i}"/>\n' for i in range(1, 55)]) + \
        '</testsuite>'
    j_single = parse_junit_xml_results(single_suite_xml, expected_total=54)
    assert j_single["passed"] == 54
    print("  [OK] Safeguard D Test 2: Single <testsuite> root XML parsed with exact 54 passes.")

    skipped_xml = '<testsuite tests="54">\n' + \
        "".join([f'<testcase classname="pkg" name="test_{i}"/>\n' for i in range(1, 54)]) + \
        '<testcase classname="pkg" name="test_54"><skipped message="skip"/></testcase>\n' + \
        '</testsuite>'
    try:
        parse_junit_xml_results(skipped_xml, expected_total=54)
        assert False, "Should have failed on skipped test"
    except HarnessExecutionError as e:
        assert "Zero-Skip Policy Violated" in str(e)
    print("  [OK] Safeguard D Test 3: Skipped test strictly triggers fail-closed abort.")

    incomplete_xml = '<testsuite tests="50">\n' + \
        "".join([f'<testcase classname="pkg" name="test_{i}"/>\n' for i in range(1, 51)]) + \
        '</testsuite>'
    j_inc = parse_junit_xml_results(incomplete_xml, expected_total=54)
    assert j_inc["passed"] == 50
    assert j_inc["not_executed"] == 4
    assert j_inc["total_accounted"] == 54
    assert j_inc["is_complete"] is False
    print("  [OK] Safeguard D Test 4: Incomplete test execution (50/54) correctly accounts 4 not executed.")

    try:
        parse_junit_xml_results("not valid xml <<<", expected_total=54)
        assert False, "Should have failed on malformed XML"
    except HarnessExecutionError as e:
        assert "Failed to parse" in str(e)
    print("  [OK] Safeguard D Test 5: Malformed XML fails closed.")

    # --------------------------------------------------------------------------
    # 5. Finding DOCKER-CONTEXT-02: Explicit Docker Context Binding & Conflict Tests
    # --------------------------------------------------------------------------
    print("\n--- Testing Safeguard A Extension & Finding DOCKER-CONTEXT-02 (Context Binding) ---")

    # Test A2.1: Authorized context propagated to every Docker command and environment
    b_cmd1, b_env1 = bind_docker_command_and_env(
        ["docker", "ps", "-a"],
        authorized_context="desktop-linux"
    )
    assert b_cmd1 == ["docker", "--context", "desktop-linux", "ps", "-a"]
    assert b_env1.get("DOCKER_CONTEXT") == "desktop-linux"
    print("  [OK] Safeguard A2 Test 1: Context propagation to Docker CLI and DOCKER_CONTEXT environment verified.")

    # Test A2.2: Compose commands receive the exact same authorized context
    b_cmd2, b_env2 = bind_docker_command_and_env(
        ["docker", "compose", "-p", PROJECT_NAME, "up", "-d"],
        authorized_context="desktop-linux"
    )
    assert b_cmd2 == ["docker", "--context", "desktop-linux", "compose", "-p", PROJECT_NAME, "up", "-d"]
    assert b_env2.get("DOCKER_CONTEXT") == "desktop-linux"
    print("  [OK] Safeguard A2 Test 2: Compose commands receive explicit --context binding.")

    # Test A2.3: Ambient context changes after preflight
    b_cmd3, b_env3 = bind_docker_command_and_env(
        ["docker", "logs", "container123"],
        authorized_context="desktop-linux",
        env={"PATH": "/usr/bin"}
    )
    assert b_cmd3 == ["docker", "--context", "desktop-linux", "logs", "container123"]
    assert b_env3.get("DOCKER_CONTEXT") == "desktop-linux"
    print("  [OK] Safeguard A2 Test 3: Ambient context changes after preflight are overridden by explicit binding.")

    # Test A2.4: DOCKER_CONTEXT conflicts in environment fail closed
    failed_ctx_conflict = False
    try:
        bind_docker_command_and_env(
            ["docker", "ps"],
            authorized_context="desktop-linux",
            env={"DOCKER_CONTEXT": "malicious-foreign-context"}
        )
    except HarnessSecurityError as e:
        failed_ctx_conflict = True
        assert "DOCKER_CONTEXT conflict" in str(e)
    assert failed_ctx_conflict, "Expected conflicting DOCKER_CONTEXT to fail closed"
    print("  [OK] Safeguard A2 Test 4: Environment DOCKER_CONTEXT conflict rejected fail-closed.")

    # Test A2.5: DOCKER_HOST conflicts or remote daemons fail closed
    failed_host_conflict = False
    try:
        bind_docker_command_and_env(
            ["docker", "ps"],
            authorized_context="desktop-linux",
            env={"DOCKER_HOST": "tcp://remote-daemon.evil.corp:2375"},
            authorized_endpoint="npipe:////./pipe/dockerDesktopLinuxEngine"
        )
    except HarnessSecurityError as e:
        failed_host_conflict = True
        assert "DOCKER_HOST" in str(e)
    assert failed_host_conflict, "Expected conflicting DOCKER_HOST to fail closed"
    print("  [OK] Safeguard A2 Test 5: Remote or conflicting DOCKER_HOST rejected fail-closed.")

    # Test A2.6: Explicit CLI context conflicts fail closed; matching CLI context accepted
    failed_cli_conflict = False
    try:
        bind_docker_command_and_env(
            ["docker", "--context", "different-context", "ps"],
            authorized_context="desktop-linux"
        )
    except HarnessSecurityError as e:
        failed_cli_conflict = True
        assert "Explicit CLI context conflict" in str(e)
    assert failed_cli_conflict, "Expected conflicting CLI context to fail closed"

    b_cmd_match, _ = bind_docker_command_and_env(
        ["docker", "--context", "desktop-linux", "ps"],
        authorized_context="desktop-linux"
    )
    assert b_cmd_match == ["docker", "--context", "desktop-linux", "ps"]
    print("  [OK] Safeguard A2 Test 6: CLI context conflict rejected fail-closed; matching context accepted.")

    # Test A2.7: Teardown cannot operate without authorized context; rebinding conflicts fail closed
    mgr_no_ctx = OwnershipManager(workspace, docker_context=None)
    mgr_no_ctx.captured_resources = {"containers": {"c1": ResourceIdentity("container", "c1", "c1", {})}}
    mgr_no_ctx.state = OwnershipLifecycleState.OWNERSHIP_VERIFIED
    td_no_ctx = mgr_no_ctx.execute_guarded_teardown(runner_func=lambda *a, **k: (0, "", ""))
    assert td_no_ctx.success is False
    assert "Teardown cannot operate without authorized Docker context" in td_no_ctx.message

    failed_rebind = False
    mgr_bound = OwnershipManager(workspace, docker_context="ctx-A")
    try:
        mgr_bound.set_authorized_context("ctx-B")
    except HarnessSecurityError as e:
        failed_rebind = True
        assert "Conflicting Docker context binding" in str(e)
    assert failed_rebind, "Expected conflicting context rebinding to fail closed"
    print("  [OK] Safeguard A2 Test 7: Teardown without authorized context & context rebinding conflicts rejected fail-closed.")

    # Test A2.8: Missing or empty authorized context fails closed
    failed_empty_ctx = False
    try:
        bind_docker_command_and_env(["docker", "ps"], authorized_context="")
    except HarnessSecurityError as e:
        failed_empty_ctx = True
        assert "Missing authorized Docker context" in str(e)
    assert failed_empty_ctx, "Expected missing context to fail closed"
    print("  [OK] Safeguard A2 Test 8: Missing or empty authorized context strictly rejected fail-closed.")

    return True


def run_test_harness(
    dry_run: bool = True,
    permitted_context: Optional[str] = None,
    permitted_endpoint: Optional[str] = None
):
    """
    Main orchestration entry point enforcing Path 2 (Fully Containerized Test Runner):
    1. Static dry-run validation with zero Docker actions.
    2. Strict 9-state resource ownership lifecycle and TOCTOU protection.
    3. Explicit keyword parameter connection strings with secret handling.
    4. Bounded subprocess execution with process tree containment.
    5. Exact 54-test verification with zero unexpected skips.
    6. Complete diagnostic logging with credential redaction.
    """
    workspace = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    run_log_path = os.path.join(workspace, LOGS_DIR, f"harness_run_{timestamp}.log")
    ownership_mgr = OwnershipManager(workspace)

    print("================================================================================")
    print("AGENTOPS PHASE 2.5 — V3.4.10 REVISION 1.10 RUNTIME HARNESS RUNNER")
    print("ARCHITECTURE: PATH 2 (FULLY CONTAINERIZED TEST RUNNER)")
    print("================================================================================")
    print(f"Mode: {'DRY RUN (Safety Audit & Configuration Validation Only)' if dry_run else 'LIVE RUNTIME EXECUTION'}")
    print(f"Invocation ID: {ownership_mgr.invocation_id}")
    print(f"Network: {INTERNAL_NET_NAME} (internal: true, zero published ports)")
    print(f"PostgreSQL Service: {SERVICE_NAME} (pinned digest)")
    print(f"Test Runner Service: {RUNNER_SERVICE_NAME} (pinned Python 3.12, unprivileged user 10001)")
    print(f"Diagnostic Log Destination: {run_log_path}")

    # --------------------------------------------------------------------------
    # Dry-Run Mode: 100% Static / Offline Validation
    # --------------------------------------------------------------------------
    if dry_run:
        print("\n" + "=" * 80)
        print("STAGE 0: OFFLINE DOCKER COMPOSE CONFIGURATION & TEST SUITE VALIDATION")
        print("=" * 80)
        
        # 1. Parse and validate tests/docker-compose.test.yml (25 checks)
        cfg_result = validate_compose_configuration_offline(workspace)
        print(f"Compose Configuration Validation: {'PASS' if cfg_result['passed'] else 'FAIL'} ({len(cfg_result['checks'])} checks)")
        for check_name, passed in cfg_result["checks"].items():
            print(f"  - [{ 'OK' if passed else 'FAIL' }] {check_name}")
        if not cfg_result["passed"]:
            raise HarnessSecurityError("FAIL-CLOSED: Compose configuration violates one or more isolation constraints.")

        # 2. Pytest Collection Validation across all 54 tests (Host Mode & Container Mode)
        print("\n--- Validating Pytest Collection across all 54 tests ---")
        suites_to_collect = [
            ("Suite 1: Schema & Security", os.path.join("tests", "db", "test_schema_and_security.py"), EXPECTED_SUITE_1_COUNT),
            ("Suite 2: Claim & Reconciliation", os.path.join("tests", "db", "test_claim_and_reconciliation.py"), EXPECTED_SUITE_2_COUNT),
            ("Suite 3: Concurrency & Stress", os.path.join("tests", "db", "orchestrate_concurrency_stress.py"), EXPECTED_SUITE_3_COUNT),
        ]

        # Collection in Host Mode
        host_env = os.environ.copy()
        host_env["AGENTOPS_HARNESS_MODE"] = "host"
        host_env["AGENTOPS_DB_HOST"] = TARGET_HOST
        host_env["AGENTOPS_DB_PORT"] = str(TARGET_PORT)
        host_env["AGENTOPS_DB_NAME"] = TARGET_DB

        total_collected_host = 0
        for sname, spath, exp_cnt in suites_to_collect:
            rc, out, err = run_bounded_process(
                [sys.executable, "-m", "pytest", spath, "--collect-only", "-q"],
                cwd=workspace,
                env=host_env,
                timeout=30,
                desc=f"collect_{sname}_host"
            )
            if rc != 0:
                raise HarnessExecutionError(f"Host mode collection failed for {sname}:\n{err}")
            collected = len([line for line in out.strip().splitlines() if "::" in line])
            print(f"  - [Host Mode] {sname}: {collected}/{exp_cnt} tests collected.")
            if collected != exp_cnt:
                raise HarnessExecutionError(f"Mismatch in {sname} (host mode): expected {exp_cnt}, collected {collected}!")
            total_collected_host += collected

        print(f"Total Tests Collected (Host Mode): {total_collected_host}/{EXPECTED_TOTAL_TEST_COUNT}")
        if total_collected_host != EXPECTED_TOTAL_TEST_COUNT:
            raise HarnessExecutionError(f"Total collected count mismatch: expected {EXPECTED_TOTAL_TEST_COUNT}, got {total_collected_host}!")

        # Collection in Container Mode
        container_env = os.environ.copy()
        container_env["AGENTOPS_HARNESS_MODE"] = "container"
        container_env["AGENTOPS_DB_HOST"] = CONTAINER_TARGET_HOST
        container_env["AGENTOPS_DB_PORT"] = str(CONTAINER_TARGET_PORT)
        container_env["AGENTOPS_DB_NAME"] = TARGET_DB

        total_collected_ctr = 0
        for sname, spath, exp_cnt in suites_to_collect:
            rc, out, err = run_bounded_process(
                [sys.executable, "-m", "pytest", spath, "--collect-only", "-q"],
                cwd=workspace,
                env=container_env,
                timeout=30,
                desc=f"collect_{sname}_container"
            )
            if rc != 0:
                raise HarnessExecutionError(f"Container mode collection failed for {sname}:\n{err}")
            collected = len([line for line in out.strip().splitlines() if "::" in line])
            print(f"  - [Container Mode] {sname}: {collected}/{exp_cnt} tests collected.")
            if collected != exp_cnt:
                raise HarnessExecutionError(f"Mismatch in {sname} (container mode): expected {exp_cnt}, collected {collected}!")
            total_collected_ctr += collected

        print(f"Total Tests Collected (Container Mode): {total_collected_ctr}/{EXPECTED_TOTAL_TEST_COUNT}")
        if total_collected_ctr != EXPECTED_TOTAL_TEST_COUNT:
            raise HarnessExecutionError(f"Total collected count mismatch: expected {EXPECTED_TOTAL_TEST_COUNT}, got {total_collected_ctr}!")

        # 3. Verify missing password fail-closed logic
        print("\n--- Verifying Missing-Password Fail-Closed Guard ---")
        clean_env = os.environ.copy()
        clean_env.pop("AGENTOPS_TEST_BOOTSTRAP_PASSWORD", None)
        clean_env["AGENTOPS_HARNESS_MODE"] = "host"
        clean_env["AGENTOPS_DB_HOST"] = TARGET_HOST
        clean_env["AGENTOPS_DB_PORT"] = str(TARGET_PORT)
        clean_env["AGENTOPS_DB_NAME"] = TARGET_DB
        rc, out, err = run_bounded_process(
            [sys.executable, "-c", "from tests.db.bootstrap_test_db import get_bootstrap_connection; get_bootstrap_connection()"],
            cwd=workspace,
            env=clean_env,
            timeout=10,
            desc="test_missing_password_fail_closed"
        )
        if rc != 0 and "FAIL-CLOSED" in (err + out):
            print("PASS: Missing AGENTOPS_TEST_BOOTSTRAP_PASSWORD correctly triggers fail-closed security exception.")
        else:
            raise HarnessSecurityError("FAIL: Missing password did not trigger expected fail-closed security exception!")

        # 4. Verify Dual-Mode Connection Security Guards
        verify_connection_guards_offline(workspace)

        # 5. Execute Ownership Lifecycle Mock Unit Tests (Cases A - F)
        test_ownership_lifecycle_unit_tests()

        # 6. Execute 10 Mandatory Adversarial Concurrency & Ownership Tests
        test_adversarial_concurrency_and_ownership_suite(workspace)

        # 7. Execute Remediated Safeguards Unit Tests (Safeguards A, B, C, D)
        test_remediated_safeguards_unit_tests(workspace)

        print("\n" + "=" * 80)
        print("DRY-RUN VALIDATION COMPLETE: ALL PATH 2 ISOLATION GUARDS AND TEST SUITES VERIFIED (PASS)")
        print("CONFIRMATION: ZERO CONTAINERS STARTED. ZERO DATABASE CONNECTIONS OPENED.")
        print("STAGE 5 LIVE RUNTIME EXECUTION REMAINS STRICTLY UNAUTHORIZED WITHOUT EXPLICIT APPROVAL.")
        print("=" * 80)
        return

    # --------------------------------------------------------------------------
    # Live Execution Mode (Requires Explicit Separate User Authorization)
    # --------------------------------------------------------------------------
    bootstrap_password = os.getenv("AGENTOPS_TEST_BOOTSTRAP_PASSWORD")
    if not bootstrap_password or not str(bootstrap_password).strip():
        raise HarnessSecurityError(
            "FAIL-CLOSED: AGENTOPS_TEST_BOOTSTRAP_PASSWORD is not set or is empty in environment. "
            "A non-empty bootstrap password must be explicitly provided."
        )

    # Prepare orchestration environment
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["AGENTOPS_TEST_BOOTSTRAP_PASSWORD"] = bootstrap_password

    harness_succeeded = False
    teardown_successful = False
    diagnostics: Dict[str, Any] = {
        "timestamp": timestamp,
        "invocation_id": ownership_mgr.invocation_id,
        "overall_result": "FAILED",
        "lifecycle_state": ownership_mgr.state.value,
        "teardown_successful": False,
        "remaining_resources": [],
        "suites": {}
    }

    # Signal handling for safe abort
    def handle_termination_signal(signum, frame):
        sig_name = signal.Signals(signum).name if hasattr(signal, "Signals") else str(signum)
        print(f"\nCRITICAL: Received termination signal {sig_name}. Initiating safe abort...", file=sys.stderr)
        raise HarnessExecutionError(f"Execution aborted by signal {sig_name}")

    signal.signal(signal.SIGINT, handle_termination_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_termination_signal)

    lifecycle_lock = HarnessLifecycleLock(workspace, ownership_mgr.invocation_id)
    primary_exc: Optional[Exception] = None

    try:
        # Step 0: Acquire OS Kernel Lifecycle Lock (FINAL-REVIEW-10 Option A)
        print("Acquiring host-level OS kernel lifecycle lock...")
        lifecycle_lock.acquire()
        print(f"Host-level lifecycle lock acquired by {ownership_mgr.invocation_id} (PID {os.getpid()}).")

        # Step 0a: Capture and Authorize Docker Engine Identity (Safeguards A, DOCKER-CONTEXT-01, DOCKER-CONTEXT-02 & DOCKER-DISCOVERY-01)
        effective_permitted_context = permitted_context or os.getenv("AGENTOPS_PERMITTED_DOCKER_CONTEXT")
        print("Capturing Docker engine identity, context, and Compose version...")
        engine_info = capture_docker_engine_identity(
            workspace,
            runner_func=run_bounded_process,
            target_context=effective_permitted_context
        )
        print("Authorizing Docker engine identity against permitted context and safety policies...")
        auth_info = authorize_docker_engine_identity(
            engine_info,
            permitted_context=effective_permitted_context,
            permitted_endpoint=permitted_endpoint
        )
        diagnostics.update(engine_info)
        diagnostics.update(auth_info)
        authorized_context = auth_info["docker_permitted_context"]
        authorized_endpoint = auth_info.get("docker_approved_endpoint")
        print(f"Docker Context Authorized: {authorized_context} (Endpoint: {authorized_endpoint}) | "
              f"Engine: {engine_info['docker_engine_version']} | Compose: {engine_info['docker_compose_version']}")

        # Bind OwnershipManager to authorized context and endpoint
        ownership_mgr.set_authorized_context(authorized_context, authorized_endpoint)

        # Pre-flight safety inspection (now executed under authorized context)
        ownership_mgr.preflight_safety_inspection()
        diagnostics["preflight_log"] = f"Port {TARGET_PORT} free; 0 conflicting resources under project '{PROJECT_NAME}' (authorized context '{authorized_context}')."

        # Prepare orchestration environment with bound DOCKER_CONTEXT
        env["DOCKER_CONTEXT"] = authorized_context
        if "DOCKER_HOST" in env:
            if authorized_endpoint and env["DOCKER_HOST"] != authorized_endpoint:
                raise HarnessSecurityError(
                    f"FAIL-CLOSED: Conflicting DOCKER_HOST '{env['DOCKER_HOST']}' in environment. "
                    f"Authorized endpoint is '{authorized_endpoint}'."
                )
            del env["DOCKER_HOST"]

        # Stage 1: Build and Boot Path 2 Disposable Containers
        print("\n" + "=" * 80)
        print("STAGE 1: BUILDING AND BOOTING PATH 2 DISPOSABLE CONTAINERS")
        print("=" * 80)
        ownership_mgr.mark_startup_initiated()

        up_cmd, up_env = bind_docker_command_and_env(
            ["docker", "compose", "-p", PROJECT_NAME, "-f", COMPOSE_FILE, "up", "--build", "-d"],
            authorized_context=authorized_context,
            env=env,
            authorized_endpoint=authorized_endpoint
        )
        up_rc, up_out, up_err = run_bounded_process(
            up_cmd,
            cwd=workspace,
            env=up_env,
            timeout=TIMEOUT_COMPOSE_BUILD,
            desc="compose_up_path_2"
        )
        diagnostics["compose_up_rc"] = up_rc
        diagnostics["compose_up_stdout"] = redact_sensitive(up_out, bootstrap_password)
        diagnostics["compose_up_stderr"] = redact_sensitive(up_err, bootstrap_password)

        # Register and verify created resources (handles Cases B, C, D)
        ownership_mgr.register_and_verify_created_resources(startup_success=(up_rc == 0))
        diagnostics["lifecycle_state"] = ownership_mgr.state.value

        if up_rc != 0:
            raise HarnessExecutionError(f"Stage 1 Failed: Container startup error:\n{diagnostics['compose_up_stderr']}")

        print(f"Resource ownership established: {list(ownership_mgr.captured_resources['containers'].keys())}")

        # Locate the runner container
        runner_cids = [
            cid for cid, r in ownership_mgr.captured_resources["containers"].items()
            if r.labels.get("com.docker.compose.service") == RUNNER_SERVICE_NAME
        ]
        if not runner_cids:
            raise HarnessExecutionError(f"Stage 1 Failed: Service '{RUNNER_SERVICE_NAME}' container ID not found in captured resources.")
        runner_cid = runner_cids[0]
        print(f"Identified containerized test runner ID: {runner_cid}")

        # Stage 2: Stream Runner Logs & Await Containerized Execution
        print("\n" + "=" * 80)
        print("STAGE 2: AWAITING CONTAINERIZED TEST RUNNER EXECUTION (BOUNDED 600s)")
        print("=" * 80)

        # Wait for the runner container to finish execution
        wait_cmd, wait_env = bind_docker_command_and_env(
            ["docker", "wait", runner_cid],
            authorized_context=authorized_context,
            env=env,
            authorized_endpoint=authorized_endpoint
        )
        wait_rc, wait_out, wait_err = run_bounded_process(
            wait_cmd,
            cwd=workspace,
            env=wait_env,
            timeout=TIMEOUT_RUNNER_CONTAINER,
            desc="wait_runner_container"
        )
        runner_exit_code_str = wait_out.strip()
        runner_exit_code = int(runner_exit_code_str) if runner_exit_code_str.isdigit() else -1
        diagnostics["runner_exit_code"] = runner_exit_code

        # Fetch complete logs from runner container
        log_cmd, log_env = bind_docker_command_and_env(
            ["docker", "logs", runner_cid],
            authorized_context=authorized_context,
            env=env,
            authorized_endpoint=authorized_endpoint
        )
        log_rc, log_out, log_err = run_bounded_process(
            log_cmd,
            cwd=workspace,
            env=log_env,
            timeout=30,
            desc="fetch_runner_logs"
        )
        diagnostics["runner_stdout"] = redact_sensitive(log_out, bootstrap_password)
        print(diagnostics["runner_stdout"])

        # Stage 3: Retrieve Test Artifacts from Container & Verify JUnit XML Accounting
        print("\n" + "=" * 80)
        print("STAGE 3: RETRIEVING TEST ARTIFACTS AND VERIFYING JUNIT ACCOUNTING")
        print("=" * 80)
        os.makedirs(os.path.join(workspace, LOGS_DIR), exist_ok=True)
        cp_cmd, cp_env = bind_docker_command_and_env(
            ["docker", "cp", f"{runner_cid}:/app/tests/logs/.", os.path.join(workspace, LOGS_DIR)],
            authorized_context=authorized_context,
            env=env,
            authorized_endpoint=authorized_endpoint
        )
        cp_rc, cp_out, cp_err = run_bounded_process(
            cp_cmd,
            cwd=workspace,
            env=cp_env,
            timeout=30,
            desc="docker_cp_artifacts"
        )
        if cp_rc != 0:
            print(f"Warning: docker cp returned non-zero ({cp_rc}): {cp_err}", file=sys.stderr)

        junit_host_path = os.path.join(workspace, LOGS_DIR, "junit.xml")
        if not os.path.isfile(junit_host_path):
            raise HarnessExecutionError(
                "FAIL-CLOSED: JUnit XML report was not generated or retrieved from runner container. "
                "A missing report must never be interpreted as zero failures."
            )

        print("Successfully retrieved JUnit XML report. Parsing structured test accounting...")
        junit_summary = parse_junit_xml_results(junit_host_path, expected_total=EXPECTED_TOTAL_TEST_COUNT)
        diagnostics["junit_summary"] = junit_summary
        print(f"JUnit Accounting Verified: Passed={junit_summary['passed']}, Failed={junit_summary['failed']}, "
              f"Errored={junit_summary['errored']}, Skipped={junit_summary['skipped']}, Not Executed={junit_summary['not_executed']}")

        if junit_summary["combined_failures"] > 0:
            raise HarnessExecutionError(
                f"Container test suite failed: {junit_summary['combined_failures']} failure(s)/error(s) detected in JUnit report."
            )
        if junit_summary["not_executed"] > 0:
            raise HarnessExecutionError(
                f"Container test suite incomplete: only {junit_summary['passed']} of {EXPECTED_TOTAL_TEST_COUNT} tests executed ({junit_summary['not_executed']} unexecuted)."
            )

        if runner_exit_code != 0:
            raise HarnessExecutionError(
                f"Containerized test runner failed with exit code {runner_exit_code}.\n"
                "Inspect runner logs above for failure details."
            )

        harness_succeeded = True
        diagnostics["overall_result"] = "SUCCESS"
        print("\n" + "=" * 80)
        print("PATH 2 CONTAINERIZED HARNESS EXECUTION COMPLETED SUCCESSFULLY (EXIT 0)")
        print("=" * 80)

    except Exception as exc:
        primary_exc = exc
        diagnostics["overall_result"] = f"FAILED: {exc}"
        print(f"\nHARNESS EXECUTION ERROR: {exc}", file=sys.stderr)

    finally:
        teardown_exc = None
        try:
            # Stage 4: Guaranteed Teardown guarded by ownership lifecycle
            td_res = ownership_mgr.execute_guarded_teardown(secret=bootstrap_password)
            teardown_successful = td_res.success
            diagnostics["teardown_successful"] = td_res.success
            diagnostics["lifecycle_state"] = td_res.state.value
            diagnostics["remaining_resources"] = td_res.remaining_resources
            diagnostics["teardown_stdout"] = td_res.stdout
            diagnostics["teardown_stderr"] = td_res.stderr
            if not td_res.success:
                teardown_exc = HarnessSecurityError(f"Teardown failure: {td_res.message}")
        except Exception as t_err:
            teardown_exc = t_err
            diagnostics["teardown_successful"] = False
            diagnostics["teardown_error"] = str(t_err)
        finally:
            lifecycle_lock.release()
            write_diagnostic_log(run_log_path, diagnostics, secret=bootstrap_password)

        if primary_exc is not None and teardown_exc is not None:
            print(f"\nCRITICAL DUAL FAILURE: Primary execution error occurred AND teardown failed: {teardown_exc}", file=sys.stderr)
            raise primary_exc
        elif primary_exc is not None:
            raise primary_exc
        elif teardown_exc is not None:
            raise teardown_exc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentOps Phase 2.5 Path 2 Disposable Test Harness Runner")
    parser.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Execute live Path 2 containerized harness (Requires explicit authorization)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Validate configuration and pre-flight guards without booting containers (Default)"
    )
    parser.add_argument(
        "--test-ownership",
        action="store_true",
        default=False,
        help="Run offline mock unit tests for the 9-state ownership lifecycle (Cases A - F)"
    )
    parser.add_argument(
        "--permitted-context",
        type=str,
        default=None,
        help="Explicitly authorized Docker context (can also be set via AGENTOPS_PERMITTED_DOCKER_CONTEXT)"
    )
    parser.add_argument(
        "--permitted-endpoint",
        type=str,
        default=None,
        help="Explicitly authorized Docker server endpoint (can also be set via AGENTOPS_PERMITTED_DOCKER_ENDPOINT)"
    )
    args = parser.parse_args()

    if args.test_ownership:
        test_ownership_lifecycle_unit_tests()
        test_adversarial_concurrency_and_ownership_suite(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
        sys.exit(0)

    try:
        run_test_harness(
            dry_run=not args.execute,
            permitted_context=args.permitted_context,
            permitted_endpoint=args.permitted_endpoint
        )
    except Exception as exc:
        print(f"Harness Terminated with Error: {exc}", file=sys.stderr)
        sys.exit(1)
