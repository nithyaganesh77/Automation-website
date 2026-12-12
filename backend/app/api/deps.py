import hmac
from datetime import datetime, timezone
from typing import Generator, Optional, List
from fastapi import Depends, HTTPException, Header, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.core.security import decode_token, hash_api_key
from app.models.all_models import User, OrganizationMember, Organization, ApiKey

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


class AuthenticatedContext:
    def __init__(self, user: User, organization_id: str, role: str):
        self.user = user
        self.organization_id = organization_id
        self.role = role


def get_current_user_context(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> AuthenticatedContext:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise credentials_exception
    
    user_id: Optional[str] = payload.get("sub")
    org_id: Optional[str] = payload.get("org_id")
    role: Optional[str] = payload.get("role", "Viewer")
    
    if not user_id or not org_id:
        raise credentials_exception
        
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise credentials_exception

    # Enforce organization membership in DB (Tenant Isolation)
    member = db.query(OrganizationMember).filter(
        OrganizationMember.user_id == user_id,
        OrganizationMember.organization_id == org_id
    ).first()
    
    if not member and not user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User does not have access to this organization"
        )
    
    effective_role = member.role if member else ("Admin" if user.is_superuser else role)
    return AuthenticatedContext(user=user, organization_id=org_id, role=effective_role)


def get_optional_user_context(
    token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db)
) -> Optional[AuthenticatedContext]:
    """Extract authenticated context if Bearer token is provided, or return None."""
    if not token:
        return None
    try:
        payload = decode_token(token)
        if not payload or payload.get("type") != "access":
            return None
        user_id = payload.get("sub")
        org_id = payload.get("org_id")
        role = payload.get("role", "Viewer")
        if not user_id or not org_id:
            return None
        user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
        if not user:
            return None
        member = db.query(OrganizationMember).filter(
            OrganizationMember.user_id == user_id,
            OrganizationMember.organization_id == org_id
        ).first()
        if not member and not user.is_superuser:
            return None
        effective_role = member.role if member else ("Admin" if user.is_superuser else role)
        return AuthenticatedContext(user=user, organization_id=org_id, role=effective_role)
    except Exception:
        return None


def require_roles(allowed_roles: List[str]):
    def role_checker(auth_ctx: AuthenticatedContext = Depends(get_current_user_context)):
        if auth_ctx.role not in allowed_roles and not auth_ctx.user.is_superuser:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted. Requires role: {', '.join(allowed_roles)}"
            )
        return auth_ctx
    return role_checker


class IntegrationAuthContext:
    def __init__(
        self,
        organization_id: str,
        auth_type: str,  # "api_key" or "jwt"
        scopes: List[str],
        user: Optional[User] = None,
        api_key: Optional[ApiKey] = None,
    ):
        self.organization_id = organization_id
        self.auth_type = auth_type
        self.scopes = scopes
        self.user = user
        self.api_key = api_key


def require_integration_auth(required_scope: Optional[str] = None):
    """
    Authenticate external integration clients (e.g., Intellekt Academy Admissions) via `X-API-Key` header
    OR authenticated DocuMind dashboard users via `Authorization: Bearer <jwt>`.
    Enforces strict organization isolation and scope checks.
    """
    def _checker(
        x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
        token: Optional[str] = Depends(oauth2_scheme_optional),
        db: Session = Depends(get_db),
    ) -> IntegrationAuthContext:
        if x_api_key:
            key_digest = hash_api_key(x_api_key.strip())
            api_key_rec = db.query(ApiKey).filter(
                ApiKey.key_hash == key_digest,
                ApiKey.is_active == True,
            ).first()
            if not api_key_rec or not hmac.compare_digest(api_key_rec.key_hash, key_digest):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or revoked API key.",
                )
            if api_key_rec.expires_at:
                exp = api_key_rec.expires_at
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp < datetime.now(timezone.utc):
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="API key has expired.",
                    )
            scopes = api_key_rec.scopes or []
            if required_scope and required_scope not in scopes and "*" not in scopes:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"API key lacks required scope: {required_scope}",
                )
            api_key_rec.last_used_at = datetime.now(timezone.utc)
            db.commit()
            return IntegrationAuthContext(
                organization_id=api_key_rec.organization_id,
                auth_type="api_key",
                scopes=scopes,
                api_key=api_key_rec,
            )

        if token:
            user_ctx = get_current_user_context(token=token, db=db)
            return IntegrationAuthContext(
                organization_id=user_ctx.organization_id,
                auth_type="jwt",
                scopes=["*"],
                user=user_ctx.user,
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid X-API-Key header or Bearer token.",
        )

    return _checker

