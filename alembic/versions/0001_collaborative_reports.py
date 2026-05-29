"""collaborative reports

Revision ID: 0001
Revises:
Create Date: 2026-05-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, ENUM as PgEnum
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Pre-built enum objects with create_type=False so op.create_table won't emit CREATE TYPE
_edit_source = PgEnum("human", "ai_rewrite", "revert", name="edit_source", create_type=False)
_share_permission = PgEnum("view", "edit", name="share_permission", create_type=False)


def upgrade() -> None:
    conn = op.get_bind()

    # Ensure base tables exist (pre-existing schema, managed outside Alembic)
    conn.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS users (
            id      BIGSERIAL PRIMARY KEY,
            org_id  BIGINT NOT NULL,
            email   TEXT UNIQUE NOT NULL
        )
    """))
    conn.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS market_research_reports (
            id           BIGSERIAL PRIMARY KEY,
            user_id      BIGINT NOT NULL,
            company_name TEXT,
            company_url  TEXT,
            sections     JSONB NOT NULL,
            created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """))

    # Enum types (idempotent via exception handler)
    conn.execute(sa.text("""
        DO $$ BEGIN
            CREATE TYPE edit_source AS ENUM ('human', 'ai_rewrite', 'revert');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
    """))
    conn.execute(sa.text("""
        DO $$ BEGIN
            CREATE TYPE share_permission AS ENUM ('view', 'edit');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
    """))

    # report_sections
    op.create_table(
        "report_sections",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("report_id", sa.BigInteger, sa.ForeignKey("market_research_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_key", sa.Text, nullable=False),
        sa.Column("content", JSONB, nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by_user_id", sa.BigInteger, sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint("report_id", "section_key", name="report_sections_report_id_section_key_key"),
    )

    # report_section_edits  (use pre-built enum object so no CREATE TYPE is emitted)
    op.create_table(
        "report_section_edits",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("report_id", sa.BigInteger, sa.ForeignKey("market_research_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_key", sa.Text, nullable=False),
        sa.Column("version_before", sa.Integer, nullable=False),
        sa.Column("version_after", sa.Integer, nullable=False),
        sa.Column("content_before", JSONB, nullable=False),
        sa.Column("content_after", JSONB, nullable=False),
        sa.Column("editor_user_id", sa.BigInteger, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("source", _edit_source, nullable=False),
        sa.Column("ts", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index(
        "report_section_edits_history_idx",
        "report_section_edits",
        ["report_id", "section_key", sa.text("ts DESC")],
    )

    # report_shares
    op.create_table(
        "report_shares",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("report_id", sa.BigInteger, sa.ForeignKey("market_research_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_user_id", sa.BigInteger, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("permission", _share_permission, nullable=False),
        sa.Column("granted_by_user_id", sa.BigInteger, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("revoked_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    # Partial unique index: one active share per (report, user)
    conn.execute(sa.text("""
        CREATE UNIQUE INDEX report_shares_active_uniq
        ON report_shares (report_id, target_user_id)
        WHERE revoked_at IS NULL
    """))

    # Data migration: backfill report_sections from market_research_reports.sections JSONB
    conn.execute(sa.text("""
        INSERT INTO report_sections (report_id, section_key, content, version, updated_at, updated_by_user_id)
        SELECT
            r.id,
            kv.key,
            kv.value,
            1,
            r.created_at,
            r.user_id
        FROM market_research_reports r
        CROSS JOIN LATERAL jsonb_each(r.sections) AS kv(key, value)
        WHERE r.sections IS NOT NULL AND r.sections != '{}'::jsonb
        ON CONFLICT DO NOTHING
    """))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("DROP INDEX IF EXISTS report_shares_active_uniq"))
    op.drop_table("report_shares")
    op.drop_index("report_section_edits_history_idx", table_name="report_section_edits")
    op.drop_table("report_section_edits")
    op.drop_table("report_sections")
    conn.execute(sa.text("DROP TYPE IF EXISTS share_permission"))
    conn.execute(sa.text("DROP TYPE IF EXISTS edit_source"))
