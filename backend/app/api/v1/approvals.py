from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database.session import get_db
from app.models.all_models import (
    ApprovalRequest,
    ApprovalHistory,
    Document,
    Invoice,
    Supplier,
    SalesDocument,
    SalesDocumentItem,
    BusinessExpense,
)
from app.schemas.approval import ApprovalRequestOut, ApprovalActionRequest
from app.api.deps import AuthenticatedContext, get_current_user_context, require_roles
from app.services.audit_service import AuditService

router = APIRouter(prefix="/approvals", tags=["Approvals"])

VALID_BILL_TYPES = {"SALES", "EXPENSE"}
VALID_EXPENSE_CATEGORIES = {
    "VENDOR_BILL",
    "OFFICE_SUPPLIES",
    "UTILITIES",
    "SOFTWARE",
    "TRAVEL",
    "SALARY",
    "RENT",
    "MARKETING",
    "OTHER",
}


def _d2(value) -> Decimal:
    try:
        return Decimal(str(value or 0)).quantize(Decimal("0.01"))
    except Exception:
        return Decimal("0.00")


def sync_sales_mirror(
    db: Session,
    org_id: str,
    user_id: str,
    doc: Optional[Document],
    inv: Invoice,
    payment_status: Optional[str] = None,
) -> SalesDocument:
    """Create or update the [DOC:<id>] SalesDocument mirror for an approved Sales Bill."""
    doc_marker = f"[DOC:{inv.document_id}]"
    sales_doc = (
        db.query(SalesDocument)
        .filter(
            SalesDocument.organization_id == org_id,
            SalesDocument.notes.ilike(f"%{doc_marker}%"),
        )
        .first()
    )
    grand_total = _d2(inv.grand_total)
    doc_type_code = "TAX_INVOICE" if _d2(inv.total_tax) > 0 else "BILL_OF_SUPPLY"
    doc_number = (inv.invoice_number or "").strip() or f"SAL-{inv.document_id[:8].upper()}"
    party_name = (
        (inv.customer_name_raw or "").strip()
        or (inv.supplier_name_raw or "").strip()
        or (doc.file_name if doc else "Customer")
    )
    is_igst = bool(_d2(inv.igst) > 0)
    if sales_doc:
        pay_status = (payment_status or sales_doc.payment_status or "UNPAID").strip().upper()
    else:
        pay_status = (payment_status or "UNPAID").strip().upper()
    if pay_status not in {"PAID", "UNPAID"}:
        pay_status = "UNPAID"
    amount_paid = grand_total if pay_status == "PAID" else Decimal("0.00")
    notes = f"Approved Sales Bill from Document: {doc.file_name if doc else doc_number} {doc_marker}"

    if not sales_doc:
        sales_doc = SalesDocument(
            organization_id=org_id,
            user_id=user_id,
            document_type=doc_type_code,
            document_number=doc_number,
            document_date=(inv.invoice_date or "").strip() or "2026-01-01",
            due_date=inv.due_date,
            party_name=party_name,
            party_gstin=inv.customer_gstin_raw or None,
            party_address=inv.customer_address_raw or None,
            is_interstate=is_igst,
            subtotal=_d2(inv.subtotal or inv.taxable_amount or grand_total),
            discount=_d2(inv.discount),
            taxable_amount=_d2(inv.taxable_amount or inv.subtotal or grand_total),
            cgst=_d2(inv.cgst),
            sgst=_d2(inv.sgst),
            igst=_d2(inv.igst),
            total_tax=_d2(inv.total_tax),
            round_off=_d2(inv.other_charges),
            grand_total=grand_total,
            amount_paid=amount_paid,
            payment_status=pay_status,
            status="ISSUED",
            notes=notes,
        )
        db.add(sales_doc)
        db.flush()
    else:
        sales_doc.document_type = doc_type_code
        sales_doc.document_number = doc_number
        sales_doc.document_date = (inv.invoice_date or "").strip() or sales_doc.document_date
        sales_doc.due_date = inv.due_date
        sales_doc.party_name = party_name
        sales_doc.party_gstin = inv.customer_gstin_raw or None
        sales_doc.party_address = inv.customer_address_raw or None
        sales_doc.is_interstate = is_igst
        sales_doc.subtotal = _d2(inv.subtotal or inv.taxable_amount or grand_total)
        sales_doc.discount = _d2(inv.discount)
        sales_doc.taxable_amount = _d2(inv.taxable_amount or inv.subtotal or grand_total)
        sales_doc.cgst = _d2(inv.cgst)
        sales_doc.sgst = _d2(inv.sgst)
        sales_doc.igst = _d2(inv.igst)
        sales_doc.total_tax = _d2(inv.total_tax)
        sales_doc.round_off = _d2(inv.other_charges)
        sales_doc.grand_total = grand_total
        sales_doc.payment_status = pay_status
        sales_doc.amount_paid = amount_paid
        sales_doc.notes = notes
        db.query(SalesDocumentItem).filter(SalesDocumentItem.sales_document_id == sales_doc.id).delete()

    if inv.line_items:
        for li in inv.line_items:
            line_tax = _d2(li.tax_amount)
            half_tax = _d2(line_tax / Decimal("2"))
            db.add(
                SalesDocumentItem(
                    sales_document_id=sales_doc.id,
                    line_number=li.line_number or 1,
                    item_name=(li.description or "Item")[:255],
                    hsn_sac=li.hsn_sac,
                    quantity=li.quantity or Decimal("1.000"),
                    unit=li.unit or "PCS",
                    unit_price=_d2(li.unit_price),
                    discount_percent=Decimal("0.00"),
                    tax_rate=_d2(li.tax_rate),
                    taxable_value=_d2(li.line_total - line_tax) if _d2(li.line_total) >= line_tax else _d2(li.line_total),
                    cgst_amount=Decimal("0.00") if is_igst else half_tax,
                    sgst_amount=Decimal("0.00") if is_igst else (line_tax - half_tax),
                    igst_amount=line_tax if is_igst else Decimal("0.00"),
                    line_total=_d2(li.line_total),
                )
            )
    else:
        tax_amt = _d2(inv.total_tax)
        taxable = _d2(inv.taxable_amount or inv.subtotal or grand_total)
        eff_rate = (
            ((tax_amt / taxable) * Decimal("100")).quantize(Decimal("0.01"))
            if taxable > 0 and tax_amt > 0
            else Decimal("0.00")
        )
        db.add(
            SalesDocumentItem(
                sales_document_id=sales_doc.id,
                line_number=1,
                item_name=f"Invoice {doc_number}",
                quantity=Decimal("1.000"),
                unit="NOS",
                unit_price=taxable,
                discount_percent=Decimal("0.00"),
                tax_rate=eff_rate,
                taxable_value=taxable,
                cgst_amount=Decimal("0.00") if is_igst else _d2(inv.cgst),
                sgst_amount=Decimal("0.00") if is_igst else _d2(inv.sgst),
                igst_amount=_d2(inv.igst) if is_igst else Decimal("0.00"),
                line_total=grand_total,
            )
        )
    db.flush()
    return sales_doc


