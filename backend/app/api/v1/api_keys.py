from datetime import datetime, timedelta, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database.session import get_db
from app.models.all_models import ApiKey
from app.schemas.academy import ApiKeyCreateRequest, ApiKeyOut, ApiKeyCreateResponse
from app.api.deps import AuthenticatedContext, require_roles
from app.core.security import generate_api_key, hash_api_key
from app.services.audit_service import AuditService

router = APIRouter(prefix="/api-keys", tags=["API Keys & Integrations"])


@router.get("", response_model=List[ApiKeyOut])
def list_api_keys(
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """List all scoped API keys for the current organization (key hashes are never exposed)."""
    return (
        db.query(ApiKey)
        .filter(ApiKey.organization_id == auth_ctx.organization_id)
        .order_by(desc(ApiKey.created_at))
        .all()
    )


@router.post("", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
def create_api_key(
    req: ApiKeyCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Create a new scoped API key for external integration (e.g. Intellekt Academy Admissions). Raw key is shown once."""
    raw_key = generate_api_key(prefix="dm_live_")
    key_hash = hash_api_key(raw_key)
    key_prefix = raw_key[:14]

    expires_at = None
    if req.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=req.expires_in_days)

    api_key = ApiKey(
        organization_id=auth_ctx.organization_id,
        name=req.name.strip(),
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=req.scopes or ["academy:write", "academy:read"],
        is_active=True,
        expires_at=expires_at,
        created_by_user_id=auth_ctx.user.id,
    )
    db.add(api_key)
    db.commit()
    db.refresh(api_key)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="API_KEY_CREATED",
        entity_type="API_KEY",
        entity_id=api_key.id,
        details={"name": api_key.name, "prefix": api_key.key_prefix, "scopes": api_key.scopes},
    )

    return ApiKeyCreateResponse(
        id=api_key.id,
        organization_id=api_key.organization_id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        scopes=api_key.scopes,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at,
        expires_at=api_key.expires_at,
        created_at=api_key.created_at,
        api_key=raw_key,
    )


@router.delete("/{key_id}")
def revoke_api_key(
    key_id: str,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Revoke an API key immediately so it can no longer authenticate requests."""
    api_key = db.query(ApiKey).filter(
        ApiKey.id == key_id,
        ApiKey.organization_id == auth_ctx.organization_id,
    ).first()
    if not api_key:
        raise HTTPException(status_code=404, detail="API key not found.")

    api_key.is_active = False
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="API_KEY_REVOKED",
        entity_type="API_KEY",
        entity_id=api_key.id,
        details={"name": api_key.name, "prefix": api_key.key_prefix},
    )
    return {"status": "revoked", "id": key_id}
