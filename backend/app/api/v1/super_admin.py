import os
import re
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database.session import get_db, check_db_health
from app.models.all_models import (
    Organization, User, Document, Invoice, OrganizationMember,
    Subscription, AgentExecution, AuditLog, ApiKey
)
from app.schemas.super_admin import (
    SuperAdminMetricsOut, OrganizationOverviewOut, SystemHealthOut
)
from app.api.deps import AuthenticatedContext, get_current_user_context, require_roles
from app.core.security import hash_password
from app.services.audit_service import AuditService
from app.services.llm import LLMService
from app.core.config import settings

router = APIRouter(prefix="/admin", tags=["Super Admin"])


def require_super_admin(auth_ctx: AuthenticatedContext = Depends(get_current_user_context)) -> AuthenticatedContext:
    """Restricts access exclusively to global Super Administrators."""
    if not auth_ctx.user.is_superuser and auth_ctx.role != "Super Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Global platform administrator privileges required."
        )
    return auth_ctx


@router.get("/metrics", response_model=SuperAdminMetricsOut)
def get_super_admin_metrics(
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db)
):
    """
    Computes cross-tenant global analytics for platform operators:
    - Total orgs, users, documents
    - Storage volume
    - AI provider telemetry & cost
    - Subscription statuses
    - Live health checks
    """
    total_orgs = db.query(func.count(Organization.id)).scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    total_docs = db.query(func.count(Document.id)).scalar() or 0
    
    total_spend = db.query(func.sum(Invoice.grand_total)).scalar() or 0.0
    failed_docs = db.query(func.count(Document.id)).filter(Document.status == "FAILED").scalar() or 0
    total_bytes = db.query(func.sum(Document.file_size)).scalar() or 0

    # Subscriptions breakdown
    subs = db.query(Subscription.plan_tier, func.count(Subscription.id)).group_by(Subscription.plan_tier).all()
    sub_map = {tier: count for tier, count in subs}

    # Storage consumption check
    upload_path = Path(settings.UPLOAD_DIR)
    disk_used_bytes = 0
    if upload_path.exists():
        disk_used_bytes = sum(f.stat().st_size for f in upload_path.rglob('*') if f.is_file())

    # Organizations summary
    orgs = db.query(Organization).order_by(desc(Organization.created_at)).limit(20).all()
    recent_orgs = []
    for o in orgs:
        m_count = db.query(func.count(OrganizationMember.id)).filter(OrganizationMember.organization_id == o.id).scalar() or 0
        d_count = db.query(func.count(Document.id)).filter(Document.organization_id == o.id).scalar() or 0
        i_sum = db.query(func.sum(Invoice.grand_total)).filter(Invoice.organization_id == o.id).scalar() or 0.0
        s = db.query(Subscription).filter(Subscription.organization_id == o.id).first()

        recent_orgs.append(OrganizationOverviewOut(
            id=o.id,
            name=o.name,
            slug=o.slug,
            legal_name=o.legal_name,
            gstin=o.gstin,
            created_at=o.created_at,
            members_count=m_count,
            documents_count=d_count,
            invoices_total_amount=float(i_sum),
            subscription_plan=s.plan_tier if s else "STARTER",
            subscription_status=s.status if s else "TRIAL",
            onboarding_completed=o.onboarding_completed
        ))

    # AI usage telemetry
    ai_telemetry = LLMService.get_telemetry()
    db_health = check_db_health()

    system_health = SystemHealthOut(
        status="healthy" if db_health.get("status") == "healthy" else "degraded",
        database=db_health,
        ai_engine={
            "primary": settings.AI_PRIMARY_PROVIDER,
            "fallback": settings.AI_FALLBACK_PROVIDER,
            "gemini_status": ai_telemetry.get("gemini_status"),
            "groq_status": ai_telemetry.get("groq_status")
        },
        storage={
            "storage_type": settings.STORAGE_TYPE,
            "disk_used_bytes": disk_used_bytes,
            "disk_used_mb": round(disk_used_bytes / (1024 * 1024), 2)
        },
        active_daemons={
            "fastapi": "running",
            "celery": "fallback_async" if not settings.CELERY_BROKER_URL else "connected"
        }
    )

    return SuperAdminMetricsOut(
        total_organizations=total_orgs,
        total_users=total_users,
        total_documents=total_docs,
        total_invoices_value_inr=float(total_spend),
        total_processed_volume_bytes=total_bytes,
        failed_processing_jobs_count=failed_docs,
        ai_metrics=ai_telemetry,
        storage_consumption={
            "disk_bytes": disk_used_bytes,
            "disk_formatted": f"{disk_used_bytes / (1024 * 1024):.2f} MB"
        },
        subscriptions_breakdown=sub_map,
        system_health=system_health,
        recent_organizations=recent_orgs
    )


