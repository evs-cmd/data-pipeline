"""Tests for the validation framework."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.excel_parser import IndustryRisk, MasterSheetData, parse_master_sheet
from src.utils.validators import validate

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _data_file(name: str) -> str:
    return os.path.join(DATA_DIR, name)


class TestValidation:
    def test_valid_file_passes(self):
        data = parse_master_sheet(_data_file("corporates_A_1.xlsm"))
        result = validate(data)
        assert result.error_count == 0

    def test_all_files_pass_validation(self):
        for fname in ["corporates_A_1.xlsm", "corporates_A_2.xlsm",
                       "corporates_B_1.xlsm", "corporates_B_2.xlsm"]:
            data = parse_master_sheet(_data_file(fname))
            result = validate(data)
            assert result.error_count == 0, f"{fname} had validation errors: {result.issues}"

    def test_missing_required_field(self):
        data = MasterSheetData(source_filename="test.xlsm", file_hash="abc", file_size_bytes=100)
        data.entity_name = None
        result = validate(data)
        assert result.error_count > 0
        error_fields = [i.field_name for i in result.issues if i.severity == "ERROR"]
        assert "entity_name" in error_fields

    def test_invalid_weight_sum(self):
        data = MasterSheetData(source_filename="test.xlsm", file_hash="abc", file_size_bytes=100)
        data.entity_name = "Test"
        data.corporate_sector = "Test"
        data.currency = "EUR"
        data.country = "Germany"
        data.accounting_principles = "IFRS"
        data.business_year_end = "December"
        data.industry_risks = [
            IndustryRisk(name="A", score="BBB", weight=0.3),
            IndustryRisk(name="B", score="BB", weight=0.3),
        ]
        result = validate(data)
        weight_errors = [i for i in result.issues if i.check_name == "weight_sum"]
        assert len(weight_errors) == 1

    def test_liquidity_format_warning(self):
        data = MasterSheetData(source_filename="test.xlsm", file_hash="abc", file_size_bytes=100)
        data.entity_name = "Test"
        data.corporate_sector = "Test"
        data.currency = "EUR"
        data.country = "Germany"
        data.accounting_principles = "IFRS"
        data.business_year_end = "December"
        data.liquidity_adjustment = "invalid_format"
        data.industry_risks = [IndustryRisk(name="A", score="BBB", weight=1.0)]
        result = validate(data)
        liquidity_warnings = [i for i in result.issues if i.check_name == "liquidity_format"]
        assert len(liquidity_warnings) == 1

    def test_no_data_info(self):
        """Files with 'No data' in credit metrics should produce INFO issues."""
        data = parse_master_sheet(_data_file("corporates_B_2.xlsm"))
        result = validate(data)
        info_issues = [i for i in result.issues if i.severity == "INFO"]
        assert len(info_issues) > 0
