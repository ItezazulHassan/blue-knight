import enum

from sqlalchemy import (
    BigInteger,
    Column,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Text,
    TIMESTAMP,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class EditSource(str, enum.Enum):
    human = "human"
    ai_rewrite = "ai_rewrite"
    revert = "revert"


class SharePermission(str, enum.Enum):
    view = "view"
    edit = "edit"


class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True)
    org_id = Column(BigInteger, nullable=False)
    email = Column(Text, unique=True, nullable=False)


class MarketResearchReport(Base):
    __tablename__ = "market_research_reports"

    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    company_name = Column(Text)
    company_url = Column(Text)
    sections = Column(JSONB, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    report_sections = relationship("ReportSection", back_populates="report", cascade="all, delete-orphan")
    shares = relationship("ReportShare", back_populates="report", cascade="all, delete-orphan")


class ReportSection(Base):
    __tablename__ = "report_sections"

    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger, ForeignKey("market_research_reports.id", ondelete="CASCADE"), nullable=False)
    section_key = Column(Text, nullable=False)
    content = Column(JSONB, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    updated_at = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    updated_by_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)

    report = relationship("MarketResearchReport", back_populates="report_sections")

    __table_args__ = (
        Index("report_sections_report_id_section_key_key", "report_id", "section_key", unique=True),
    )


class ReportSectionEdit(Base):
    __tablename__ = "report_section_edits"

    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger, ForeignKey("market_research_reports.id", ondelete="CASCADE"), nullable=False)
    section_key = Column(Text, nullable=False)
    version_before = Column(Integer, nullable=False)
    version_after = Column(Integer, nullable=False)
    content_before = Column(JSONB, nullable=False)
    content_after = Column(JSONB, nullable=False)
    editor_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    source = Column(Enum(EditSource, name="edit_source"), nullable=False)
    ts = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        Index("report_section_edits_history_idx", "report_id", "section_key", ts.desc()),
    )


class ReportShare(Base):
    __tablename__ = "report_shares"

    id = Column(BigInteger, primary_key=True)
    report_id = Column(BigInteger, ForeignKey("market_research_reports.id", ondelete="CASCADE"), nullable=False)
    target_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    permission = Column(Enum(SharePermission, name="share_permission"), nullable=False)
    granted_by_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())
    revoked_at = Column(TIMESTAMP(timezone=True), nullable=True)

    report = relationship("MarketResearchReport", back_populates="shares")