@router.get("/organizations", response_model=List[OrganizationOverviewOut])
def list_all_organizations(
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db)
):
    """Lists all registered organizations across the platform."""
    orgs = db.query(Organization).order_by(desc(Organization.created_at)).all()
    result = []
    for o in orgs:
        m_count = db.query(func.count(OrganizationMember.id)).filter(OrganizationMember.organization_id == o.id).scalar() or 0
        d_count = db.query(func.count(Document.id)).filter(Document.organization_id == o.id).scalar() or 0
        i_sum = db.query(func.sum(Invoice.grand_total)).filter(Invoice.organization_id == o.id).scalar() or 0.0
        s = db.query(Subscription).filter(Subscription.organization_id == o.id).first()

        result.append(OrganizationOverviewOut(
            id=o.id,
            name=o.name,
            slug=o.slug,
            legal_name=o.legal_name,
            gstin=o.gstin,
            created_at=o.created_at,
            members_count=m_count,
            documents_count=d_count,
            invoices_total_amount=float(i_sum),
            subscription_plan=s.plan_tier if s else "STARTER",
            subscription_status=s.status if s else "TRIAL",
            onboarding_completed=o.onboarding_completed
        ))
    return result


# =====================================================================
# Production Admin User Management & Organization Profile Controls
# =====================================================================
class AdminUserDetailOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    is_superuser: bool
    organization_id: str
    organization_name: str
    organization_slug: str
    api_keys_count: int
    audit_events_count: int
    documents_count: int
    last_activity_at: Optional[datetime] = None
    created_at: datetime


class AdminUserCreateRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=10, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(default="Admin")
    grant_superuser: bool = False


class AdminUserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=10, max_length=128)


class AdminOrgUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    legal_name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=100)
    gstin: Optional[str] = Field(default=None, max_length=20)
    address: Optional[str] = None


def _build_admin_user_detail(db: Session, user: User, mem: OrganizationMember, org: Organization) -> AdminUserDetailOut:
    api_keys_cnt = db.query(func.count(ApiKey.id)).filter(
        ApiKey.organization_id == org.id,
        ApiKey.created_by_user_id == user.id,
    ).scalar() or 0
    audit_cnt = db.query(func.count(AuditLog.id)).filter(
        AuditLog.user_id == user.id
    ).scalar() or 0
    last_act = db.query(func.max(AuditLog.created_at)).filter(
        AuditLog.user_id == user.id
    ).scalar()
    docs_cnt = db.query(func.count(Document.id)).filter(
        Document.organization_id == org.id,
        Document.user_id == user.id,
    ).scalar() or 0
    return AdminUserDetailOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=mem.role,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        organization_id=org.id,
        organization_name=org.name,
        organization_slug=org.slug,
        api_keys_count=api_keys_cnt,
        audit_events_count=audit_cnt,
        documents_count=docs_cnt,
        last_activity_at=last_act,
        created_at=user.created_at,
    )


