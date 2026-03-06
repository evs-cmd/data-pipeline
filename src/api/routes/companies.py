"""Company endpoints."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from src.api.schemas import (
    CompanyBase,
    CompanyComparison,
    CompanyDetail,
    CompanyHistory,
    CompanyVersion,
    CreditMetricSchema,
)
from src.models.database import (
    Company,
    Country,
    Currency,
    Sector,
    CompanySnapshot,
    get_db,
)

router = APIRouter(prefix="/companies", tags=["Companies"])


def _snapshot_to_detail(snapshot: CompanySnapshot, session: Session) -> CompanyDetail:
    """Convert a FactCompanySnapshot ORM object to a CompanyDetail schema."""
    sector = session.get(Sector, snapshot.sector_id) if snapshot.sector_id else None
    country = session.get(Country, snapshot.country_id) if snapshot.country_id else None
    currency = session.get(Currency, snapshot.currency_id) if snapshot.currency_id else None

    return CompanyDetail(
        company_id=snapshot.company_id,
        entity_name=snapshot.company.entity_name,
        sector=sector.sector_name if sector else None,
        country=country.country_name if country else None,
        currency=currency.currency_code if currency else None,
        version_number=snapshot.version_number,
        effective_from=snapshot.effective_from,
        rating_methodologies=snapshot.rating_methodologies or [],
        industry_risks=snapshot.industry_risks or [],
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


@router.get("/", response_model=list[CompanyBase])
def list_companies(db: Session = Depends(get_db)):
    """List all companies with basic metadata."""
    companies = db.query(Company).order_by(Company.entity_name).all()
    return [CompanyBase(company_id=c.company_id, entity_name=c.entity_name) for c in companies]


@router.get("/compare", response_model=CompanyComparison)
def compare_companies(
    company_ids: str = Query(..., description="Comma-separated company IDs"),
    as_of_date: Optional[datetime] = Query(None, description="Point-in-time date (ISO format)"),
    db: Session = Depends(get_db),
):
    """Compare multiple companies at a specific point in time."""
    ids = [int(x.strip()) for x in company_ids.split(",")]
    results: list[CompanyDetail] = []

    for cid in ids:
        if as_of_date:
            snapshot = (
                db.query(CompanySnapshot)
                .filter(
                    CompanySnapshot.company_id == cid,
                    CompanySnapshot.effective_from <= as_of_date,
                )
                .order_by(CompanySnapshot.effective_from.desc())
                .first()
            )
        else:
            snapshot = (
                db.query(CompanySnapshot)
                .filter_by(company_id=cid, is_latest=True)
                .first()
            )

        if snapshot:
            results.append(_snapshot_to_detail(snapshot, db))

    return CompanyComparison(as_of_date=as_of_date, companies=results)


@router.get("/{company_id}", response_model=CompanyDetail)
def get_company(company_id: int, db: Session = Depends(get_db)):
    """Get company details (latest version)."""
    snapshot = (
        db.query(CompanySnapshot)
        .filter_by(company_id=company_id, is_latest=True)
        .first()
    )
    if not snapshot:
        raise HTTPException(status_code=404, detail="Company not found")
    return _snapshot_to_detail(snapshot, db)


@router.get("/{company_id}/versions", response_model=list[CompanyVersion])
def get_company_versions(company_id: int, db: Session = Depends(get_db)):
    """Get all versions for a company."""
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    snapshots = (
        db.query(CompanySnapshot)
        .filter_by(company_id=company_id)
        .options(joinedload(CompanySnapshot.upload))
        .order_by(CompanySnapshot.version_number)
        .all()
    )

    versions = []
    for s in snapshots:
        versions.append(CompanyVersion(
            snapshot_id=s.snapshot_id,
            version_number=s.version_number,
            is_latest=s.is_latest,
            effective_from=s.effective_from,
            effective_to=s.effective_to,
            source_filename=s.upload.source_filename if s.upload else None,
        ))
    return versions


@router.get("/{company_id}/history", response_model=CompanyHistory)
def get_company_history(company_id: int, db: Session = Depends(get_db)):
    """Get time-series data for a company."""
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    snapshots = (
        db.query(CompanySnapshot)
        .filter_by(company_id=company_id)
        .options(joinedload(CompanySnapshot.upload))
        .options(joinedload(CompanySnapshot.credit_metrics))
        .order_by(CompanySnapshot.version_number)
        .all()
    )

    versions = []
    all_metrics: list[CreditMetricSchema] = []
    for s in snapshots:
        versions.append(CompanyVersion(
            snapshot_id=s.snapshot_id,
            version_number=s.version_number,
            is_latest=s.is_latest,
            effective_from=s.effective_from,
            effective_to=s.effective_to,
            source_filename=s.upload.source_filename if s.upload else None,
        ))

        for m in s.credit_metrics:
            all_metrics.append(CreditMetricSchema(
                metric_name=m.metric_name,
                year=m.year,
                is_estimated=m.is_estimated,
                value=float(m.value) if m.value is not None else None,
                value_text=m.value_text,
            ))

    return CompanyHistory(
        company_id=company.company_id,
        entity_name=company.entity_name,
        versions=versions,
        credit_metrics=all_metrics,
    )
