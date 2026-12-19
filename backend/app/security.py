"""Optional admin access control for public deployments."""

from __future__ import annotations

import hmac
from fastapi import Header, Request

from app.errors import AuthError


def require_admin_if_enabled(
    request: Request,
    x_oculatch_admin_key: str | None = Header(default=None, alias="X-Oculatch-Admin-Key"),
) -> None:
    """Protect sensitive evaluation exports/mutations when admin auth is active.

    In local demo mode (`OCULATCH_ENV=local` and no `OCULATCH_ADMIN_KEY`), this is a no-op.
    When `OCULATCH_ADMIN_KEY` is configured or `OCULATCH_ENV=production`, a valid
    `X-Oculatch-Admin-Key` header is mandatory.
    """
    settings = request.app.state.settings
    if not settings.admin_auth_required:
        return
    if not settings.admin_key:
        raise AuthError("Server is in production mode without OCULATCH_ADMIN_KEY configured.")
    if not x_oculatch_admin_key or not hmac.compare_digest(x_oculatch_admin_key, settings.admin_key):
        raise AuthError("Valid X-Oculatch-Admin-Key header is required.")
