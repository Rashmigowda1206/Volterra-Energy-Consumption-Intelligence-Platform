from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Dataset, DatasetImportHistory, User
from app.schemas.common import DatasetIngestRequest
from app.services.dataset_service import (
    SOURCE_CATALOG,
    download_and_ingest_uci_dataset,
    ingest_dataset,
    preview_dataset,
)


router = APIRouter(prefix="/api/v1/datasets", tags=["Dataset Management"])
settings = get_settings()

ALLOWED_EXTENSIONS = {".csv", ".txt", ".xlsx", ".xls", ".zip"}


def _dataset_to_dict(d: Dataset) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "source_type": d.source_type,
        "source_name": d.source_name,
        "source_url": d.source_url,
        "license_info": d.license_info,
        "attribution": d.attribution,
        "origin_type": d.origin_type,
        "sampling_interval_desc": d.sampling_interval_desc,
        "household_or_site_key": d.household_or_site_key,
        "file_name": d.file_name,
        "row_count": d.row_count,
        "valid_row_count": d.valid_row_count,
        "missing_value_count": d.missing_value_count,
        "duplicate_count": d.duplicate_count,
        "invalid_row_count": d.invalid_row_count,
        "column_mapping": d.column_mapping_json,
        "date_range_start": d.date_range_start.isoformat() if d.date_range_start else None,
        "date_range_end": d.date_range_end.isoformat() if d.date_range_end else None,
        "status": d.status,
        "error_message": d.error_message,
        "created_at": d.created_at.isoformat(),
    }


@router.get("/")
def list_datasets(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Dataset).order_by(desc(Dataset.created_at))).scalars().all()
    return [_dataset_to_dict(d) for d in rows]


@router.get("/catalog")
def get_source_catalog(_: User = Depends(get_current_user)):
    return SOURCE_CATALOG


@router.get("/history")
def list_import_history(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(DatasetImportHistory).order_by(desc(DatasetImportHistory.created_at)).limit(100)).scalars().all()
    return [
        {
            "id": r.id,
            "dataset_id": r.dataset_id,
            "action": r.action,
            "status": r.status,
            "rows_processed": r.rows_processed,
            "rows_inserted": r.rows_inserted,
            "rows_skipped": r.rows_skipped,
            "duration_ms": r.duration_ms,
            "details": r.details_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(...),
    source_type: str = Form("custom_csv"),
    household_or_site_key: str = Form("site_1"),
    source_url: str = Form(""),
    license_info: str = Form(""),
    attribution: str = Form(""),
    current_user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing uploaded filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    settings.ensure_directories()
    safe_name = f"{uuid.uuid4().hex[:12]}_{Path(file.filename).name}"
    dest_path = settings.UPLOAD_DIR / safe_name

    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    if source_type not in SOURCE_CATALOG:
        source_type = "custom_excel" if ext in {".xlsx", ".xls"} else "custom_csv"
    catalog = SOURCE_CATALOG[source_type]

    dataset = Dataset(
        name=name.strip(),
        source_type=source_type,
        source_name=catalog["source_name"],
        source_url=source_url or catalog["source_url"],
        license_info=license_info or catalog["license_info"],
        attribution=attribution or catalog["attribution"],
        origin_type="HISTORICAL",
        sampling_interval_desc=catalog["sampling_interval_desc"],
        household_or_site_key=household_or_site_key.strip() or "site_1",
        file_name=file.filename,
        file_path=str(dest_path),
        status="uploaded",
        uploaded_by=current_user.id,
    )
    db.add(dataset)
    db.flush()

    try:
        prev = preview_dataset(dest_path)
    except Exception as exc:
        dataset.status = "failed"
        dataset.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=f"Failed to parse uploaded dataset: {exc}") from exc

    db.add(
        DatasetImportHistory(
            dataset_id=dataset.id,
            action="preview",
            status="success",
            rows_processed=prev["sample_rows_inspected"],
            rows_inserted=0,
            rows_skipped=0,
            duration_ms=0,
            details_json={"columns": prev["columns"]},
            performed_by=current_user.id,
        )
    )
    record_audit_log(
        db,
        action="dataset.upload",
        resource_type="dataset",
        resource_id=str(dataset.id),
        user=current_user,
        request=request,
        details={"file_name": file.filename, "source_type": source_type},
    )
    db.commit()
    db.refresh(dataset)
    return {"dataset": _dataset_to_dict(dataset), "preview": prev}


@router.get("/{dataset_id}/preview")
def get_dataset_preview(dataset_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    dataset = db.execute(select(Dataset).where(Dataset.id == dataset_id)).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    try:
        prev = preview_dataset(Path(dataset.file_path))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Preview failed: {exc}") from exc
    return {"dataset": _dataset_to_dict(dataset), "preview": prev}


@router.post("/{dataset_id}/ingest")
def ingest_dataset_endpoint(
    dataset_id: int,
    payload: DatasetIngestRequest,
    request: Request,
    current_user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    dataset = db.execute(select(Dataset).where(Dataset.id == dataset_id)).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    try:
        result = ingest_dataset(
            db=db,
            dataset=dataset,
            column_mapping=payload.column_mapping,
            unit_power=payload.unit_power,
            building_id=payload.building_id,
            date_format=payload.date_format,
            household_or_site_key=payload.household_or_site_key,
            max_rows=payload.max_rows,
            performed_by=current_user.id,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Dataset ingestion failed: {exc}") from exc

    record_audit_log(
        db,
        action="dataset.ingest",
        resource_type="dataset",
        resource_id=str(dataset_id),
        user=current_user,
        request=request,
        details=result,
    )
    db.commit()
    return result


@router.post("/import-uci")
def import_uci_dataset(
    request: Request,
    max_rows: int = 20000,
    building_id: Optional[int] = None,
    current_user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    try:
        result = download_and_ingest_uci_dataset(
            db=db,
            max_rows=min(max(max_rows, 500), 100000),
            building_id=building_id,
            performed_by=current_user.id,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="dataset.import_uci",
        resource_type="dataset",
        resource_id=str(result["dataset_id"]),
        user=current_user,
        request=request,
        details=result,
    )
    db.commit()
    return result


@router.delete("/{dataset_id}")
def delete_dataset(
    dataset_id: int,
    request: Request,
    confirm: bool = False,
    current_user: User = Depends(require_permission("datasets:write")),
    db: Session = Depends(get_db),
):
    if not confirm:
        raise HTTPException(status_code=400, detail="Deletion requires confirm=true")
    dataset = db.execute(select(Dataset).where(Dataset.id == dataset_id)).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found")

    name = dataset.name
    fpath = Path(dataset.file_path)
    db.delete(dataset)
    record_audit_log(
        db,
        action="dataset.delete",
        resource_type="dataset",
        resource_id=str(dataset_id),
        user=current_user,
        request=request,
        details={"name": name},
    )
    db.commit()

    # Keep shared UCI zip if referenced by another dataset; otherwise delete file
    if fpath.exists() and not fpath.name.startswith("uci_household_power_consumption"):
        try:
            os.remove(fpath)
        except OSError:
            pass
    return {"deleted": True, "dataset_id": dataset_id}
