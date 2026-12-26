from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import Report, User
from app.schemas.common import ReportGenerateRequest
from app.services.report_service import generate_report_file


router = APIRouter(prefix="/api/v1/reports", tags=["Reports & Exports"])


def _report_to_dict(r: Report) -> dict:
    return {
        "id": r.id,
        "title": r.title,
        "report_type": r.report_type,
        "export_format": r.export_format,
        "file_size_bytes": r.file_size_bytes,
        "filters": r.filters_json,
        "summary": r.summary_json,
        "origin_type": r.origin_type,
        "generated_at": r.generated_at.isoformat(),
        "download_url": f"/api/v1/reports/{r.id}/download",
    }


@router.get("/")
def list_reports(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Report).order_by(desc(Report.generated_at)).limit(50)).scalars().all()
    return [_report_to_dict(r) for r in rows]


@router.post("/generate")
def generate_report(
    payload: ReportGenerateRequest,
    request: Request,
    current_user: User = Depends(require_permission("reports:generate")),
    db: Session = Depends(get_db),
):
    rep = generate_report_file(
        db=db,
        title=payload.title,
        report_type=payload.report_type,
        export_format=payload.export_format,
        origin_type=payload.origin_type,
        building_id=payload.building_id,
        date_range=payload.date_range,
        generated_by=current_user.id,
    )
    record_audit_log(
        db,
        action="report.generate",
        resource_type="report",
        resource_id=str(rep.id),
        user=current_user,
        request=request,
        details={"type": rep.report_type, "format": rep.export_format},
    )
    db.commit()
    return _report_to_dict(rep)


@router.get("/{report_id}/download")
def download_report(
    report_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rep = db.execute(select(Report).where(Report.id == report_id)).scalar_one_or_none()
    if rep is None:
        raise HTTPException(status_code=404, detail="Report not found")
    fpath = Path(rep.file_path)
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Generated report file missing on disk")
    media_map = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }
    return FileResponse(
        path=str(fpath),
        filename=fpath.name,
        media_type=media_map.get(rep.export_format, "application/octet-stream"),
    )
