import os
import re
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database.session import get_db, check_db_health
from app.models.all_models import (
    Organization, User, Document, Invoice, OrganizationMember,
    Subscription, AgentExecution, AuditLog, ApiKey,
    StudentFeeAccount, AcademyPaymentReceipt, AcademyPdfBlob, OrganizationSetting,
    SalesDocument, BusinessExpense, AcademyIntegrationConfig, ApprovalRequest,
    ApprovalHistory, ExportRecord, Notification, OrganizationInvitation, DataRightsRequest,
)
from app.api.v1.academy_integration import _is_synthetic_student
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


def _build_org_overview(db: Session, o: Organization) -> OrganizationOverviewOut:
    m_count = db.query(func.count(OrganizationMember.id)).filter(OrganizationMember.organization_id == o.id).scalar() or 0
    d_count = db.query(func.count(Document.id)).filter(Document.organization_id == o.id).scalar() or 0
    i_sum = db.query(func.sum(Invoice.grand_total)).filter(Invoice.organization_id == o.id).scalar() or 0.0
    s = db.query(Subscription).filter(Subscription.organization_id == o.id).first()

    live_students_all = db.query(StudentFeeAccount).filter(
        StudentFeeAccount.organization_id == o.id,
        StudentFeeAccount.is_mock == False,
    ).all()
    live_students = [st for st in live_students_all if not _is_synthetic_student(st)]
    live_student_ids = [st.id for st in live_students]
    acad_students_count = len(live_students)
    acad_collected_inr = sum(float(st.total_paid_amount or 0) for st in live_students)
    acad_receipts_count = (
        db.query(func.count(AcademyPaymentReceipt.id)).filter(
            AcademyPaymentReceipt.organization_id == o.id,
            AcademyPaymentReceipt.is_mock == False,
            AcademyPaymentReceipt.student_account_id.in_(live_student_ids),
        ).scalar() or 0
    ) if live_student_ids else 0
    active_keys_count = db.query(func.count(ApiKey.id)).filter(
        ApiKey.organization_id == o.id,
        ApiKey.is_active == True,
    ).scalar() or 0

    return OrganizationOverviewOut(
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
        onboarding_completed=o.onboarding_completed,
        academy_students_count=acad_students_count,
        academy_receipts_count=acad_receipts_count,
        academy_collected_inr=round(acad_collected_inr, 2),
        active_api_keys_count=active_keys_count,
    )


@router.get("/metrics", response_model=SuperAdminMetricsOut)
def get_super_admin_metrics(
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db)
):
    """
    Computes cross-tenant global analytics for platform operators:
    - Total orgs, users, documents, live Academy acknowledgements, BYTEA PDFs, API keys
    - Storage volume
    - AI provider telemetry & cost
    - Subscription statuses
    - Live health checks
    """
    total_orgs = db.query(func.count(Organization.id)).scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active == True).scalar() or 0
    disabled_users = db.query(func.count(User.id)).filter(User.is_active == False).scalar() or 0
    total_docs = db.query(func.count(Document.id)).scalar() or 0
    
    total_spend = db.query(func.sum(Invoice.grand_total)).scalar() or 0.0
    failed_docs = db.query(func.count(Document.id)).filter(Document.status == "FAILED").scalar() or 0
    total_bytes = db.query(func.sum(Document.file_size)).scalar() or 0

    # Academy live totals (excluding legacy synthetic accounts) + BYTEA storage + API keys
    all_live_students = db.query(StudentFeeAccount).filter(StudentFeeAccount.is_mock == False).all()
    genuine_students = [st for st in all_live_students if not _is_synthetic_student(st)]
    genuine_student_ids = [st.id for st in genuine_students]
    academy_live_students = len(genuine_students)
    academy_live_collected_inr = sum(float(st.total_paid_amount or 0) for st in genuine_students)
    academy_live_receipts = (
        db.query(func.count(AcademyPaymentReceipt.id)).filter(
            AcademyPaymentReceipt.is_mock == False,
            AcademyPaymentReceipt.student_account_id.in_(genuine_student_ids),
        ).scalar() or 0
    ) if genuine_student_ids else 0
    academy_pdf_blobs_count = db.query(func.count(AcademyPdfBlob.id)).scalar() or 0
    academy_pdf_blobs_bytes = db.query(func.sum(AcademyPdfBlob.byte_size)).scalar() or 0
    active_api_keys_count = db.query(func.count(ApiKey.id)).filter(ApiKey.is_active == True).scalar() or 0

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
    recent_orgs = [_build_org_overview(db, o) for o in orgs]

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
        recent_organizations=recent_orgs,
        active_users=active_users,
        disabled_users=disabled_users,
        academy_live_students=academy_live_students,
        academy_live_receipts=academy_live_receipts,
        academy_live_collected_inr=round(academy_live_collected_inr, 2),
        academy_pdf_blobs_count=academy_pdf_blobs_count,
        academy_pdf_blobs_bytes=int(academy_pdf_blobs_bytes),
        active_api_keys_count=active_api_keys_count,
    )


