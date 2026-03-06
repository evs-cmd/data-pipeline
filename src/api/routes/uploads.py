"""Upload audit endpoints."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.schemas import QualityIssue, UploadDetail, UploadStats, UploadSummary
from src.config import DATA_DIR
from src.models.database import DataQualityReport, Upload, get_db

router = APIRouter(prefix="/uploads", tags=["Uploads"])


@router.get("/", response_model=list[UploadSummary])
def list_uploads(db: Session = Depends(get_db)):
    """List all file uploads with metadata."""
    uploads = db.query(Upload).order_by(Upload.upload_timestamp.desc()).all()
    return [
        UploadSummary(
            upload_id=u.upload_id,
            source_filename=u.source_filename,
            file_hash=u.file_hash,
            upload_timestamp=u.upload_timestamp,
            processed_at=u.processed_at,
            status=u.status,
            records_extracted=u.records_extracted or 0,
            validation_errors=u.validation_errors or 0,
        )
        for u in uploads
    ]


@router.get("/stats", response_model=UploadStats)
def upload_stats(db: Session = Depends(get_db)):
    """Upload statistics and metrics."""
    total = db.query(func.count(Upload.upload_id)).scalar() or 0
    completed = db.query(func.count(Upload.upload_id)).filter(Upload.status == "completed").scalar() or 0
    failed = db.query(func.count(Upload.upload_id)).filter(Upload.status == "failed").scalar() or 0
    total_records = db.query(func.coalesce(func.sum(Upload.records_extracted), 0)).scalar()
    total_errors = db.query(func.coalesce(func.sum(Upload.validation_errors), 0)).scalar()

    return UploadStats(
        total_uploads=total,
        completed=completed,
        failed=failed,
        total_records=int(total_records),
        total_validation_errors=int(total_errors),
    )


@router.get("/{upload_id}/details", response_model=UploadDetail)
def get_upload_details(upload_id: int, db: Session = Depends(get_db)):
    """Get specific upload details with quality issues."""
    upload = db.get(Upload, upload_id)
    if not upload:
        raise HTTPException(status_code=404, detail="Upload not found")

    quality_issues = (
        db.query(DataQualityReport)
        .filter_by(upload_id=upload_id)
        .all()
    )

    return UploadDetail(
        upload_id=upload.upload_id,
        source_filename=upload.source_filename,
        file_hash=upload.file_hash,
        upload_timestamp=upload.upload_timestamp,
        processed_at=upload.processed_at,
        status=upload.status,
        records_extracted=upload.records_extracted or 0,
        validation_errors=upload.validation_errors or 0,
        file_size_bytes=upload.file_size_bytes,
        quality_issues=[
            QualityIssue(
                severity=q.severity,
                check_name=q.check_name,
                field_name=q.field_name,
                message=q.message,
            )
            for q in quality_issues
        ],
    )


@router.get("/{upload_id}/file")
def download_upload_file(upload_id: int, db: Session = Depends(get_db)):
    """Download the original uploaded file."""
    upload = db.get(Upload, upload_id)
    if not upload:
        raise HTTPException(status_code=404, detail="Upload not found")

    file_path = Path(DATA_DIR) / upload.source_filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=str(file_path),
        filename=upload.source_filename,
        media_type="application/vnd.ms-excel.sheet.macroEnabled.12",
    )
