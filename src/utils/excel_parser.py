"""Parse the MASTER sheet from rating Excel files.
"""
import hashlib
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Union

import openpyxl

logger = logging.getLogger(__name__)

MULTI_VALUE_FIELDS = {
    "Rating methodologies applied",
    "Industry risk",
    "Industry risk score",
    "Industry weight",
}

CREDIT_METRICS_HEADER = "[Scope Credit Metrics]"


@dataclass
class IndustryRisk:
    name: str
    score: Union[str, None] = None
    weight: Union[float, None] = None


@dataclass
class CreditMetricRow:
    metric_name: str
    values: dict[int, float | str | None] = field(default_factory=dict)
    # year -> value; year key is int, value can be numeric, "No data", or None


@dataclass
class MasterSheetData:
    """Structured representation of a parsed MASTER sheet."""

    source_filename: str
    file_hash: str
    file_size_bytes: int

    # Company metadata
    entity_name: Union[str, None] = None
    corporate_sector: Union[str, None] = None
    rating_methodologies: list[str] = field(default_factory=list)
    industry_risks: list[IndustryRisk] = field(default_factory=list)
    segmentation_criteria: Union[str, None] = None
    currency: Union[str, None] = None
    country: Union[str, None] = None
    accounting_principles: Union[str, None] = None
    business_year_end: Union[str, None] = None

    # Risk profiles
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

    # Credit metrics time-series
    credit_metrics: list[CreditMetricRow] = field(default_factory=list)


def file_hash(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _collect_multi_values(row_values: tuple) -> list[str]:
    """Collect non-None values from columns C onward (index 2+)."""
    return [str(v) for v in row_values[2:] if v is not None]


def parse_master_sheet(filepath: str) -> MasterSheetData:
    """Extract and parse the MASTER sheet from an .xlsm file."""
    path = Path(filepath)
    logger.info("Parsing MASTER sheet from %s", path.name)

    fhash = file_hash(filepath)
    fsize = os.path.getsize(filepath)

    wb = openpyxl.load_workbook(filepath, read_only=True, keep_vba=True, data_only=True)
    try:
        ws = wb["MASTER"]
    except KeyError:
        raise ValueError(f"No MASTER sheet found in {path.name}")

    rows: list[tuple] = list(
        ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=13, values_only=True)
    )
    wb.close()

    data = MasterSheetData(
        source_filename=path.name,
        file_hash=fhash,
        file_size_bytes=fsize,
    )

    # Temporary holders for multi-row industry risk assembly
    industry_names: list[str] = []
    industry_scores: list[str] = []
    industry_weights: list[float] = []

    in_metrics_section = False
    metric_years: list[int | str] = []

    for row in rows:
        label = row[1]  # Column B
        if label is None:
            continue

        label_str = str(label).strip()

        if label_str == CREDIT_METRICS_HEADER:
            in_metrics_section = True
            # Parse year headers from columns C onward
            for v in row[2:]:
                if v is None:
                    continue
                year_str = str(v).strip()
                if year_str == "Locked":
                    continue
                metric_years.append(year_str)
            continue

        if in_metrics_section:
            if label_str == "Liquidity":
                # Duplicate label in metrics section vs metadata; use context
                # In the metrics section, Liquidity has numeric/year-based values
                pass  # fall through to metrics parsing below
            metric = CreditMetricRow(metric_name=label_str)
            col_idx = 0
            for v in row[2:]:
                if v is None or col_idx >= len(metric_years):
                    col_idx += 1
                    continue
                year_raw = metric_years[col_idx]
                if str(v).strip() == "Locked":
                    col_idx += 1
                    continue

                # Determine year int and estimated flag
                year_s = str(year_raw)
                is_estimated = year_s.endswith("E")
                try:
                    year_int = int(year_s.rstrip("E"))
                except ValueError:
                    col_idx += 1
                    continue

                if isinstance(v, (int, float)):
                    metric.values[year_int] = {
                        "value": float(v),
                        "value_text": None,
                        "is_estimated": is_estimated,
                    }
                else:
                    metric.values[year_int] = {
                        "value": None,
                        "value_text": str(v),
                        "is_estimated": is_estimated,
                    }
                col_idx += 1

            if metric.values:
                data.credit_metrics.append(metric)
            continue

        # Key-value metadata section
        value = row[2]  # Column C (primary value)
        value_str = str(value).strip() if value is not None else None

        if label_str == "Rated entity":
            data.entity_name = value_str
        elif label_str == "CorporateSector":
            data.corporate_sector = value_str
        elif label_str == "Rating methodologies applied":
            data.rating_methodologies = [
                v for v in _collect_multi_values(row) if v
            ]
        elif label_str == "Industry risk":
            industry_names = _collect_multi_values(row)
        elif label_str == "Industry risk score":
            industry_scores = _collect_multi_values(row)
        elif label_str == "Industry weight":
            for v in row[2:]:
                if v is not None and isinstance(v, (int, float)):
                    industry_weights.append(float(v))
        elif label_str == "Segmentation criteria":
            data.segmentation_criteria = value_str
        elif label_str == "Reporting Currency/Units":
            data.currency = value_str
        elif label_str == "Country of origin":
            data.country = value_str
        elif label_str == "Accounting principles":
            data.accounting_principles = value_str
        elif label_str == "End of business year":
            data.business_year_end = value_str
        elif label_str == "Business risk profile":
            data.business_risk_profile = value_str
        elif label_str == "(Blended) Industry risk profile":
            data.blended_industry_risk_profile = value_str
        elif label_str == "Competitive Positioning":
            data.competitive_positioning = value_str
        elif label_str == "Market share":
            data.market_share = value_str
        elif label_str == "Diversification":
            data.diversification = value_str
        elif label_str == "Operating profitability":
            data.operating_profitability = value_str
        elif label_str == "Sector/company-specific factors (1)":
            data.sector_specific_factor_1 = value_str
        elif label_str == "Sector/company-specific factors (2)":
            data.sector_specific_factor_2 = value_str
        elif label_str == "Financial risk profile":
            data.financial_risk_profile = value_str
        elif label_str == "Leverage":
            data.leverage = value_str
        elif label_str == "Interest cover":
            data.interest_cover = value_str
        elif label_str == "Cash flow cover":
            data.cash_flow_cover = value_str
        elif label_str == "Liquidity":
            data.liquidity_adjustment = value_str

    # Assemble industry risks
    for i, name in enumerate(industry_names):
        risk = IndustryRisk(name=name)
        if i < len(industry_scores):
            risk.score = industry_scores[i]
        if i < len(industry_weights):
            risk.weight = industry_weights[i]
        data.industry_risks.append(risk)

    logger.info(
        "Parsed %s: entity=%s, sector=%s, %d metrics rows",
        path.name,
        data.entity_name,
        data.corporate_sector,
        len(data.credit_metrics),
    )
    return data