@router.get("/organizations", response_model=List[OrganizationOverviewOut])
def list_all_organizations(
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db)
):
    """Lists all registered organizations across the platform."""
    orgs = db.query(Organization).order_by(desc(Organization.created_at)).all()
    return [_build_org_overview(db, o) for o in orgs]


class SuperAdminOrgCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    legal_name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=100)
    gstin: Optional[str] = Field(default=None, max_length=20)
    subscription_plan: str = Field(default="ENTERPRISE")
    subscription_status: str = Field(default="ACTIVE")
    admin_email: Optional[EmailStr] = None
    admin_password: Optional[str] = Field(default=None, min_length=10, max_length=128)
    admin_full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    admin_role: str = Field(default="Admin")
    grant_superuser: bool = False


class SuperAdminOrgPatchRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    legal_name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=100)
    gstin: Optional[str] = Field(default=None, max_length=20)
    subscription_plan: Optional[str] = None
    subscription_status: Optional[str] = None
    onboarding_completed: Optional[bool] = None


@router.post("/organizations", status_code=status.HTTP_201_CREATED)
def create_platform_organization(
    req: SuperAdminOrgCreateRequest,
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    """Creates a new tenant/platform organization and optionally provisions its initial Admin / Super Admin account."""
    if (req.admin_email and not req.admin_password) or (req.admin_password and not req.admin_email):
        raise HTTPException(status_code=422, detail="Both admin_email and admin_password must be provided together.")

    raw_slug = req.slug or req.name
    clean_slug = re.sub(r"[^a-z0-9-]+", "-", raw_slug.strip().lower()).strip("-")[:50]
    if not clean_slug:
        clean_slug = f"org-{int(datetime.utcnow().timestamp())}"
    if db.query(Organization).filter(Organization.slug == clean_slug).first():
        raise HTTPException(status_code=400, detail=f"Organization slug '{clean_slug}' already exists.")

    if req.admin_email:
        email_norm = req.admin_email.strip().lower()
        if db.query(User).filter(User.email == email_norm).first():
            raise HTTPException(status_code=400, detail="An account with admin_email already exists.")
    else:
        email_norm = None

    org = Organization(
        name=req.name.strip(),
        legal_name=(req.legal_name or req.name).strip(),
        slug=clean_slug,
        gstin=req.gstin.strip().upper() if req.gstin else None,
        onboarding_completed=True,
    )
    db.add(org)
    db.flush()

    db.add(OrganizationSetting(organization_id=org.id, ai_provider="gemini", currency="INR"))
    db.add(
        Subscription(
            organization_id=org.id,
            plan_tier=req.subscription_plan.strip().upper(),
            status=req.subscription_status.strip().upper(),
            monthly_document_limit=10000 if req.subscription_plan.strip().upper() == "ENTERPRISE" else 500,
            max_users_limit=50 if req.subscription_plan.strip().upper() == "ENTERPRISE" else 10,
        )
    )

    created_user_detail = None
    if email_norm and req.admin_password:
        admin_user = User(
            email=email_norm,
            hashed_password=hash_password(req.admin_password),
            full_name=(req.admin_full_name or f"{org.name} Admin").strip(),
            is_active=True,
            is_superuser=bool(req.grant_superuser),
        )
        db.add(admin_user)
        db.flush()
        mem = OrganizationMember(
            organization_id=org.id,
            user_id=admin_user.id,
            role=req.admin_role.strip() or "Admin",
        )
        db.add(mem)
        db.flush()

    db.commit()
    db.refresh(org)

    if email_norm and req.admin_password:
        db.refresh(admin_user)
        db.refresh(mem)
        created_user_detail = _build_admin_user_detail(db, admin_user, mem, org)

    AuditService.log_event(
        db=db,
        organization_id=org.id,
        user_id=auth_ctx.user.id,
        action="SUPER_ADMIN_ORG_CREATED",
        entity_type="ORGANIZATION",
        entity_id=org.id,
        details={"name": org.name, "slug": org.slug, "admin_email": email_norm},
    )
    return {
        "organization": _build_org_overview(db, org),
        "admin_user": created_user_detail,
    }


@router.patch("/organizations/{org_id}", response_model=OrganizationOverviewOut)
def update_platform_organization(
    org_id: str,
    req: SuperAdminOrgPatchRequest,
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    """Updates any organization's profile, slug, onboarding flag, or subscription tier/status."""
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found.")

    if req.name is not None:
        org.name = req.name.strip()
    if req.legal_name is not None:
        org.legal_name = req.legal_name.strip() or None
    if req.gstin is not None:
        org.gstin = req.gstin.strip().upper() or None
    if req.onboarding_completed is not None:
        org.onboarding_completed = req.onboarding_completed
    if req.slug is not None:
        clean_slug = re.sub(r"[^a-z0-9-]+", "-", req.slug.strip().lower()).strip("-")[:50]
        if clean_slug:
            conflict = db.query(Organization).filter(Organization.slug == clean_slug, Organization.id != org.id).first()
            if conflict:
                raise HTTPException(status_code=400, detail="Slug is already in use by another organization.")
            org.slug = clean_slug

    if req.subscription_plan is not None or req.subscription_status is not None:
        sub = db.query(Subscription).filter(Subscription.organization_id == org.id).first()
        if not sub:
            sub = Subscription(organization_id=org.id, plan_tier="STARTER", status="TRIAL")
            db.add(sub)
        if req.subscription_plan is not None:
            sub.plan_tier = req.subscription_plan.strip().upper()
        if req.subscription_status is not None:
            sub.status = req.subscription_status.strip().upper()

    db.commit()
    db.refresh(org)

    AuditService.log_event(
        db=db,
        organization_id=org.id,
        user_id=auth_ctx.user.id,
        action="SUPER_ADMIN_ORG_UPDATED",
        entity_type="ORGANIZATION",
        entity_id=org.id,
        details={"name": org.name, "slug": org.slug},
    )
    return _build_org_overview(db, org)


@router.get("/api-keys")
def list_all_platform_api_keys(
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    """Lists all API keys across all organizations (prefix + scopes only, never key hashes)."""
    rows = (
        db.query(ApiKey, Organization.name)
        .join(Organization, Organization.id == ApiKey.organization_id)
        .order_by(desc(ApiKey.created_at))
        .all()
    )
    return [
        {
            "id": k.id,
            "organization_id": k.organization_id,
            "organization_name": org_name,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes or [],
            "is_active": k.is_active,
            "last_used_at": k.last_used_at,
            "expires_at": k.expires_at,
            "created_at": k.created_at,
        }
        for k, org_name in rows
    ]


@router.delete("/api-keys/{key_id}")
def revoke_platform_api_key(
    key_id: str,
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    """Revokes any API key across any tenant."""
    key = db.query(ApiKey).filter(ApiKey.id == key_id).first()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found.")
    key.is_active = False
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=key.organization_id,
        user_id=auth_ctx.user.id,
        action="SUPER_ADMIN_API_KEY_REVOKED",
        entity_type="API_KEY",
        entity_id=key.id,
        details={"key_prefix": key.key_prefix, "name": key.name},
    )
    return {"status": "revoked", "id": key.id}


@router.get("/audit-logs")
def list_platform_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    organization_id: Optional[str] = None,
    action: Optional[str] = None,
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    """Lists cross-tenant system audit logs for security and operational monitoring."""
    q = (
        db.query(AuditLog, Organization.name, User.email)
        .join(Organization, Organization.id == AuditLog.organization_id)
        .outerjoin(User, User.id == AuditLog.user_id)
    )
    if organization_id:
        q = q.filter(AuditLog.organization_id == organization_id)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))

    rows = q.order_by(desc(AuditLog.created_at)).limit(limit).all()
    return [
        {
            "id": log.id,
            "organization_id": log.organization_id,
            "organization_name": org_name,
            "user_id": log.user_id,
            "user_email": user_email,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "ip_address": log.ip_address,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log, org_name, user_email in rows
    ]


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
    organization_id: Optional[str] = None


class AdminUserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role: Optional[str] = None
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None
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
    """Create a production user or administrator inside the caller's organization (or any org for Super Admin)."""
    allowed_roles = {"Admin", "Organization Owner", "Administrator", "Accountant", "Reviewer", "Read-only User"}
    if auth_ctx.user.is_superuser:
        allowed_roles.add("Super Admin")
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

    target_org_id = auth_ctx.organization_id
    if req.organization_id:
        if not auth_ctx.user.is_superuser:
            raise HTTPException(status_code=403, detail="Only a platform Super Admin can assign users to another organization.")
        target_org_id = req.organization_id

    org = db.query(Organization).filter(Organization.id == target_org_id).first()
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

    if req.is_superuser is not None:
        if not auth_ctx.user.is_superuser:
            raise HTTPException(status_code=403, detail="Only a platform Super Admin can modify superuser privileges.")
        if req.is_superuser is False and user.id == auth_ctx.user.id:
            raise HTTPException(status_code=400, detail="Cannot revoke your own active Super Admin privileges.")
        user.is_superuser = req.is_superuser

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
        details={"is_active": user.is_active, "role": mem.role, "is_superuser": user.is_superuser},
    )
    return _build_admin_user_detail(db, user, mem, org)


@router.delete("/users/{user_id}")
def delete_admin_user(
    user_id: str,
    confirm_delete: bool = Query(False),
    auth_ctx: AuthenticatedContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    """Permanently remove a user login while preserving all organization financial records, documents, and API keys."""
    if not confirm_delete:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation required. Pass confirm_delete=true to permanently remove this user.",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if user.id == auth_ctx.user.id:
        raise HTTPException(status_code=400, detail="Cannot remove your own active Super Admin account.")

    if user.is_superuser and user.is_active:
        active_su_count = db.query(func.count(User.id)).filter(
            User.is_superuser == True,
            User.is_active == True,
        ).scalar() or 0
        if active_su_count <= 1:
            raise HTTPException(status_code=400, detail="Cannot remove the last active Platform Super Admin account.")

    mem = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).first()
    target_org_id = mem.organization_id if mem else auth_ctx.organization_id
    removed_email = user.email
    removed_name = user.full_name
    was_su = bool(user.is_superuser)

    # Preserve all organization documents, invoices, sales/expense bills, API keys, and audit logs
    db.query(Document).filter(Document.user_id == user.id).update({"user_id": None}, synchronize_session=False)
    db.query(SalesDocument).filter(SalesDocument.user_id == user.id).update({"user_id": None}, synchronize_session=False)
    db.query(BusinessExpense).filter(BusinessExpense.user_id == user.id).update({"user_id": None}, synchronize_session=False)
    db.query(ApiKey).filter(ApiKey.created_by_user_id == user.id).update({"created_by_user_id": None}, synchronize_session=False)
    db.query(AcademyIntegrationConfig).filter(AcademyIntegrationConfig.verified_by_user_id == user.id).update(
        {"verified_by_user_id": None}, synchronize_session=False
    )
    db.query(ApprovalRequest).filter(ApprovalRequest.assigned_reviewer_id == user.id).update(
        {"assigned_reviewer_id": None}, synchronize_session=False
    )
    db.query(AuditLog).filter(AuditLog.user_id == user.id).update({"user_id": None}, synchronize_session=False)

    # Remove user-owned memberships and dependent records cleanly on both SQLite & PostgreSQL
    db.query(ApprovalHistory).filter(ApprovalHistory.reviewer_id == user.id).delete(synchronize_session=False)
    db.query(ExportRecord).filter(ExportRecord.user_id == user.id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == user.id).delete(synchronize_session=False)
    db.query(OrganizationInvitation).filter(OrganizationInvitation.invited_by_user_id == user.id).delete(synchronize_session=False)
    db.query(DataRightsRequest).filter(DataRightsRequest.user_id == user.id).delete(synchronize_session=False)
    db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id).delete(synchronize_session=False)

    db.delete(user)
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=target_org_id,
        user_id=auth_ctx.user.id,
        action="SUPER_ADMIN_USER_DELETED",
        entity_type="USER",
        entity_id=user_id,
        details={"email": removed_email, "full_name": removed_name, "was_superuser": was_su},
    )
    return {"status": "deleted", "id": user_id, "email": removed_email}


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

