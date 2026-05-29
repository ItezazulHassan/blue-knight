"""Idempotent seed script. Run: python -m scripts.seed"""
import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.config import settings

USERS = [
    {"id": 1, "org_id": 1, "email": "alice@org1.com"},
    {"id": 2, "org_id": 1, "email": "bob@org1.com"},
    {"id": 3, "org_id": 1, "email": "carol@org1.com"},
    {"id": 4, "org_id": 2, "email": "dave@org2.com"},
    {"id": 5, "org_id": 2, "email": "eve@org2.com"},
    {"id": 6, "org_id": 2, "email": "frank@org2.com"},
]

REPORT = {
    "id": 1,
    "user_id": 1,
    "company_name": "Acme Corp",
    "company_url": "https://acme.example.com",
    "sections": {
        "executive_summary": {"text": "This market shows strong growth potential over the next five years."},
        "market_size": {"value": "$4.2B", "year": 2024},
        "key_trends": {"items": ["AI adoption", "Regulatory scrutiny", "Supply chain resilience"]},
    },
}


async def seed() -> None:
    engine = create_async_engine(settings.DATABASE_URL)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Users
        for u in USERS:
            await session.execute(
                text(
                    "INSERT INTO users (id, org_id, email) VALUES (:id, :org_id, :email) "
                    "ON CONFLICT DO NOTHING"
                ),
                u,
            )

        # Reset sequence to avoid PK conflicts on future inserts
        await session.execute(text("SELECT setval('users_id_seq', (SELECT MAX(id) FROM users))"))

        # Report
        await session.execute(
            text(
                "INSERT INTO market_research_reports (id, user_id, company_name, company_url, sections) "
                "VALUES (:id, :user_id, :company_name, :company_url, CAST(:sections AS jsonb)) "
                "ON CONFLICT DO NOTHING"
            ),
            {
                "id": REPORT["id"],
                "user_id": REPORT["user_id"],
                "company_name": REPORT["company_name"],
                "company_url": REPORT["company_url"],
                "sections": json.dumps(REPORT["sections"]),
            },
        )
        await session.execute(
            text("SELECT setval('market_research_reports_id_seq', (SELECT MAX(id) FROM market_research_reports))")
        )

        # Backfill report_sections (migration handles this, but seed makes it explicit too)
        await session.execute(
            text("""
                INSERT INTO report_sections (report_id, section_key, content, version, updated_at, updated_by_user_id)
                SELECT r.id, kv.key, kv.value, 1, r.created_at, r.user_id
                FROM market_research_reports r
                CROSS JOIN LATERAL jsonb_each(r.sections) AS kv(key, value)
                WHERE r.sections IS NOT NULL AND r.sections != '{}'::jsonb
                ON CONFLICT DO NOTHING
            """)
        )

        await session.commit()

    await engine.dispose()
    print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(seed())
