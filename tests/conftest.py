import json
import os
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from jose import jwt
from sqlalchemy import text
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import settings
from app.main import app
from app.dependencies import get_db

test_engine = create_async_engine(settings.TEST_DATABASE_URL, echo=False, poolclass=NullPool)
TestAsyncSessionLocal = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


# ---------------------------------------------------------------------------
# Auth helper
# ---------------------------------------------------------------------------
def make_token(user_id: int, org_id: int) -> str:
    return jwt.encode({"user_id": user_id, "org_id": org_id}, settings.JWT_SECRET, algorithm="HS256")


# ---------------------------------------------------------------------------
# Session-scoped: migrate + seed once
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_test_db():
    import subprocess
    import sys

    env = {**os.environ, "DATABASE_URL": settings.TEST_DATABASE_URL}
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "base"], check=True, env=env, capture_output=True)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env, capture_output=True)

    async with test_engine.begin() as conn:
        users = [
            {"id": 1, "org_id": 1, "email": "alice@org1.com"},
            {"id": 2, "org_id": 1, "email": "bob@org1.com"},
            {"id": 3, "org_id": 1, "email": "carol@org1.com"},
            {"id": 4, "org_id": 2, "email": "dave@org2.com"},
            {"id": 5, "org_id": 2, "email": "eve@org2.com"},
            {"id": 6, "org_id": 2, "email": "frank@org2.com"},
        ]
        for u in users:
            await conn.execute(
                text("INSERT INTO users (id, org_id, email) VALUES (:id, :org_id, :email) ON CONFLICT DO NOTHING"),
                u,
            )
        await conn.execute(text("SELECT setval('users_id_seq', (SELECT MAX(id) FROM users))"))

        sections_json = json.dumps({
            "executive_summary": {"text": "Strong growth potential."},
            "market_size": {"value": "$4.2B", "year": 2024},
            "key_trends": {"items": ["AI adoption", "Regulatory scrutiny"]},
        })
        await conn.execute(
            text(
                "INSERT INTO market_research_reports (id, user_id, company_name, company_url, sections) "
                "VALUES (:id, :user_id, :company_name, :company_url, CAST(:sections AS jsonb)) "
                "ON CONFLICT DO NOTHING"
            ),
            {"id": 1, "user_id": 1, "company_name": "Acme Corp", "company_url": "https://acme.example.com", "sections": sections_json},
        )
        await conn.execute(
            text("SELECT setval('market_research_reports_id_seq', (SELECT MAX(id) FROM market_research_reports))")
        )
        await conn.execute(text("""
            INSERT INTO report_sections (report_id, section_key, content, version, updated_at, updated_by_user_id)
            SELECT r.id, kv.key, kv.value, 1, r.created_at, r.user_id
            FROM market_research_reports r
            CROSS JOIN LATERAL jsonb_each(r.sections) AS kv(key, value)
            WHERE r.sections IS NOT NULL
            ON CONFLICT DO NOTHING
        """))

    yield

    await test_engine.dispose()


# ---------------------------------------------------------------------------
# Per-test isolation: wrap in a transaction, patch commit → flush, rollback after
# ---------------------------------------------------------------------------
@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with TestAsyncSessionLocal() as session:
        # Patch commit → flush so route handlers' commits don't leave permanent data
        session.commit = session.flush  # type: ignore[method-assign]
        try:
            yield session
        finally:
            await session.rollback()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Token fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def owner_token() -> str:
    return make_token(user_id=1, org_id=1)


@pytest.fixture
def other_org_token() -> str:
    return make_token(user_id=4, org_id=2)


@pytest.fixture
def no_access_token() -> str:
    return make_token(user_id=2, org_id=1)
