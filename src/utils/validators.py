"""Validation framework for extracted MASTER sheet data.

Checks:
  - Required fields present
  - Data type correctness
  - Numeric ranges (weights sum to ~1.0, scores in valid set)
  - Flags missing or suspicious values
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from src.utils.excel_parser import MasterSheetData

logger = logging.getLogger(__name__)

VALID_RATING_SCORES = {
    "AAA", "AA+", "AA", "AA-",
    "A+", "A", "A-",
    "BBB+", "BBB", "BBB-",
    "BB+", "BB", "BB-",
    "B+", "B", "B-",
    "CCC+", "CCC", "CCC-",
    "CC", "C", "D",
}

REQUIRED_FIELDS = [
    "entity_name",
    "corporate_sector",
    "currency",
    "country",
    "accounting_principles",
    "business_year_end",
]

RATING_FIELDS = [
    "business_risk_profile",
    "blended_industry_risk_profile",
    "competitive_positioning",
    "market_share",
    "diversification",
    "operating_profitability",
    "financial_risk_profile",
    "leverage",
    "interest_cover",
    "cash_flow_cover",
]


@dataclass
class ValidationIssue:
    severity: str  # ERROR, WARNING, INFO
    check_name: str
    field_name: str | None
    message: str


@dataclass
class ValidationResult:
    filename: str
    is_valid: bool = True
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "ERROR")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == "WARNING")

    def add(self, severity: str, check_name: str, field_name: str | None, message: str) -> None:
        self.issues.append(ValidationIssue(severity, check_name, field_name, message))
        if severity == "ERROR":
            self.is_valid = False


def validate(data: MasterSheetData) -> ValidationResult:
    """Run all validation checks on extracted data."""
    result = ValidationResult(filename=data.source_filename)

    _check_required_fields(data, result)
    _check_rating_scores(data, result)
    _check_industry_weights(data, result)
    _check_rating_methodologies(data, result)
    _check_credit_metrics(data, result)
    _check_liquidity_adjustment(data, result)

    logger.info(
        "Validation for %s: valid=%s, errors=%d, warnings=%d",
        data.source_filename, result.is_valid, result.error_count, result.warning_count,
    )
    return result


def _check_required_fields(data: MasterSheetData, result: ValidationResult) -> None:
    for field_name in REQUIRED_FIELDS:
        value = getattr(data, field_name, None)
        if not value:
            result.add("ERROR", "required_field", field_name, f"Required field '{field_name}' is missing")


def _check_rating_scores(data: MasterSheetData, result: ValidationResult) -> None:
    for field_name in RATING_FIELDS:
        value = getattr(data, field_name, None)
        if value and value not in VALID_RATING_SCORES:
            result.add(
                "WARNING", "invalid_rating_score", field_name,
                f"Rating score '{value}' is not in the standard set",
            )

    for risk in data.industry_risks:
        if risk.score and risk.score not in VALID_RATING_SCORES:
            result.add(
                "WARNING", "invalid_rating_score", "industry_risk_score",
                f"Industry risk score '{risk.score}' for '{risk.name}' is not standard",
            )


def _check_industry_weights(data: MasterSheetData, result: ValidationResult) -> None:
    if not data.industry_risks:
        result.add("WARNING", "missing_industry_risk", "industry_risks", "No industry risks found")
        return

    weights = [r.weight for r in data.industry_risks if r.weight is not None]
    if not weights:
        result.add("WARNING", "missing_weights", "industry_weight", "No industry weights found")
        return

    total = sum(weights)
    if abs(total - 1.0) > 0.01:
        result.add(
            "ERROR", "weight_sum", "industry_weight",
            f"Industry weights sum to {total:.4f}, expected 1.0",
        )


def _check_rating_methodologies(data: MasterSheetData, result: ValidationResult) -> None:
    if not data.rating_methodologies:
        result.add("WARNING", "missing_methodology", "rating_methodologies", "No rating methodologies specified")


def _check_credit_metrics(data: MasterSheetData, result: ValidationResult) -> None:
    if not data.credit_metrics:
        result.add("WARNING", "missing_metrics", "credit_metrics", "No credit metrics found")
        return

    for metric in data.credit_metrics:
        no_data_count = sum(
            1 for v in metric.values.values()
            if isinstance(v, dict) and v.get("value_text") == "No data"
        )
        if no_data_count > 0:
            result.add(
                "INFO", "no_data_values", metric.metric_name,
                f"{no_data_count} year(s) have 'No data' for metric '{metric.metric_name}'",
            )


def _check_liquidity_adjustment(data: MasterSheetData, result: ValidationResult) -> None:
    if data.liquidity_adjustment:
        val = data.liquidity_adjustment.strip()
        # Expected format: "+N notch(es)" or "-N notch(es)"
        valid_patterns = any(
            val.startswith(prefix) and "notch" in val
            for prefix in ["+", "-"]
        )
        if not valid_patterns:
            result.add(
                "WARNING", "liquidity_format", "liquidity_adjustment",
                f"Unexpected liquidity adjustment format: '{val}'",
            )
