"""Load transformed data into the PostgreSQL warehouse.
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from src.models.database import (
    DataQualityReport,
    Company,
    Country,
    Currency,
    Sector,
    Upload,
    CompanySnapshot,
    CreditMetrics,
    PipelineState,
)
from src.utils.transformer import TransformedSnapshot
from src.utils.validators import ValidationResult

logger = logging.getLogger(__name__)


def _get_or_create_company(session: Session, entity_name: str) -> Company:
    obj = session.query(Company).filter_by(entity_name=entity_name).first()
    if not obj:
        obj = Company(entity_name=entity_name)
        session.add(obj)
        session.flush()
    return obj


def _get_or_create_sector(session: Session, sector_name: str) -> Sector:
    obj = session.query(Sector).filter_by(sector_name=sector_name).first()
    if not obj:
        obj = Sector(sector_name=sector_name)
        session.add(obj)
        session.flush()
    return obj


def _get_or_create_country(session: Session, country_name: str) -> Country:
    obj = session.query(Country).filter_by(country_name=country_name).first()
    if not obj:
        obj = Country(country_name=country_name)
        session.add(obj)
        session.flush()
    return obj


def _get_or_create_currency(session: Session, currency_code: str) -> Currency:
    obj = session.query(Currency).filter_by(currency_code=currency_code).first()
    if not obj:
        obj = Currency(currency_code=currency_code)
        session.add(obj)
        session.flush()
    return obj


def is_already_processed(session: Session, file_hash: str) -> bool:
    """Check if a file with this hash has already been successfully processed."""
    return (
        session.query(Upload)
        .filter_by(file_hash=file_hash, status="completed")
        .first()
        is not None
    )


def load_snapshot(session: Session, snapshot: TransformedSnapshot, now: datetime | None = None) -> int:
    """Load a transformed snapshot into the warehouse. Returns the snapshot_id."""
    now = now or datetime.utcnow()

    # Idempotency: skip if already loaded
    if is_already_processed(session, snapshot.file_hash):
        logger.info("File %s already processed (hash=%s), skipping", snapshot.source_filename, snapshot.file_hash[:12])
        existing = (
            session.query(Upload)
            .filter_by(file_hash=snapshot.file_hash, status="completed")
            .first()
        )
        return existing.upload_id

    # 1. Create upload record
    upload = Upload(
        source_filename=snapshot.source_filename,
        file_hash=snapshot.file_hash,
        upload_timestamp=now,
        file_size_bytes=snapshot.file_size_bytes,
        status="processing",
    )
    session.add(upload)
    session.flush()

    # 2. Upsert dimensions
    company = _get_or_create_company(session, snapshot.entity_name)
    sector = _get_or_create_sector(session, snapshot.corporate_sector) if snapshot.corporate_sector else None
    country = _get_or_create_country(session, snapshot.country) if snapshot.country else None
    currency = _get_or_create_currency(session, snapshot.currency) if snapshot.currency else None

    # 3. Version management: find current latest version for this company
    current_latest = (
        session.query(CompanySnapshot)
        .filter_by(company_id=company.company_id, is_latest=True)
        .first()
    )
    new_version = (current_latest.version_number + 1) if current_latest else 1

    if current_latest:
        current_latest.is_latest = False
        current_latest.effective_to = now

    # 4. Insert fact snapshot
    fact = CompanySnapshot(
        company_id=company.company_id,
        upload_id=upload.upload_id,
        sector_id=sector.sector_id if sector else None,
        country_id=country.country_id if country else None,
        currency_id=currency.currency_id if currency else None,
        version_number=new_version,
        is_latest=True,
        effective_from=now,
        rating_methodologies=snapshot.rating_methodologies or [],
        industry_risks=snapshot.industry_risks_json,
        segmentation_criteria=snapshot.segmentation_criteria,
        accounting_principles=snapshot.accounting_principles,
        business_year_end=snapshot.business_year_end,
        business_risk_profile=snapshot.business_risk_profile,
        blended_industry_risk_profile=snapshot.blended_industry_risk_profile,
        competitive_positioning=snapshot.competitive_positioning,
        market_share=snapshot.market_share,
        diversification=snapshot.diversification,
        operating_profitability=snapshot.operating_profitability,
        sector_specific_factor_1=snapshot.sector_specific_factor_1,
        sector_specific_factor_2=snapshot.sector_specific_factor_2,
        financial_risk_profile=snapshot.financial_risk_profile,
        leverage=snapshot.leverage,
        interest_cover=snapshot.interest_cover,
        cash_flow_cover=snapshot.cash_flow_cover,
        liquidity_adjustment=snapshot.liquidity_adjustment,
    )
    session.add(fact)
    session.flush()

    # 5. Insert credit metrics
    metrics_count = 0
    for m in snapshot.credit_metrics:
        metric = CreditMetrics(
            snapshot_id=fact.snapshot_id,
            metric_name=m["metric_name"],
            year=m["year"],
            is_estimated=m.get("is_estimated", False),
            value=m.get("value"),
            value_text=m.get("value_text"),
        )
        session.add(metric)
        metrics_count += 1

    # 6. Update upload status
    upload.status = "completed"
    upload.processed_at = now
    upload.records_extracted = 1 + metrics_count  # 1 snapshot + N metrics

    session.flush()
    logger.info(
        "Loaded snapshot for %s: version=%d, snapshot_id=%d, metrics=%d",
        snapshot.entity_name, new_version, fact.snapshot_id, metrics_count,
    )
    return fact.snapshot_id


def save_validation_results(
    session: Session,
    validation: ValidationResult,
    upload_id: int | None,
    run_id: str,
) -> None:
    """Persist validation issues to the data_quality_report table."""
    for issue in validation.issues:
        report = DataQualityReport(
            upload_id=upload_id,
            run_id=run_id,
            check_name=issue.check_name,
            severity=issue.severity,
            field_name=issue.field_name,
            message=issue.message,
        )
        session.add(report)
    session.flush()


def save_pipeline_state(
    session: Session,
    run_id: str,
    filename: str,
    file_hash: str,
    status: str,
    error_message: str | None = None,
    metrics: dict | None = None,
) -> None:
    """Record pipeline execution state."""
    state = PipelineState(
        run_id=run_id,
        filename=filename,
        file_hash=file_hash,
        status=status,
        error_message=error_message,
        metrics=metrics,
    )
    if status in ("completed", "failed"):
        state.completed_at = datetime.utcnow()
    session.add(state)
    session.flush()