def sync_expense_mirror(
    db: Session,
    org_id: str,
    user_id: str,
    doc: Optional[Document],
    inv: Invoice,
    expense_category: Optional[str] = None,
) -> BusinessExpense:
    """Create or update the [DOC:<id>] BusinessExpense mirror for an approved Purchase / Expense Bill."""
    doc_marker = f"[DOC:{inv.document_id}]"
    expense = (
        db.query(BusinessExpense)
        .filter(
            BusinessExpense.organization_id == org_id,
            BusinessExpense.notes.ilike(f"%{doc_marker}%"),
        )
        .first()
    )
    category = (expense_category or (expense.category if expense else None) or "VENDOR_BILL").strip().upper()
    if category not in VALID_EXPENSE_CATEGORIES:
        category = "VENDOR_BILL"
    grand_total = _d2(inv.grand_total)
    gst_amount = _d2(inv.total_tax)
    taxable = _d2(inv.taxable_amount or inv.subtotal or (grand_total - gst_amount))
    eff_rate = (
        ((gst_amount / taxable) * Decimal("100")).quantize(Decimal("0.01"))
        if taxable > 0 and gst_amount > 0
        else Decimal("0.00")
    )
    vendor_name = (inv.supplier_name_raw or "").strip() or (doc.file_name if doc else "Vendor")
    ref_no = (inv.invoice_number or "").strip() or None
    title = f"{vendor_name} ({ref_no})" if ref_no else vendor_name
    notes = f"Approved Expense Bill from Document: {doc.file_name if doc else title} {doc_marker}"

    if not expense:
        expense = BusinessExpense(
            organization_id=org_id,
            user_id=user_id,
            title=title[:255],
            category=category,
            vendor_name=vendor_name[:255],
            vendor_gstin=inv.supplier_gstin_raw or None,
            expense_date=(inv.invoice_date or "").strip() or "2026-01-01",
            amount=taxable,
            gst_rate=eff_rate,
            gst_amount=gst_amount,
            total_amount=grand_total,
            is_gst_eligible=bool(gst_amount > 0),
            payment_mode="INVOICE",
            reference_no=ref_no,
            notes=notes,
        )
        db.add(expense)
    else:
        expense.title = title[:255]
        expense.category = category
        expense.vendor_name = vendor_name[:255]
        expense.vendor_gstin = inv.supplier_gstin_raw or None
        expense.expense_date = (inv.invoice_date or "").strip() or expense.expense_date
        expense.amount = taxable
        expense.gst_rate = eff_rate
        expense.gst_amount = gst_amount
        expense.total_amount = grand_total
        expense.is_gst_eligible = bool(gst_amount > 0)
        expense.reference_no = ref_no
        expense.notes = notes
    db.flush()
    return expense