@router.get("/users", response_model=List[AdminUserDetailOut])
def list_admin_users(
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Super Admin", "Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """
    Lists user accounts with full role, organization, status, API key, and audit activity details.
    Global superusers see all users across all organizations; org admins see their own tenant only.
    """
    q = (
        db.query(User, OrganizationMember, Organization)
        .join(OrganizationMember, OrganizationMember.user_id == User.id)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
    )
    if not auth_ctx.user.is_superuser and auth_ctx.role != "Super Admin":
        q = q.filter(OrganizationMember.organization_id == auth_ctx.organization_id)

    rows = q.order_by(desc(User.created_at)).all()
    return [_build_admin_user_detail(db, u, m, o) for u, m, o in rows]


@router.post("/users", response_model=AdminUserDetailOut, status_code=status.HTTP_201_CREATED)
def create_admin_user(
    req: AdminUserCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Super Admin", "Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Create a production user or administrator inside the caller's organization."""
    allowed_roles = {"Admin", "Organization Owner", "Administrator", "Accountant", "Reviewer", "Read-only User"}
    if req.role not in allowed_roles:
        raise HTTPException(status_code=422, detail=f"Role must be one of: {', '.join(sorted(allowed_roles))}")

    email_norm = req.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    grant_su = False
    if req.grant_superuser:
        active_su_exists = db.query(User).filter(User.is_superuser == True, User.is_active == True).first() is not None
        if auth_ctx.user.is_superuser or not active_su_exists:
            grant_su = True
        else:
            raise HTTPException(status_code=403, detail="Only an existing platform Super Admin can grant superuser privileges.")

    org = db.query(Organization).filter(Organization.id == auth_ctx.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")

    user = User(
        email=email_norm,
        hashed_password=hash_password(req.password),
        full_name=req.full_name.strip(),
        is_active=True,
        is_superuser=grant_su,
    )
    db.add(user)
    db.flush()

    mem = OrganizationMember(
        organization_id=org.id,
        user_id=user.id,
        role=req.role,
    )
    db.add(mem)
    db.commit()
    db.refresh(user)
    db.refresh(mem)

    AuditService.log_event(
        db=db,
        organization_id=org.id,
        user_id=auth_ctx.user.id,
        action="ADMIN_USER_CREATED",
        entity_type="USER",
        entity_id=user.id,
        details={"role": req.role, "is_superuser": grant_su},
    )
    return _build_admin_user_detail(db, user, mem, org)


@router.patch("/users/{user_id}", response_model=AdminUserDetailOut)
def update_admin_user(
    user_id: str,
    req: AdminUserUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Super Admin", "Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Update a user's active status, role, name, or password (enforces tenant boundaries)."""
    q = (
        db.query(User, OrganizationMember, Organization)
        .join(OrganizationMember, OrganizationMember.user_id == User.id)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .filter(User.id == user_id)
    )
    if not auth_ctx.user.is_superuser and auth_ctx.role != "Super Admin":
        q = q.filter(OrganizationMember.organization_id == auth_ctx.organization_id)

    row = q.first()
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    user, mem, org = row

    if req.is_active is False and user.id == auth_ctx.user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own active administrator session.")

    if req.full_name is not None:
        user.full_name = req.full_name.strip()
    if req.role is not None:
        mem.role = req.role.strip()
    if req.is_active is not None:
        user.is_active = req.is_active
    if req.password is not None:
        user.hashed_password = hash_password(req.password)

    db.commit()
    db.refresh(user)
    db.refresh(mem)

    AuditService.log_event(
        db=db,
        organization_id=org.id,
        user_id=auth_ctx.user.id,
        action="ADMIN_USER_UPDATED",
        entity_type="USER",
        entity_id=user.id,
        details={"is_active": user.is_active, "role": mem.role},
    )
    return _build_admin_user_detail(db, user, mem, org)


@router.patch("/organization")
def update_current_organization(
    req: AdminOrgUpdateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Super Admin", "Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Update the current organization's production display name, legal name, slug, or GSTIN without altering org ID."""
    org = db.query(Organization).filter(Organization.id == auth_ctx.organization_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")

    if req.name is not None:
        org.name = req.name.strip()
    if req.legal_name is not None:
        org.legal_name = req.legal_name.strip() or None
    if req.gstin is not None:
        org.gstin = req.gstin.strip().upper() or None
    if req.address is not None:
        org.address = req.address.strip() or None
    if req.slug is not None:
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", req.slug.strip().lower()).strip("-")[:50]
        if clean_slug:
            conflict = db.query(Organization).filter(Organization.slug == clean_slug, Organization.id != org.id).first()
            if conflict:
                raise HTTPException(status_code=400, detail="Slug is already in use by another organization.")
            org.slug = clean_slug

    db.commit()
    db.refresh(org)

    AuditService.log_event(
        db=db,
        organization_id=org.id,
        user_id=auth_ctx.user.id,
        action="ORGANIZATION_PROFILE_UPDATED",
        entity_type="ORGANIZATION",
        entity_id=org.id,
        details={"name": org.name, "slug": org.slug},
    )
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "legal_name": org.legal_name,
        "gstin": org.gstin,
        "address": org.address,
    }

