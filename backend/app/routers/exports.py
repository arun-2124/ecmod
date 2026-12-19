"""API routes for anonymous CSV export and verifiable Judge Audit Pack."""

from __future__ import annotations

from typing import Any, Literal
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse

from app.db import get_connection
from app.security import require_admin_if_enabled
from app.services.export_service import build_judge_audit_pack, export_csv_content

router = APIRouter(prefix="/api", tags=["Exports & Reproducible Audit Pack"])


@router.get(
    "/export.csv",
    response_class=PlainTextResponse,
    dependencies=[Depends(require_admin_if_enabled)],
)
def get_export_csv(
    request: Request,
    scope: Literal["summary", "trials", "events"] = Query(default="trials"),
    include_synthetic: bool = Query(default=False),
) -> PlainTextResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        csv_body = export_csv_content(conn, scope=scope, include_synthetic=include_synthetic)
    finally:
        conn.close()

    return PlainTextResponse(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="oculatch_{scope}.csv"'},
    )


@router.get(
    "/export/audit-pack.json",
    dependencies=[Depends(require_admin_if_enabled)],
)
def get_audit_pack(
    request: Request,
    include_synthetic: bool = Query(default=False),
) -> dict[str, Any]:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return build_judge_audit_pack(conn, include_synthetic=include_synthetic)
    finally:
        conn.close()