@router.get("", response_model=List[ApprovalRequestOut])
def get_approval_requests(
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
    status: Optional[str] = Query("PENDING")
):
    query = db.query(ApprovalRequest).filter(ApprovalRequest.organization_id == auth_ctx.organization_id)
    if status and status != "ALL":
        query = query.filter(ApprovalRequest.status == status)

    requests = query.order_by(desc(ApprovalRequest.created_at)).all()
    return requests


@router.post("/{approval_id}/approve", response_model=ApprovalRequestOut)
def approve_request(
    approval_id: str,
    action_data: ApprovalActionRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Reviewer"])),
    db: Session = Depends(get_db)
):
    req = db.query(ApprovalRequest).filter(
        (ApprovalRequest.id == approval_id) | (ApprovalRequest.document_id == approval_id),
        ApprovalRequest.organization_id == auth_ctx.organization_id
    ).first()

    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")

    bill_type: Optional[str] = None
    if action_data.bill_type is not None and action_data.bill_type.strip() != "":
        bill_type = action_data.bill_type.strip().upper()
        if bill_type not in VALID_BILL_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Invalid bill_type. Expected 'SALES' or 'EXPENSE'."
            )

    already_approved = req.status == "APPROVED"
    req.status = "APPROVED"

    # Mark document as APPROVED (and update document_type when classified)
    doc = db.query(Document).filter(Document.id == req.document_id).first()
    if doc:
        doc.status = "APPROVED"
        if bill_type == "SALES":
            doc.document_type = "Sales Invoice"
        elif bill_type == "EXPENSE":
            doc.document_type = "Expense Bill"

    # Mark invoice as APPROVED & route into Sales Billing or Business Expenses
    inv = db.query(Invoice).filter(Invoice.document_id == req.document_id).first()
    posted_to: Optional[str] = None
    posted_record_id: Optional[str] = None
    doc_marker = f"[DOC:{req.document_id}]"

    if inv:
        inv.status = "APPROVED"

        if bill_type == "SALES":
            posted_to = "billing"
            sales_doc = sync_sales_mirror(
                db=db,
                org_id=auth_ctx.organization_id,
                user_id=auth_ctx.user.id,
                doc=doc,
                inv=inv,
                payment_status=action_data.payment_status,
            )
            posted_record_id = sales_doc.id

        elif bill_type == "EXPENSE":
            posted_to = "expenses"
            expense = sync_expense_mirror(
                db=db,
                org_id=auth_ctx.organization_id,
                user_id=auth_ctx.user.id,
                doc=doc,
                inv=inv,
                expense_category=action_data.expense_category,
            )
            posted_record_id = expense.id

            if not already_approved and inv.supplier_id:
                supplier = db.query(Supplier).filter(Supplier.id == inv.supplier_id).first()
                if supplier:
                    supplier.total_spend += _d2(inv.grand_total)
                    supplier.invoice_count += 1

        else:
            # Backward-compatible legacy behavior when bill_type is omitted
            if not already_approved and inv.supplier_id:
                supplier = db.query(Supplier).filter(Supplier.id == inv.supplier_id).first()
                if supplier:
                    supplier.total_spend += inv.grand_total
                    supplier.invoice_count += 1

    # Record approval history with classification metadata
    comment_text = action_data.comments or action_data.notes or (
        f"Approved as {bill_type.title()} Bill" if bill_type else "Approved by reviewer"
    )
    field_changes = dict(action_data.field_changes or {})
    if bill_type:
        field_changes["bill_type"] = bill_type
    if posted_to:
        field_changes["posted_to"] = posted_to
    if posted_record_id:
        field_changes["posted_record_id"] = posted_record_id

    history = ApprovalHistory(
        approval_request_id=req.id,
        reviewer_id=auth_ctx.user.id,
        action="APPROVE",
        comments=comment_text,
        field_changes=field_changes
    )
    db.add(history)
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="DOCUMENT_APPROVED",
        entity_type="APPROVAL_REQUEST",
        entity_id=req.id,
        details={
            "comments": comment_text,
            "invoice_id": inv.id if inv else None,
            "bill_type": bill_type,
            "posted_to": posted_to,
            "posted_record_id": posted_record_id,
        }
    )

    db.refresh(req)
    return req


