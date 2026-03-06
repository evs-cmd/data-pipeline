"""Tests for the FastAPI application.

Uses SQLite in-memory for test isolation. Since the models use PostgreSQL-
specific types (ARRAY, JSONB), we patch the SQLite type compiler and insert
snapshot rows via raw SQL to sidestep Python-side type processing.
"""

import json
import os
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Patch SQLite type compiler to handle PostgreSQL-specific types before importing models
import sqlalchemy.dialects.sqlite.base as _sqlite_base

_sqlite_base.SQLiteTypeCompiler.visit_JSONB = _sqlite_base.SQLiteTypeCompiler.visit_JSON
_sqlite_base.SQLiteTypeCompiler.visit_ARRAY = lambda self, type_, **kw: "TEXT"

from src.models.database import (
    Base,
    Company,
    Country,
    Currency,
    Sector,
    Upload,
    CreditMetrics,
    get_db,
)
from src.main import app

# In-memory SQLite for tests
TEST_ENGINE = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=TEST_ENGINE, autoflush=False, autocommit=False)


def override_get_db():
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_db():
    """Create tables and seed test data before each test."""
    Base.metadata.create_all(bind=TEST_ENGINE)
    session = TestSession()

    # Seed dimensions
    company_a = Company(company_id=1, entity_name="Company A")
    company_b = Company(company_id=2, entity_name="Company B")
    sector = Sector(sector_id=1, sector_name="Personal & Household Goods")
    country = Country(country_id=1, country_name="Federal Republic of Germany")
    currency = Currency(currency_id=1, currency_code="EUR")
    upload1 = Upload(upload_id=1, source_filename="corporates_A_1.xlsm", file_hash="aaa", status="completed", records_extracted=10)
    upload2 = Upload(upload_id=2, source_filename="corporates_A_2.xlsm", file_hash="bbb", status="completed", records_extracted=10)

    session.add_all([company_a, company_b, sector, country, currency, upload1, upload2])
    session.flush()

    # Insert snapshots via raw SQL to avoid ARRAY type processing issues with SQLite
    session.execute(text("""
        INSERT INTO company_snapshot
            (snapshot_id, company_id, upload_id, sector_id, country_id, currency_id,
             version_number, is_latest, effective_from, effective_to,
             rating_methodologies, industry_risks,
             business_risk_profile, financial_risk_profile,
             accounting_principles, business_year_end)
        VALUES
            (1, 1, 1, 1, 1, 1,
             1, 0, '2024-01-01 00:00:00', '2024-06-01 00:00:00',
             :meth1, :risks1,
             'B+', 'C', 'IFRS', 'December'),
            (2, 1, 2, 1, 1, 1,
             2, 1, '2024-06-01 00:00:00', NULL,
             :meth2, :risks2,
             'B', 'CC', 'IFRS', 'December')
    """), {
        "meth1": json.dumps(["General Corporate Rating Methodology"]),
        "risks1": json.dumps([{"name": "Consumer Products", "score": "A", "weight": 1.0}]),
        "meth2": json.dumps(["General Corporate Rating Methodology"]),
        "risks2": json.dumps([{"name": "Consumer Products", "score": "BBB", "weight": 1.0}]),
    })

    # Seed credit metrics
    for year in range(2018, 2028):
        session.add(CreditMetrics(
            snapshot_id=2, metric_name="Scope-adjusted debt/EBITDA",
            year=year, is_estimated=year >= 2025, value=18.49,
        ))
    session.commit()
    session.close()

    yield

    Base.metadata.drop_all(bind=TEST_ENGINE)


client = TestClient(app)


class TestHealthEndpoint:
    def test_health(self):
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"


class TestCompanyEndpoints:
    def test_list_companies(self):
        r = client.get("/companies/")
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 2
        names = {c["entity_name"] for c in data}
        assert "Company A" in names

    def test_get_company(self):
        r = client.get("/companies/1")
        assert r.status_code == 200
        data = r.json()
        assert data["entity_name"] == "Company A"
        assert data["version_number"] == 2  # latest
        assert data["business_risk_profile"] == "B"

    def test_get_company_not_found(self):
        r = client.get("/companies/999")
        assert r.status_code == 404

    def test_company_versions(self):
        r = client.get("/companies/1/versions")
        assert r.status_code == 200
        versions = r.json()
        assert len(versions) == 2
        assert versions[0]["version_number"] == 1
        assert versions[1]["version_number"] == 2
        assert versions[1]["is_latest"] is True

    def test_company_history(self):
        r = client.get("/companies/1/history")
        assert r.status_code == 200
        data = r.json()
        assert data["entity_name"] == "Company A"
        assert len(data["versions"]) == 2
        assert len(data["credit_metrics"]) > 0

    def test_compare_companies(self):
        r = client.get("/companies/compare?company_ids=1,2")
        assert r.status_code == 200
        data = r.json()
        # Company B has no snapshots in test data, so only Company A
        assert len(data["companies"]) == 1


class TestSnapshotEndpoints:
    def test_list_snapshots(self):
        r = client.get("/snapshots/")
        assert r.status_code == 200
        assert len(r.json()) == 2

    def test_filter_by_company(self):
        r = client.get("/snapshots/?company_id=1")
        assert r.status_code == 200
        assert len(r.json()) == 2

    def test_latest_snapshots(self):
        r = client.get("/snapshots/latest")
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["is_latest"] is True

    def test_get_snapshot_detail(self):
        r = client.get("/snapshots/2")
        assert r.status_code == 200
        data = r.json()
        assert data["snapshot_id"] == 2
        assert len(data["credit_metrics"]) == 10

    def test_snapshot_not_found(self):
        r = client.get("/snapshots/999")
        assert r.status_code == 404


class TestUploadEndpoints:
    def test_list_uploads(self):
        r = client.get("/uploads/")
        assert r.status_code == 200
        assert len(r.json()) == 2

    def test_upload_stats(self):
        r = client.get("/uploads/stats")
        assert r.status_code == 200
        data = r.json()
        assert data["total_uploads"] == 2
        assert data["completed"] == 2

    def test_upload_details(self):
        r = client.get("/uploads/1/details")
        assert r.status_code == 200
        data = r.json()
        assert data["source_filename"] == "corporates_A_1.xlsm"

    def test_upload_not_found(self):
        r = client.get("/uploads/999/details")
        assert r.status_code == 404
