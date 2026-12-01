from typing import List, Optional
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database.session import get_db
from app.models.all_models import BusinessExpense
from app.schemas.gimbooks import ExpenseCreate, ExpenseOut
from app.api.deps import AuthenticatedContext, get_current_user_context
from app.services.audit_service import AuditService

router = APIRouter(prefix="/expenses", tags=["Business Expenses & Cashbook"])


@router.get("", response_model=List[ExpenseOut])
def list_expenses(
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    query = db.query(BusinessExpense).filter(
        BusinessExpense.organization_id == auth_ctx.organization_id
    )
    if category and category != "ALL":
        query = query.filter(BusinessExpense.category == category)
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (BusinessExpense.title.ilike(pattern))
            | (BusinessExpense.vendor_name.ilike(pattern))
        )
    return query.order_by(desc(BusinessExpense.expense_date), desc(BusinessExpense.created_at)).all()


@router.post("", response_model=ExpenseOut)
def create_expense(
    req: ExpenseCreate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    gst_amt = (req.amount * (req.gst_rate / Decimal("100"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_amt = (req.amount + gst_amt).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    expense = BusinessExpense(
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        title=req.title,
        category=req.category,
        vendor_name=req.vendor_name,
        vendor_gstin=req.vendor_gstin,
        expense_date=req.expense_date,
        amount=req.amount,
        gst_rate=req.gst_rate,
        gst_amount=gst_amt,
        total_amount=total_amt,
        is_gst_eligible=req.is_gst_eligible,
        payment_mode=req.payment_mode,
        reference_no=req.reference_no,
        notes=req.notes,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="EXPENSE_RECORDED",
        entity_type="EXPENSE",
        entity_id=expense.id,
        details={"title": expense.title, "total": str(expense.total_amount), "category": expense.category},
    )
    return expense


@router.delete("/{expense_id}")
def delete_expense(
    expense_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    exp = db.query(BusinessExpense).filter(
        BusinessExpense.id == expense_id,
        BusinessExpense.organization_id == auth_ctx.organization_id,
    ).first()
    if not exp:
        raise HTTPException(status_code=404, detail="Expense record not found.")
    db.delete(exp)
    db.commit()
    return {"status": "deleted", "id": expense_id}
