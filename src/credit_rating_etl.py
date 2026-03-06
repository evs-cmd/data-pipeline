import json
import logging
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure src is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.validators import validate, ValidationResult
from src.utils.loader import (load_snapshot, save_pipeline_state,
                              save_validation_results, is_already_processed)
from src.utils.transformer import transform
from src.utils.excel_parser import (CreditMetricRow, IndustryRisk, MasterSheetData,
                                    file_hash, parse_master_sheet)
from src.config import DATABASE_URL, DATA_DIR

logger = logging.getLogger(__name__)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(bind=engine)
session = Session()


def scan_for_new_files() -> list[dict]:
    """Scan the data directory for .xlsm files and check which are new."""

    data_path = Path(DATA_DIR)
    files_to_process = []

    try:
        for fpath in sorted(data_path.glob("*.xlsm")):
            fhash = file_hash(str(fpath))
            if is_already_processed(session, fhash):
                logger.info("Skipping already-processed file: %s", fpath.name)
                continue
            files_to_process.append({
                "filepath": str(fpath),
                "filename": fpath.name,
                "file_hash": fhash,
            })
            logger.info("Queued for processing: %s", fpath.name)
    finally:
        session.close()
        engine.dispose()

    logger.info("Found %d new file(s) to process", len(files_to_process))
    return files_to_process


def extract_and_validate(files: list[dict]) -> list[dict]:
    """Extract MASTER sheets and run validation on each file."""

    results = []
    for file_info in files:
        filepath = file_info["filepath"]
        try:
            data = parse_master_sheet(filepath)
            validation = validate(data)

            result = {
                "filepath": filepath,
                "filename": file_info["filename"],
                "file_hash": file_info["file_hash"],
                "is_valid": validation.is_valid,
                "error_count": validation.error_count,
                "warning_count": validation.warning_count,
                "issues": [
                    {
                        "severity": i.severity,
                        "check_name": i.check_name,
                        "field_name": i.field_name,
                        "message": i.message,
                    }
                    for i in validation.issues
                ],
                "extracted": _serialize_master_data(data),
            }
            results.append(result)
            logger.info(
                "Extracted %s: valid=%s, errors=%d",
                file_info["filename"], validation.is_valid, validation.error_count,
            )
        except Exception as e:
            logger.error("Failed to extract %s: %s", file_info["filename"], e)
            results.append({
                "filepath": filepath,
                "filename": file_info["filename"],
                "file_hash": file_info["file_hash"],
                "is_valid": False,
                "error_count": 1,
                "warning_count": 0,
                "issues": [{
                    "severity": "ERROR",
                    "check_name": "extraction_failure",
                    "field_name": None,
                    "message": str(e),
                }],
                "extracted": None,
            })

    return results


def transform_and_load(validated_results: list[dict]) -> list[dict]:
    """Transform valid extractions and load into the warehouse."""

    run_id = f"pipeline-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    load_results = []

    for result in validated_results:
        session = Session()
        try:
            filename = result["filename"]
            file_hash = result["file_hash"]

            if not result.get("extracted"):
                save_pipeline_state(
                    session, run_id, filename, file_hash,
                    status="failed",
                    error_message="Extraction failed",
                )
                session.commit()
                load_results.append({"filename": filename, "status": "extraction_failed"})
                continue

            # Deserialize extracted data
            data = _deserialize_master_data(result["extracted"])

            # Reconstruct validation result for persistence
            validation = ValidationResult(filename=filename)
            for issue in result.get("issues", []):
                validation.add(
                    issue["severity"],
                    issue["check_name"],
                    issue.get("field_name"),
                    issue["message"],
                )

            # Transform
            snapshot = transform(data)

            # Load
            save_pipeline_state(session, run_id, filename, file_hash, status="processing")
            snapshot_id = load_snapshot(session, snapshot)

            # Save validation results
            save_validation_results(session, validation, upload_id=None, run_id=run_id)

            # Update pipeline state
            save_pipeline_state(
                session, run_id, filename, file_hash,
                status="completed",
                metrics={
                    "snapshot_id": snapshot_id,
                    "metrics_count": len(snapshot.credit_metrics),
                    "validation_errors": result["error_count"],
                    "validation_warnings": result["warning_count"],
                },
            )
            session.commit()
            load_results.append({
                "filename": filename,
                "status": "completed",
                "snapshot_id": snapshot_id,
            })
            logger.info("Successfully loaded %s (snapshot_id=%d)", filename, snapshot_id)

        except Exception as e:
            session.rollback()
            logger.error("Failed to load %s: %s", result.get("filename", "?"), e)
            try:
                save_pipeline_state(
                    session, run_id, result.get("filename", "unknown"),
                    result.get("file_hash", ""),
                    status="failed",
                    error_message=str(e),
                )
                session.commit()
            except Exception:
                session.rollback()
            load_results.append({
                "filename": result.get("filename", "unknown"),
                "status": "failed",
                "error": str(e),
            })
        finally:
            session.close()

    engine.dispose()
    return load_results


