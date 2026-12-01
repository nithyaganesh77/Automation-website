from typing import List, Optional
from decimal import Decimal
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database.session import get_db
from app.models.all_models import Party, PartyTransaction, Supplier
from app.schemas.gimbooks import (
    PartyCreate,
    PartyUpdate,
    PartyOut,
    PartyTransactionCreate,
    PartyTransactionOut,
    PartyStatementOut,
)
from app.api.deps import AuthenticatedContext, get_current_user_context
from app.services.audit_service import AuditService

router = APIRouter(prefix="/parties", tags=["Parties & Khata Ledger"])


@router.get("", response_model=List[PartyOut])
def list_parties(
    party_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    query = db.query(Party).filter(Party.organization_id == auth_ctx.organization_id)
    if party_type and party_type != "ALL":
        query = query.filter(
            (Party.party_type == party_type) | (Party.party_type == "BOTH")
        )
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (Party.name.ilike(pattern))
            | (Party.gstin.ilike(pattern))
            | (Party.phone.ilike(pattern))
        )
    return query.order_by(desc(Party.updated_at)).all()


@router.post("/sync-suppliers")
def sync_existing_suppliers(
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """Imports existing verified Suppliers into Party Khata without duplication."""
    suppliers = db.query(Supplier).filter(
        Supplier.organization_id == auth_ctx.organization_id
    ).all()
    added = 0
    for s in suppliers:
        exists = db.query(Party).filter(
            Party.organization_id == auth_ctx.organization_id,
            Party.name == s.name,
        ).first()
        if not exists:
            party = Party(
                organization_id=auth_ctx.organization_id,
                name=s.name,
                party_type="SUPPLIER",
                gstin=s.gstin,
                pan=s.pan,
                phone=s.phone,
                email=s.email,
                address=s.address,
                city=s.city,
                state=s.state,
                pincode=s.postal_code,
                opening_balance=Decimal("0.00"),
                current_balance=Decimal("0.00"),
            )
            db.add(party)
            added += 1
    db.commit()
    return {"synced": added}


@router.post("", response_model=PartyOut)
def create_party(
    req: PartyCreate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    existing = db.query(Party).filter(
        Party.organization_id == auth_ctx.organization_id,
        Party.name == req.name,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="A customer or supplier with this name already exists.")

    party = Party(
        organization_id=auth_ctx.organization_id,
        name=req.name,
        party_type=req.party_type,
        gstin=req.gstin,
        pan=req.pan,
        phone=req.phone,
        email=req.email,
        address=req.address,
        city=req.city,
        state=req.state,
        pincode=req.pincode,
        opening_balance=req.opening_balance,
        current_balance=req.opening_balance,
        credit_limit=req.credit_limit,
    )
    db.add(party)
    db.commit()
    db.refresh(party)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="PARTY_CREATED",
        entity_type="PARTY",
        entity_id=party.id,
        details={"name": party.name, "type": party.party_type},
    )
    return party


@router.patch("/{party_id}", response_model=PartyOut)
def update_party(
    party_id: str,
    req: PartyUpdate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    party = db.query(Party).filter(
        Party.id == party_id,
        Party.organization_id == auth_ctx.organization_id,
    ).first()
    if not party:
        raise HTTPException(status_code=404, detail="Party not found.")

    for field, val in req.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(party, field, val)
    db.commit()
    db.refresh(party)
    return party


@router.post("/{party_id}/transactions", response_model=PartyTransactionOut)
def record_party_payment(
    party_id: str,
    req: PartyTransactionCreate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """
    Record Payment In (received from customer -> lowers receivable balance)
    or Payment Out (paid to vendor -> raises/settles negative payable balance).
    """
    party = db.query(Party).filter(
        Party.id == party_id,
        Party.organization_id == auth_ctx.organization_id,
    ).first()
    if not party:
        raise HTTPException(status_code=404, detail="Party not found.")

    tx_date = req.transaction_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if req.transaction_type == "PAYMENT_IN":
        party.current_balance = party.current_balance - req.amount
    elif req.transaction_type == "PAYMENT_OUT":
        party.current_balance = party.current_balance + req.amount
    elif req.transaction_type == "ADJUSTMENT":
        party.current_balance = party.current_balance + req.amount
    else:
        raise HTTPException(status_code=400, detail="Unsupported transaction type.")

    tx = PartyTransaction(
        organization_id=auth_ctx.organization_id,
        party_id=party.id,
        transaction_type=req.transaction_type,
        amount=req.amount,
        payment_mode=req.payment_mode,
        reference_number=req.reference_number,
        sales_document_id=req.sales_document_id,
        transaction_date=tx_date,
        notes=req.notes,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action=f"PARTY_{req.transaction_type}",
        entity_type="PARTY",
        entity_id=party.id,
        details={"amount": str(req.amount), "mode": req.payment_mode},
    )
    return tx


@router.get("/{party_id}/statement", response_model=PartyStatementOut)
def get_party_statement(
    party_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    party = db.query(Party).filter(
        Party.id == party_id,
        Party.organization_id == auth_ctx.organization_id,
    ).first()
    if not party:
        raise HTTPException(status_code=404, detail="Party not found.")

    txs = db.query(PartyTransaction).filter(
        PartyTransaction.party_id == party.id,
        PartyTransaction.organization_id == auth_ctx.organization_id,
    ).order_by(desc(PartyTransaction.created_at)).all()

    total_billed = sum((t.amount for t in txs if t.transaction_type == "SALE_INVOICE"), Decimal("0.00"))
    total_paid_in = sum((t.amount for t in txs if t.transaction_type == "PAYMENT_IN"), Decimal("0.00"))
    total_paid_out = sum((t.amount for t in txs if t.transaction_type == "PAYMENT_OUT"), Decimal("0.00"))

    return PartyStatementOut(
        party=party,
        transactions=txs,
        total_billed=total_billed,
        total_paid_in=total_paid_in,
        total_paid_out=total_paid_out,
    )


@router.delete("/{party_id}")
def delete_party(
    party_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    party = db.query(Party).filter(
        Party.id == party_id,
        Party.organization_id == auth_ctx.organization_id,
    ).first()
    if not party:
        raise HTTPException(status_code=404, detail="Party not found.")
    db.delete(party)
    db.commit()
    return {"status": "deleted", "id": party_id}