@router.post("/{approval_id}/reclassify", response_model=ApprovalRequestOut)
def reclassify_approved_document(
    approval_id: str,
    action_data: ApprovalActionRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Reviewer"])),
    db: Session = Depends(get_db)
):
    """Switch an already-approved document between SALES (Revenue) and EXPENSE (Purchase Bill)."""
    req = db.query(ApprovalRequest).filter(
        (ApprovalRequest.id == approval_id) | (ApprovalRequest.document_id == approval_id),
        ApprovalRequest.organization_id == auth_ctx.organization_id
    ).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")

    if req.status != "APPROVED":
        raise HTTPException(
            status_code=400,
            detail="Only approved documents can be switched between Sales and Purchase/Expense."
        )

    bill_type = (action_data.bill_type or "").strip().upper()
    if bill_type not in VALID_BILL_TYPES:
        raise HTTPException(status_code=400, detail="Invalid bill_type. Expected 'SALES' or 'EXPENSE'.")

    doc = db.query(Document).filter(Document.id == req.document_id).first()
    inv = db.query(Invoice).filter(Invoice.document_id == req.document_id).first()
    prev_doc_type = (doc.document_type if doc else "") or ""
    was_sales = prev_doc_type.lower() == "sales invoice"
    doc_marker = f"[DOC:{req.document_id}]"

    posted_to = "billing" if bill_type == "SALES" else "expenses"
    posted_record_id: Optional[str] = None

    if bill_type == "SALES":
        if doc:
            doc.document_type = "Sales Invoice"
        # Remove any existing Purchase/Expense mirror
        old_exps = db.query(BusinessExpense).filter(
            BusinessExpense.organization_id == auth_ctx.organization_id,
            BusinessExpense.notes.ilike(f"%{doc_marker}%"),
        ).all()
        for oe in old_exps:
            db.delete(oe)

        # Remove previously counted vendor spend if switching from Purchase/Expense -> Sales
        if inv and not was_sales and inv.supplier_id:
            supplier = db.query(Supplier).filter(Supplier.id == inv.supplier_id).first()
            if supplier:
                supplier.total_spend = max(Decimal("0.00"), _d2(supplier.total_spend) - _d2(inv.grand_total))
                supplier.invoice_count = max(0, (supplier.invoice_count or 0) - 1)

        if inv:
            sales_doc = sync_sales_mirror(
                db=db,
                org_id=auth_ctx.organization_id,
                user_id=auth_ctx.user.id,
                doc=doc,
                inv=inv,
                payment_status=action_data.payment_status,
            )
            posted_record_id = sales_doc.id
    else:
        if doc:
            doc.document_type = "Expense Bill"
        # Remove any existing Sales mirror
        old_sales = db.query(SalesDocument).filter(
            SalesDocument.organization_id == auth_ctx.organization_id,
            SalesDocument.notes.ilike(f"%{doc_marker}%"),
        ).all()
        for osd in old_sales:
            db.delete(osd)

        # Add vendor spend if switching from Sales -> Purchase/Expense
        if inv and was_sales and inv.supplier_id:
            supplier = db.query(Supplier).filter(Supplier.id == inv.supplier_id).first()
            if supplier:
                supplier.total_spend = _d2(supplier.total_spend) + _d2(inv.grand_total)
                supplier.invoice_count = (supplier.invoice_count or 0) + 1

        if inv:
            expense = sync_expense_mirror(
                db=db,
                org_id=auth_ctx.organization_id,
                user_id=auth_ctx.user.id,
                doc=doc,
                inv=inv,
                expense_category=action_data.expense_category,
            )
            posted_record_id = expense.id

    comment_text = action_data.comments or (
        f"Reclassified from {'Sales' if was_sales else 'Purchase/Expense'} to {'Sales Bill' if bill_type == 'SALES' else 'Purchase / Expense Bill'}"
    )
    history = ApprovalHistory(
        approval_request_id=req.id,
        reviewer_id=auth_ctx.user.id,
        action="RECLASSIFY",
        comments=comment_text,
        field_changes={
            "bill_type": bill_type,
            "previous_document_type": prev_doc_type,
            "posted_to": posted_to,
            "posted_record_id": posted_record_id,
        },
    )
    db.add(history)
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="DOCUMENT_RECLASSIFIED",
        entity_type="APPROVAL_REQUEST",
        entity_id=req.id,
        details={
            "bill_type": bill_type,
            "previous_document_type": prev_doc_type,
            "posted_to": posted_to,
            "posted_record_id": posted_record_id,
        },
    )

    db.refresh(req)
    return req


@router.post("/{approval_id}/reject", response_model=ApprovalRequestOut)
def reject_request(
    approval_id: str,
    action_data: ApprovalActionRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Reviewer"])),
    db: Session = Depends(get_db)
):
    req = db.query(ApprovalRequest).filter(
        (ApprovalRequest.id == approval_id) | (ApprovalRequest.document_id == approval_id),
        ApprovalRequest.organization_id == auth_ctx.organization_id
    ).first()

    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found")

    req.status = "REJECTED"

    doc = db.query(Document).filter(Document.id == req.document_id).first()
    if doc:
        doc.status = "REJECTED"

    inv = db.query(Invoice).filter(Invoice.document_id == req.document_id).first()
    if inv:
        inv.status = "REJECTED"

    comment_text = action_data.comments or action_data.reason or "Rejected by reviewer"
    history = ApprovalHistory(
        approval_request_id=req.id,
        reviewer_id=auth_ctx.user.id,
        action="REJECT",
        comments=comment_text,
        field_changes=action_data.field_changes or {}
    )
    db.add(history)
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="DOCUMENT_REJECTED",
        entity_type="APPROVAL_REQUEST",
        entity_id=req.id,
        details={"comments": comment_text}
    )

    db.refresh(req)
    return req

