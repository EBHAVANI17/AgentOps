
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.agent_repository import AgentRepository
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import (
    admin_session,
    create_admin_session_factory,
    create_session_factory,
    set_tenant_context,
    tenant_session,
)
from app.security.key_manager import serialize_public_key_to_pem


@pytest.fixture
def admin_factory():
    engine = create_migrator_engine()
    factory = create_admin_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture
def runtime_factory():
    engine = create_runtime_engine()
    factory = create_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture
def runtime_engine():
    engine = create_runtime_engine()
    yield engine
    engine.dispose()


def test_tenant_isolation_reads(admin_factory, runtime_factory):
    tenant_a = f"tenant-rls-a-{uuid4()}"
    tenant_b = f"tenant-rls-b-{uuid4()}"
    agent_a_id = f"agent-a-{uuid4()}"
    kid_a = f"kid-a-{uuid4()}"

    priv = ed25519.Ed25519PrivateKey.generate()
    pem = serialize_public_key_to_pem(priv.public_key())
    now = datetime.now(timezone.utc)

    # 1. Admin registers agent and credential for Tenant A
    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_a,
            agent_id=agent_a_id,
            issuer="agentops-auth",
            display_name="Tenant A Agent",
            baseline_permissions=["tools:read"],
        )
        repo.register_credential(
            tenant_id=tenant_a,
            agent_id=agent_a_id,
            issuer="agentops-auth",
            kid=kid_a,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=now + timedelta(days=30),
        )

    # 2. Runtime session for Tenant A can read its agent and credential
    with tenant_session(tenant_a, session_factory=runtime_factory) as session:
        repo = AgentRepository(session)
        agent = repo.get_agent(tenant_a, agent_a_id)
        assert agent is not None
        assert agent.agent_id == agent_a_id
        assert agent.tenant_id == tenant_a

        creds = repo.list_agent_credentials(tenant_a, agent_a_id)
        assert len(creds) == 1
        assert creds[0].kid == kid_a

    # 3. Runtime session for Tenant B CANNOT read Tenant A's agent or credential
    with tenant_session(tenant_b, session_factory=runtime_factory) as session:
        repo = AgentRepository(session)
        agent_from_b = repo.get_agent(tenant_a, agent_a_id)
        assert agent_from_b is None

        creds_from_b = repo.list_agent_credentials(tenant_a, agent_a_id)
        assert len(creds_from_b) == 0


def test_no_tenant_context_exposes_no_rows(runtime_engine):
    with runtime_engine.connect() as conn:
        with conn.begin():
            # Without app.tenant_id set, SELECT must return 0 rows
            count_agents = conn.execute(text("SELECT COUNT(*) FROM public.agents")).scalar_one()
            assert count_agents == 0

            count_creds = conn.execute(text("SELECT COUNT(*) FROM public.agent_credentials")).scalar_one()
            assert count_creds == 0


def test_runtime_role_cannot_insert_agents(runtime_engine):
    with runtime_engine.connect() as conn:
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(
                    text("""
                        INSERT INTO public.agents (
                            id, agent_id, tenant_id, issuer, display_name
                        ) VALUES (
                            gen_random_uuid(), 'rogue-agent', 'tenant-x', 'rogue', 'Rogue'
                        )
                    """)
                )


def test_runtime_role_cannot_update_agents(runtime_engine):
    with runtime_engine.connect() as conn:
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(
                    text("""
                        UPDATE public.agents
                        SET display_name = 'Hacked'
                    """)
                )


def test_runtime_role_cannot_delete_agents(runtime_engine):
    with runtime_engine.connect() as conn:
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(text("DELETE FROM public.agents"))


def test_runtime_role_cannot_create_tables(runtime_engine):
    with runtime_engine.connect() as conn:
        with pytest.raises(DBAPIError):
            with conn.begin():
                conn.execute(text("CREATE TABLE public.rogue_table (id int)"))


def test_connection_pool_tenant_context_isolation(admin_factory, runtime_engine):
    tenant_a = f"tenant-pool-a-{uuid4()}"
    agent_id = f"agent-pool-{uuid4()}"

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_a,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Pool Test Agent",
        )

    # Conn 1: Set Tenant A, query agent -> should see 1 row
    with runtime_engine.connect() as conn1:
        with conn1.begin():
            set_tenant_context(conn1, tenant_a)
            count = conn1.execute(
                text("SELECT COUNT(*) FROM public.agents WHERE agent_id = :aid"),
                {"aid": agent_id},
            ).scalar_one()
            assert count == 1

    # Conn 2: Check out from pool without tenant context -> should see 0 rows
    with runtime_engine.connect() as conn2:
        with conn2.begin():
            setting = conn2.execute(text("SELECT current_setting('app.tenant_id', true)")).scalar()
            assert setting is None or setting == ""
            count = conn2.execute(text("SELECT COUNT(*) FROM public.agents")).scalar_one()
            assert count == 0
