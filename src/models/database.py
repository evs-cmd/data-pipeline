from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    create_engine,
)

from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from src.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "company"

    company_id = Column(Integer, primary_key=True)
    entity_name = Column(String(255), nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.now)

    snapshots = relationship("CompanySnapshot", back_populates="company")


class Sector(Base):
    __tablename__ = "sector"

    sector_id = Column(Integer, primary_key=True)
    sector_name = Column(String(255), nullable=False, unique=True)


class Country(Base):
    __tablename__ = "country"

    country_id = Column(Integer, primary_key=True)
    country_name = Column(String(255), nullable=False, unique=True)


class Currency(Base):
    __tablename__ = "currency"

    currency_id = Column(Integer, primary_key=True)
    currency_code = Column(String(10), nullable=False, unique=True)


class Upload(Base):
    __tablename__ = "upload"

    upload_id = Column(Integer, primary_key=True)
    source_filename = Column(String(255), nullable=False)
    file_hash = Column(String(64))
    upload_timestamp = Column(DateTime, default=datetime.now)
    processed_at = Column(DateTime)
    status = Column(String(50), default="pending")
    records_extracted = Column(Integer, default=0)
    validation_errors = Column(Integer, default=0)
    file_size_bytes = Column(Integer)

    snapshots = relationship("CompanySnapshot", back_populates="upload")
    quality_reports = relationship("DataQualityReport", back_populates="upload")


class CompanySnapshot(Base):
    __tablename__ = "company_snapshot"

    snapshot_id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("company.company_id"), nullable=False)
    upload_id = Column(Integer, ForeignKey("upload.upload_id"), nullable=False)
    sector_id = Column(Integer, ForeignKey("sector.sector_id"))
    country_id = Column(Integer, ForeignKey("country.country_id"))
    currency_id = Column(Integer, ForeignKey("currency.currency_id"))

    version_number = Column(Integer, nullable=False)
    is_latest = Column(Boolean, default=True)
    effective_from = Column(DateTime, nullable=False)
    effective_to = Column(DateTime)

    rating_methodologies = Column(ARRAY(Text))
    industry_risks = Column(JSONB)
    segmentation_criteria = Column(String(255))

    accounting_principles = Column(String(50))
    business_year_end = Column(String(20))

    business_risk_profile = Column(String(10))
    blended_industry_risk_profile = Column(String(10))
    competitive_positioning = Column(String(10))
    market_share = Column(String(10))
    diversification = Column(String(10))
    operating_profitability = Column(String(10))
    sector_specific_factor_1 = Column(String(10))
    sector_specific_factor_2 = Column(String(10))
    financial_risk_profile = Column(String(10))
    leverage = Column(String(10))
    interest_cover = Column(String(10))
    cash_flow_cover = Column(String(10))
    liquidity_adjustment = Column(String(20))

    created_at = Column(DateTime, default=datetime.utcnow)

    company = relationship("Company", back_populates="snapshots")
    upload = relationship("Upload", back_populates="snapshots")
    sector = relationship("Sector")
    country = relationship("Country")
    currency = relationship("Currency")
    credit_metrics = relationship("CreditMetrics", back_populates="snapshot")


class CreditMetrics(Base):
    __tablename__ = "credit_metrics"

    metric_id = Column(Integer, primary_key=True)
    snapshot_id = Column(Integer, ForeignKey("company_snapshot.snapshot_id"), nullable=False)
    metric_name = Column(String(255), nullable=False)
    year = Column(Integer, nullable=False)
    is_estimated = Column(Boolean, default=False)
    value = Column(Numeric(20, 10))
    value_text = Column(String(50))
    created_at = Column(DateTime, default=datetime.now)

    snapshot = relationship("CompanySnapshot", back_populates="credit_metrics")


class PipelineState(Base):
    __tablename__ = "pipeline_state"

    state_id = Column(Integer, primary_key=True)
    run_id = Column(String(255), nullable=False)
    filename = Column(String(255), nullable=False)
    file_hash = Column(String(64))
    status = Column(String(50), nullable=False)
    started_at = Column(DateTime, default=datetime.now)
    completed_at = Column(DateTime)
    error_message = Column(Text)
    metrics = Column(JSONB)


class DataQualityReport(Base):
    __tablename__ = "data_quality_report"

    report_id = Column(Integer, primary_key=True)
    upload_id = Column(Integer, ForeignKey("upload.upload_id"))
    run_id = Column(String(255))
    check_name = Column(String(255), nullable=False)
    severity = Column(String(20), nullable=False)
    field_name = Column(String(255))
    message = Column(Text)
    created_at = Column(DateTime, default=datetime.now)

    upload = relationship("Upload", back_populates="quality_reports")


_engine = None
_SessionLocal = None


def _get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    return _engine


def _get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=_get_engine(), autoflush=False, autocommit=False)
    return _SessionLocal


def get_db() -> Session:
    SessionLocal = _get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
