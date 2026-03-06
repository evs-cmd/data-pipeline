"""Transform extracted MASTER sheet data into warehouse-ready structures.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from src.utils.excel_parser import MasterSheetData

logger = logging.getLogger(__name__)


@dataclass
class TransformedSnapshot:
    """Warehouse-ready company snapshot record."""

    entity_name: str
    corporate_sector: str | None
    country: str | None
    currency: str | None

    rating_methodologies: list[str]
    industry_risks_json: list[dict[str, Any]]
    segmentation_criteria: str | None

    accounting_principles: str | None
    business_year_end: str | None

    business_risk_profile: str | None
    blended_industry_risk_profile: str | None
    competitive_positioning: str | None
    market_share: str | None
    diversification: str | None
    operating_profitability: str | None
    sector_specific_factor_1: str | None
    sector_specific_factor_2: str | None
    financial_risk_profile: str | None
    leverage: str | None
    interest_cover: str | None
    cash_flow_cover: str | None
    liquidity_adjustment: str | None

    # File metadata
    source_filename: str
    file_hash: str
    file_size_bytes: int

    # Credit metrics (flattened)
    credit_metrics: list[dict[str, Any]] = field(default_factory=list)


def transform(data: MasterSheetData) -> TransformedSnapshot:
    """Transform a parsed MasterSheetData into a warehouse-ready snapshot."""

    # Build industry risks JSON
    industry_risks_json = [
        {
            "name": risk.name,
            "score": risk.score,
            "weight": risk.weight,
        }
        for risk in data.industry_risks
    ]

    # Flatten credit metrics into individual records
    credit_metrics_flat: list[dict[str, Any]] = []
    for metric_row in data.credit_metrics:
        for year, val_info in metric_row.values.items():
            credit_metrics_flat.append({
                "metric_name": metric_row.metric_name,
                "year": year,
                "value": val_info.get("value") if isinstance(val_info, dict) else None,
                "value_text": val_info.get("value_text") if isinstance(val_info, dict) else str(val_info),
                "is_estimated": val_info.get("is_estimated", False) if isinstance(val_info, dict) else False,
            })

    snapshot = TransformedSnapshot(
        entity_name=data.entity_name or "UNKNOWN",
        corporate_sector=data.corporate_sector,
        country=data.country,
        currency=data.currency,
        rating_methodologies=data.rating_methodologies,
        industry_risks_json=industry_risks_json,
        segmentation_criteria=data.segmentation_criteria,
        accounting_principles=data.accounting_principles,
        business_year_end=data.business_year_end,
        business_risk_profile=data.business_risk_profile,
        blended_industry_risk_profile=data.blended_industry_risk_profile,
        competitive_positioning=data.competitive_positioning,
        market_share=data.market_share,
        diversification=data.diversification,
        operating_profitability=data.operating_profitability,
        sector_specific_factor_1=data.sector_specific_factor_1,
        sector_specific_factor_2=data.sector_specific_factor_2,
        financial_risk_profile=data.financial_risk_profile,
        leverage=data.leverage,
        interest_cover=data.interest_cover,
        cash_flow_cover=data.cash_flow_cover,
        liquidity_adjustment=data.liquidity_adjustment,
        source_filename=data.source_filename,
        file_hash=data.file_hash,
        file_size_bytes=data.file_size_bytes,
        credit_metrics=credit_metrics_flat,
    )

    logger.info(
        "Transformed %s: entity=%s, %d metrics records",
        data.source_filename, snapshot.entity_name, len(credit_metrics_flat),
    )
    return snapshot
