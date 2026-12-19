"""API route for atomic offline-first outbox synchronization."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.db import get_connection
from app.models.sync import SyncBundleRequest, SyncBundleResponse
from app.services.sync_service import sync_offline_bundle

router = APIRouter(prefix="/api/sync", tags=["Offline Sync"])


@router.post("/bundle", response_model=SyncBundleResponse)
def post_sync_bundle(request: Request, payload: SyncBundleRequest) -> SyncBundleResponse:
    conn = get_connection(request.app.state.settings.db_path)
    try:
        return sync_offline_bundle(conn, payload)
    finally:
        conn.close()
