"""Snapshot endpoints."""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.api.schemas import CreditMetricSchema, SnapshotDetail, SnapshotSummary
from src.models.database import (
    Company,
    Country,
    Currency,
    Sector,
    CompanySnapshot,
    CreditMetrics,
    get_db,
)

router = APIRouter(prefix="/snapshots", tags=["Snapshots"])


def _build_summary(s: CompanySnapshot, db: Session) -> SnapshotSummary:
    company = db.get(Company, s.company_id)
    sector = db.get(Sector, s.sector_id) if s.sector_id else None
    country = db.get(Country, s.country_id) if s.country_id else None
    currency = db.get(Currency, s.currency_id) if s.currency_id else None
    return SnapshotSummary(
        snapshot_id=s.snapshot_id,
        company_id=s.company_id,
        entity_name=company.entity_name if company else "Unknown",
        sector=sector.sector_name if sector else None,
        country=country.country_name if country else None,
        currency=currency.currency_code if currency else None,
        version_number=s.version_number,
        is_latest=s.is_latest,
        effective_from=s.effective_from,
    )


@router.get("/", response_model=list[SnapshotSummary])
def list_snapshots(
    company_id: Optional[int] = None,
    from_date: Optional[datetime] = None,
    to_date: Optional[datetime] = None,
    sector: Optional[str] = None,
    country: Optional[str] = None,
    currency: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all company snapshots with optional filters."""
    q = db.query(CompanySnapshot)

    if company_id is not None:
        q = q.filter(CompanySnapshot.company_id == company_id)
    if from_date:
        q = q.filter(CompanySnapshot.effective_from >= from_date)
    if to_date:
        q = q.filter(CompanySnapshot.effective_from <= to_date)
    if sector:
        sector_obj = db.query(Sector).filter(Sector.sector_name.ilike(f"%{sector}%")).first()
        if sector_obj:
            q = q.filter(CompanySnapshot.sector_id == sector_obj.sector_id)
        else:
            return []
    if country:
        country_obj = db.query(Country).filter(Country.country_name.ilike(f"%{country}%")).first()
        if country_obj:
            q = q.filter(CompanySnapshot.country_id == country_obj.country_id)
        else:
            return []
    if currency:
        currency_obj = db.query(Currency).filter_by(currency_code=currency.upper()).first()
        if currency_obj:
            q = q.filter(CompanySnapshot.currency_id == currency_obj.currency_id)
        else:
            return []

    snapshots = q.order_by(CompanySnapshot.effective_from.desc()).all()
    return [_build_summary(s, db) for s in snapshots]


@router.get("/latest", response_model=list[SnapshotSummary])
def get_latest_snapshots(db: Session = Depends(get_db)):
    """Get the latest snapshot for each company."""
    snapshots = (
        db.query(CompanySnapshot)
        .filter_by(is_latest=True)
        .order_by(CompanySnapshot.company_id)
        .all()
    )
    return [_build_summary(s, db) for s in snapshots]


@router.get("/{snapshot_id}", response_model=SnapshotDetail)
def get_snapshot(snapshot_id: int, db: Session = Depends(get_db)):
    """Get full snapshot details including credit metrics."""
    s = db.get(CompanySnapshot, snapshot_id)
    if not s:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    company = db.get(Company, s.company_id)
    sector = db.get(Sector, s.sector_id) if s.sector_id else None
    country = db.get(Country, s.country_id) if s.country_id else None
    currency = db.get(Currency, s.currency_id) if s.currency_id else None

    metrics = (
        db.query(CreditMetrics)
        .filter_by(snapshot_id=snapshot_id)
        .order_by(CreditMetrics.metric_name, CreditMetrics.year)
        .all()
    )

    return SnapshotDetail(
        snapshot_id=s.snapshot_id,
        company_id=s.company_id,
        entity_name=company.entity_name if company else "Unknown",
        sector=sector.sector_name if sector else None,
        country=country.country_name if country else None,
        currency=currency.currency_code if currency else None,
        version_number=s.version_number,
        effective_from=s.effective_from,
        rating_methodologies=s.rating_methodologies or [],
        industry_risks=s.industry_risks or [],
        segmentation_criteria=s.segmentation_criteria,
        accounting_principles=s.accounting_principles,
        business_year_end=s.business_year_end,
        business_risk_profile=s.business_risk_profile,
        blended_industry_risk_profile=s.blended_industry_risk_profile,
        competitive_positioning=s.competitive_positioning,
        market_share=s.market_share,
        diversification=s.diversification,
        operating_profitability=s.operating_profitability,
        sector_specific_factor_1=s.sector_specific_factor_1,
        sector_specific_factor_2=s.sector_specific_factor_2,
        financial_risk_profile=s.financial_risk_profile,
        leverage=s.leverage,
        interest_cover=s.interest_cover,
        cash_flow_cover=s.cash_flow_cover,
        liquidity_adjustment=s.liquidity_adjustment,
        credit_metrics=[
            CreditMetricSchema(
                metric_name=m.metric_name,
                year=m.year,
                is_estimated=m.is_estimated,
                value=float(m.value) if m.value is not None else None,
                value_text=m.value_text,
            )
            for m in metrics
        ],
    )
