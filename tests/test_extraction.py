"""Tests for the Excel MASTER sheet parser."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.excel_parser import MasterSheetData, parse_master_sheet

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _data_file(name: str) -> str:
    return os.path.join(DATA_DIR, name)


@pytest.fixture
def company_a1() -> MasterSheetData:
    return parse_master_sheet(_data_file("corporates_A_1.xlsm"))


@pytest.fixture
def company_a2() -> MasterSheetData:
    return parse_master_sheet(_data_file("corporates_A_2.xlsm"))


@pytest.fixture
def company_b1() -> MasterSheetData:
    return parse_master_sheet(_data_file("corporates_B_1.xlsm"))


@pytest.fixture
def company_b2() -> MasterSheetData:
    return parse_master_sheet(_data_file("corporates_B_2.xlsm"))


class TestCompanyMetadata:
    def test_entity_name(self, company_a1: MasterSheetData):
        assert company_a1.entity_name == "Company A"

    def test_sector(self, company_a1: MasterSheetData):
        assert company_a1.corporate_sector == "Personal & Household Goods"

    def test_currency(self, company_a1: MasterSheetData):
        assert company_a1.currency == "EUR"

    def test_country(self, company_a1: MasterSheetData):
        assert company_a1.country == "Federal Republic of Germany"

    def test_accounting_principles(self, company_a1: MasterSheetData):
        assert company_a1.accounting_principles == "IFRS"

    def test_business_year_end(self, company_a1: MasterSheetData):
        assert company_a1.business_year_end == "December"

    def test_company_b_metadata(self, company_b1: MasterSheetData):
        assert company_b1.entity_name == "Company B"
        assert company_b1.corporate_sector == "Automobiles & Parts"
        assert company_b1.currency == "CHF"
        assert company_b1.country == "Swiss Confederation"
        assert company_b1.business_year_end == "March"


class TestRatingMethodologies:
    def test_multiple_methodologies(self, company_a1: MasterSheetData):
        assert len(company_a1.rating_methodologies) == 2
        assert "General Corporate Rating Methodology" in company_a1.rating_methodologies

    def test_single_methodology(self, company_a2: MasterSheetData):
        assert len(company_a2.rating_methodologies) == 1


class TestIndustryRisks:
    def test_single_industry(self, company_a1: MasterSheetData):
        assert len(company_a1.industry_risks) == 1
        risk = company_a1.industry_risks[0]
        assert risk.name == "Consumer Products: Non-Discretionary"
        assert risk.score == "A"
        assert risk.weight == 1.0

    def test_multiple_industries(self, company_b1: MasterSheetData):
        assert len(company_b1.industry_risks) == 2
        assert company_b1.industry_risks[0].name == "Automotive Suppliers"
        assert company_b1.industry_risks[1].name == "Automotive and Commercial Vehicle Manufacturers"

    def test_weights_sum_to_one(self, company_b1: MasterSheetData):
        total = sum(r.weight for r in company_b1.industry_risks if r.weight)
        assert abs(total - 1.0) < 0.01

    def test_version_difference_weights(self, company_b1: MasterSheetData, company_b2: MasterSheetData):
        # B_1 has 0.15/0.85, B_2 has 0.25/0.75
        assert company_b1.industry_risks[0].weight == 0.15
        assert company_b2.industry_risks[0].weight == 0.25


class TestRiskProfiles:
    def test_business_risk_profile(self, company_a1: MasterSheetData):
        assert company_a1.business_risk_profile == "B+"

    def test_version_difference_scores(self, company_a1: MasterSheetData, company_a2: MasterSheetData):
        # A_1 industry risk score is A, A_2 is BBB
        assert company_a1.industry_risks[0].score == "A"
        assert company_a2.industry_risks[0].score == "BBB"

    def test_liquidity_adjustment(self, company_a1: MasterSheetData):
        assert company_a1.liquidity_adjustment == "-2 notches"

    def test_liquidity_positive(self, company_b1: MasterSheetData):
        assert company_b1.liquidity_adjustment == "+1 notch"


class TestCreditMetrics:
    def test_metrics_present(self, company_a1: MasterSheetData):
        assert len(company_a1.credit_metrics) > 0

    def test_metric_names(self, company_a1: MasterSheetData):
        names = {m.metric_name for m in company_a1.credit_metrics}
        assert "Scope-adjusted EBITDA interest cover" in names
        assert "Scope-adjusted debt/EBITDA" in names

    def test_metric_years(self, company_a1: MasterSheetData):
        metric = company_a1.credit_metrics[0]
        years = set(metric.values.keys())
        assert 2018 in years
        assert 2027 in years

    def test_estimated_flag(self, company_a1: MasterSheetData):
        metric = company_a1.credit_metrics[0]
        # Years ending in E (2025E, 2026E, 2027E) should be estimated
        for year, val in metric.values.items():
            if year >= 2025 and isinstance(val, dict):
                assert val.get("is_estimated") is True


class TestFileMetadata:
    def test_file_hash(self, company_a1: MasterSheetData):
        assert company_a1.file_hash
        assert len(company_a1.file_hash) == 64  # SHA-256

    def test_file_size(self, company_a1: MasterSheetData):
        assert company_a1.file_size_bytes > 0

    def test_source_filename(self, company_a1: MasterSheetData):
        assert company_a1.source_filename == "corporates_A_1.xlsm"
