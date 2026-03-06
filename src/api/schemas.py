"""Pydantic models for API request/response validation."""

from datetime import datetime
from typing import Any, Union

from pydantic import BaseModel


class IndustryRiskSchema(BaseModel):
    name: str
    score: Union[str, None] = None
    weight: Union[float, str, None] = None


class CreditMetricSchema(BaseModel):
    metric_name: str
    year: int
    is_estimated: bool
    value: Union[float, str, None] = None
    value_text: Union[str, None] = None


class CompanyBase(BaseModel):
    company_id: int
    entity_name: str


class CompanyDetail(CompanyBase):
    sector: Union[str, None] = None
    country: Union[str, None] = None
    currency: Union[str, None] = None
    version_number: int
    effective_from: datetime
    rating_methodologies: list[str] = []
    industry_risks: list[IndustryRiskSchema] = []
    segmentation_criteria: Union[str, None] = None
    accounting_principles: Union[str, None] = None
    business_year_end: Union[str, None] = None
    business_risk_profile: Union[str, None] = None
    blended_industry_risk_profile: Union[str, None] = None
    competitive_positioning: Union[str, None] = None
    market_share: Union[str, None] = None
    diversification: Union[str, None] = None
    operating_profitability: Union[str, None] = None
    sector_specific_factor_1: Union[str, None] = None
    sector_specific_factor_2: Union[str, None] = None
    financial_risk_profile: Union[str, None] = None
    leverage: Union[str, None] = None
    interest_cover: Union[str, None] = None
    cash_flow_cover: Union[str, None] = None
    liquidity_adjustment: Union[str, None] = None

    model_config = {"from_attributes": True}


class CompanyVersion(BaseModel):
    snapshot_id: int
    version_number: int
    is_latest: bool
    effective_from: datetime
    effective_to: Union[datetime, None] = None
    source_filename: Union[str, None] = None


class CompanyHistory(BaseModel):
    company_id: int
    entity_name: str
    versions: list[CompanyVersion] = []
    credit_metrics: list[CreditMetricSchema] = []


class CompanyComparison(BaseModel):
    as_of_date: Union[datetime, None] = None
    companies: list[CompanyDetail] = []


class SnapshotSummary(BaseModel):
    snapshot_id: int
    company_id: int
    entity_name: str
    sector: Union[str, None] = None
    country: Union[str, None] = None
    currency: Union[str, None] = None
    version_number: int
    is_latest: bool
    effective_from: datetime

    model_config = {"from_attributes": True}


class SnapshotDetail(CompanyDetail):
    snapshot_id: int
    credit_metrics: list[CreditMetricSchema] = []


class UploadSummary(BaseModel):
    upload_id: int
    source_filename: str
    file_hash: Union[str, None] = None
    upload_timestamp: Union[datetime, None] = None
    processed_at: Union[datetime, None] = None
    status: Union[str, None] = None
    records_extracted: int = 0
    validation_errors: int = 0

    model_config = {"from_attributes": True}


class QualityIssue(BaseModel):
    severity: str
    check_name: str
    field_name: Union[str, None] = None
    message: Union[str, None] = None

    model_config = {"from_attributes": True}


class UploadDetail(UploadSummary):
    file_size_bytes: int | None = None
    quality_issues: list[QualityIssue] = []


class UploadStats(BaseModel):
    total_uploads: int
    completed: int
    failed: int
    total_records: int
    total_validation_errors: int


class PipelineRunSummary(BaseModel):
    run_id: str
    files: list[dict[str, Any]] = []

    model_config = {"from_attributes": True}