def generate_report(load_results: list[dict]) -> dict:
    """Generate a summary report of the ETL run."""
    total = len(load_results)
    completed = sum(1 for r in load_results if r.get("status") == "completed")
    failed = sum(1 for r in load_results if r.get("status") in ("failed", "extraction_failed"))

    report = {
        "run_timestamp": datetime.utcnow().isoformat(),
        "total_files": total,
        "completed": completed,
        "failed": failed,
        "details": load_results,
    }
    logger.info("ETL Run Report: %d total, %d completed, %d failed", total, completed, failed)
    logger.info("Report: %s", json.dumps(report, indent=2, default=str))
    return report


def _serialize_master_data(data) -> dict:
    """Serialize MasterSheetData."""
    return {
        "source_filename": data.source_filename,
        "file_hash": data.file_hash,
        "file_size_bytes": data.file_size_bytes,
        "entity_name": data.entity_name,
        "corporate_sector": data.corporate_sector,
        "rating_methodologies": data.rating_methodologies,
        "industry_risks": [
            {"name": r.name, "score": r.score, "weight": r.weight}
            for r in data.industry_risks
        ],
        "segmentation_criteria": data.segmentation_criteria,
        "currency": data.currency,
        "country": data.country,
        "accounting_principles": data.accounting_principles,
        "business_year_end": data.business_year_end,
        "business_risk_profile": data.business_risk_profile,
        "blended_industry_risk_profile": data.blended_industry_risk_profile,
        "competitive_positioning": data.competitive_positioning,
        "market_share": data.market_share,
        "diversification": data.diversification,
        "operating_profitability": data.operating_profitability,
        "sector_specific_factor_1": data.sector_specific_factor_1,
        "sector_specific_factor_2": data.sector_specific_factor_2,
        "financial_risk_profile": data.financial_risk_profile,
        "leverage": data.leverage,
        "interest_cover": data.interest_cover,
        "cash_flow_cover": data.cash_flow_cover,
        "liquidity_adjustment": data.liquidity_adjustment,
        "credit_metrics": [
            {
                "metric_name": m.metric_name,
                "values": {str(k): v for k, v in m.values.items()},
            }
            for m in data.credit_metrics
        ],
    }


def _deserialize_master_data(d: dict):
    """Deserialize a dict back to MasterSheetData."""

    data = MasterSheetData(
        source_filename=d["source_filename"],
        file_hash=d["file_hash"],
        file_size_bytes=d["file_size_bytes"],
    )
    data.entity_name = d.get("entity_name")
    data.corporate_sector = d.get("corporate_sector")
    data.rating_methodologies = d.get("rating_methodologies", [])
    data.industry_risks = [
        IndustryRisk(name=r["name"], score=r.get("score"), weight=r.get("weight"))
        for r in d.get("industry_risks", [])
    ]
    data.segmentation_criteria = d.get("segmentation_criteria")
    data.currency = d.get("currency")
    data.country = d.get("country")
    data.accounting_principles = d.get("accounting_principles")
    data.business_year_end = d.get("business_year_end")
    data.business_risk_profile = d.get("business_risk_profile")
    data.blended_industry_risk_profile = d.get("blended_industry_risk_profile")
    data.competitive_positioning = d.get("competitive_positioning")
    data.market_share = d.get("market_share")
    data.diversification = d.get("diversification")
    data.operating_profitability = d.get("operating_profitability")
    data.sector_specific_factor_1 = d.get("sector_specific_factor_1")
    data.sector_specific_factor_2 = d.get("sector_specific_factor_2")
    data.financial_risk_profile = d.get("financial_risk_profile")
    data.leverage = d.get("leverage")
    data.interest_cover = d.get("interest_cover")
    data.cash_flow_cover = d.get("cash_flow_cover")
    data.liquidity_adjustment = d.get("liquidity_adjustment")

    for m in d.get("credit_metrics", []):
        row = CreditMetricRow(metric_name=m["metric_name"])
        for year_str, val in m.get("values", {}).items():
            row.values[int(year_str)] = val
        data.credit_metrics.append(row)

    return data


def etl_job():
    files = scan_for_new_files()
    validated = extract_and_validate(files)
    loaded = transform_and_load(validated)
    generate_report(loaded)


if __name__ == "__main__":
    etl_job()
    print("Done")
