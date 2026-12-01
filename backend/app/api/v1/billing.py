import hashlib
from typing import List, Optional
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc

from app.database.session import get_db
from app.models.all_models import (
    SalesDocument,
    SalesDocumentItem,
    InventoryItem,
    Party,
    PartyTransaction,
    Organization,
)
from app.schemas.gimbooks import (
    SalesDocumentCreate,
    SalesDocumentOut,
    EWayBillGenerateRequest,
)
from app.api.deps import AuthenticatedContext, get_current_user_context
from app.services.audit_service import AuditService

router = APIRouter(prefix="/billing", tags=["GST Billing & E-Way Bill"])

DOC_PREFIX_MAP = {
    "TAX_INVOICE": "INV",
    "QUOTATION": "QTN",
    "PROFORMA_INVOICE": "PI",
    "DELIVERY_CHALLAN": "DC",
    "PURCHASE_ORDER": "PO",
    "CREDIT_NOTE": "CN",
    "DEBIT_NOTE": "DN",
    "BILL_OF_SUPPLY": "BOS",
}


def _round2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _next_doc_number(db: Session, org_id: str, doc_type: str) -> str:
    prefix = DOC_PREFIX_MAP.get(doc_type, "DOC")
    year = datetime.now(timezone.utc).strftime("%Y")
    count = db.query(SalesDocument).filter(
        SalesDocument.organization_id == org_id,
        SalesDocument.document_type == doc_type,
    ).count()
    return f"{prefix}-{year}-{count + 1:04d}"


@router.get("", response_model=List[SalesDocumentOut])
def list_sales_documents(
    document_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    query = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.organization_id == auth_ctx.organization_id
    )
    if document_type and document_type != "ALL":
        query = query.filter(SalesDocument.document_type == document_type)
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            (SalesDocument.document_number.ilike(pattern))
            | (SalesDocument.party_name.ilike(pattern))
            | (SalesDocument.party_gstin.ilike(pattern))
        )
    return query.order_by(desc(SalesDocument.created_at)).all()


@router.get("/{doc_id}", response_model=SalesDocumentOut)
def get_sales_document(
    doc_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    doc = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.id == doc_id,
        SalesDocument.organization_id == auth_ctx.organization_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Billing document not found.")
    return doc


@router.post("", response_model=SalesDocumentOut)
def create_sales_document(
    req: SalesDocumentCreate,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    if not req.items:
        raise HTTPException(status_code=400, detail="Please add at least one product or service item.")

    doc_num = req.document_number or _next_doc_number(db, auth_ctx.organization_id, req.document_type)

    # Server-side exact Decimal GST calculations
    subtotal = Decimal("0.00")
    total_cgst = Decimal("0.00")
    total_sgst = Decimal("0.00")
    total_igst = Decimal("0.00")
    line_models: List[SalesDocumentItem] = []

    is_bill_of_supply = req.document_type == "BILL_OF_SUPPLY"

    for idx, line in enumerate(req.items, start=1):
        gross = line.quantity * line.unit_price
        disc_amt = _round2(gross * (line.discount_percent / Decimal("100")))
        taxable = _round2(gross - disc_amt)

        eff_tax_rate = Decimal("0.00") if is_bill_of_supply else line.tax_rate
        line_tax = _round2(taxable * (eff_tax_rate / Decimal("100")))

        if req.is_interstate:
            igst_amt = line_tax
            cgst_amt = Decimal("0.00")
            sgst_amt = Decimal("0.00")
        else:
            igst_amt = Decimal("0.00")
            cgst_amt = _round2(line_tax / Decimal("2"))
            sgst_amt = line_tax - cgst_amt

        line_total = _round2(taxable + cgst_amt + sgst_amt + igst_amt)

        subtotal += taxable
        total_cgst += cgst_amt
        total_sgst += sgst_amt
        total_igst += igst_amt

        line_models.append(
            SalesDocumentItem(
                inventory_item_id=line.inventory_item_id,
                line_number=idx,
                item_name=line.item_name,
                hsn_sac=line.hsn_sac,
                quantity=line.quantity,
                unit=line.unit,
                unit_price=line.unit_price,
                discount_percent=line.discount_percent,
                tax_rate=eff_tax_rate,
                taxable_value=taxable,
                cgst_amount=cgst_amt,
                sgst_amount=sgst_amt,
                igst_amount=igst_amt,
                line_total=line_total,
            )
        )

        # Deduct stock for Tax Invoice / Delivery Challan if linked to Inventory goods
        if line.inventory_item_id and req.document_type in ["TAX_INVOICE", "BILL_OF_SUPPLY", "DELIVERY_CHALLAN"]:
            inv_item = db.query(InventoryItem).filter(
                InventoryItem.id == line.inventory_item_id,
                InventoryItem.organization_id == auth_ctx.organization_id,
            ).first()
            if inv_item and inv_item.item_type == "GOODS":
                inv_item.current_stock = max(Decimal("0.000"), inv_item.current_stock - line.quantity)

    taxable_amount = max(Decimal("0.00"), _round2(subtotal - req.discount))
    total_tax = _round2(total_cgst + total_sgst + total_igst)
    raw_grand = taxable_amount + total_tax
    rounded_grand = raw_grand.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    round_off = _round2(rounded_grand - raw_grand)
    grand_total = _round2(rounded_grand)

    amount_paid = min(req.amount_paid, grand_total)
    if amount_paid >= grand_total and grand_total > 0:
        pay_status = "PAID"
    elif amount_paid > 0:
        pay_status = "PARTIAL"
    else:
        pay_status = "UNPAID"

    sales_doc = SalesDocument(
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        document_type=req.document_type,
        document_number=doc_num,
        document_date=req.document_date,
        due_date=req.due_date,
        party_id=req.party_id,
        party_name=req.party_name,
        party_gstin=req.party_gstin,
        party_address=req.party_address,
        party_state=req.party_state,
        party_phone=req.party_phone,
        place_of_supply=req.place_of_supply or req.party_state,
        is_interstate=req.is_interstate,
        subtotal=_round2(subtotal),
        discount=_round2(req.discount),
        taxable_amount=taxable_amount,
        cgst=_round2(total_cgst),
        sgst=_round2(total_sgst),
        igst=_round2(total_igst),
        total_tax=total_tax,
        round_off=round_off,
        grand_total=grand_total,
        amount_paid=amount_paid,
        payment_status=pay_status,
        status="ISSUED",
        notes=req.notes,
        terms=req.terms,
    )
    sales_doc.items = line_models
    db.add(sales_doc)
    db.flush()

    # Post to Party Khata Ledger automatically for Sales Tax Invoices / Bills of Supply
    if req.party_id and req.document_type in ["TAX_INVOICE", "BILL_OF_SUPPLY", "DEBIT_NOTE"]:
        party = db.query(Party).filter(
            Party.id == req.party_id,
            Party.organization_id == auth_ctx.organization_id,
        ).first()
        if party:
            balance_due = grand_total - amount_paid
            party.current_balance = party.current_balance + balance_due
            db.add(
                PartyTransaction(
                    organization_id=auth_ctx.organization_id,
                    party_id=party.id,
                    transaction_type="SALE_INVOICE",
                    amount=grand_total,
                    payment_mode="INVOICE",
                    reference_number=doc_num,
                    sales_document_id=sales_doc.id,
                    transaction_date=req.document_date,
                    notes=f"{req.document_type.replace('_', ' ').title()} {doc_num}",
                )
            )
            if amount_paid > 0:
                db.add(
                    PartyTransaction(
                        organization_id=auth_ctx.organization_id,
                        party_id=party.id,
                        transaction_type="PAYMENT_IN",
                        amount=amount_paid,
                        payment_mode=req.payment_mode or "UPI",
                        reference_number=doc_num,
                        sales_document_id=sales_doc.id,
                        transaction_date=req.document_date,
                        notes=f"Initial payment on {doc_num}",
                    )
                )

    db.commit()
    db.refresh(sales_doc)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="SALES_DOCUMENT_CREATED",
        entity_type="SALES_DOCUMENT",
        entity_id=sales_doc.id,
        details={"type": sales_doc.document_type, "number": sales_doc.document_number, "total": str(sales_doc.grand_total)},
    )
    return sales_doc


@router.post("/{doc_id}/convert", response_model=SalesDocumentOut)
def convert_to_tax_invoice(
    doc_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """One-click convert Quotation / Proforma Invoice / Delivery Challan into a GST Tax Invoice."""
    source = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.id == doc_id,
        SalesDocument.organization_id == auth_ctx.organization_id,
    ).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source document not found.")
    if source.document_type == "TAX_INVOICE":
        raise HTTPException(status_code=400, detail="Document is already a GST Tax Invoice.")

    new_num = _next_doc_number(db, auth_ctx.organization_id, "TAX_INVOICE")
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    inv = SalesDocument(
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        document_type="TAX_INVOICE",
        document_number=new_num,
        document_date=today_str,
        due_date=source.due_date,
        party_id=source.party_id,
        party_name=source.party_name,
        party_gstin=source.party_gstin,
        party_address=source.party_address,
        party_state=source.party_state,
        party_phone=source.party_phone,
        place_of_supply=source.place_of_supply,
        is_interstate=source.is_interstate,
        subtotal=source.subtotal,
        discount=source.discount,
        taxable_amount=source.taxable_amount,
        cgst=source.cgst,
        sgst=source.sgst,
        igst=source.igst,
        total_tax=source.total_tax,
        round_off=source.round_off,
        grand_total=source.grand_total,
        amount_paid=Decimal("0.00"),
        payment_status="UNPAID",
        status="ISSUED",
        converted_from_id=source.id,
        notes=source.notes,
        terms=source.terms,
    )
    inv.items = [
        SalesDocumentItem(
            inventory_item_id=it.inventory_item_id,
            line_number=it.line_number,
            item_name=it.item_name,
            hsn_sac=it.hsn_sac,
            quantity=it.quantity,
            unit=it.unit,
            unit_price=it.unit_price,
            discount_percent=it.discount_percent,
            tax_rate=it.tax_rate,
            taxable_value=it.taxable_value,
            cgst_amount=it.cgst_amount,
            sgst_amount=it.sgst_amount,
            igst_amount=it.igst_amount,
            line_total=it.line_total,
        )
        for it in source.items
    ]
    source.status = "CONVERTED"
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/{doc_id}/eway-bill", response_model=SalesDocumentOut)
def generate_eway_bill(
    doc_id: str,
    req: EWayBillGenerateRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """
    Generate E-Way Bill Part A + Part B with PIN-based distance calculation
    and statutory validity (1 day per 200 km).
    """
    doc = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.id == doc_id,
        SalesDocument.organization_id == auth_ctx.organization_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    # Calculate approximate PIN-to-PIN distance if not specified
    dist = req.distance_km
    if not dist or dist <= 0:
        try:
            p1 = int(req.from_pincode[:3])
            p2 = int(req.to_pincode[:3])
            dist = max(15, abs(p1 - p2) * 12)
        except Exception:
            dist = 50

    # Generate 12-digit E-Way Bill Reference No.
    digest = hashlib.sha256(f"{doc.id}:{req.from_pincode}:{req.to_pincode}".encode()).hexdigest()
    numeric_hash = int(digest[:12], 16) % 900000000000 + 100000000000
    now = datetime.now(timezone.utc)
    validity_days = max(1, (dist // 200) + 1)

    doc.ewb_number = str(numeric_hash)
    doc.ewb_date = now.strftime("%Y-%m-%d %H:%M")
    doc.ewb_valid_upto = (now + timedelta(days=validity_days)).strftime("%Y-%m-%d 23:59")
    doc.transporter_name = req.transporter_name
    doc.vehicle_number = req.vehicle_number.upper() if req.vehicle_number else None
    doc.transport_mode = req.transport_mode
    doc.distance_km = dist
    doc.from_pincode = req.from_pincode
    doc.to_pincode = req.to_pincode

    db.commit()
    db.refresh(doc)
    return doc


@router.post("/{doc_id}/e-invoice", response_model=SalesDocumentOut)
def generate_e_invoice(
    doc_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """Generate GST IRP E-Invoice IRN (64-char SHA-256) and Acknowledgement Details."""
    doc = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.id == doc_id,
        SalesDocument.organization_id == auth_ctx.organization_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    org = db.query(Organization).filter(Organization.id == auth_ctx.organization_id).first()
    seller_gstin = (org.gstin if org and org.gstin else "29AAAAA0000A1Z5")
    irn_hash = hashlib.sha256(f"{seller_gstin}|{doc.document_number}|{doc.document_date}|{doc.grand_total}".encode()).hexdigest()
    now = datetime.now(timezone.utc)

    doc.irn_number = irn_hash
    doc.ack_number = str(int(irn_hash[:10], 16) % 90000000000 + 10000000000)
    doc.ack_date = now.strftime("%Y-%m-%d %H:%M:%S")
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{doc_id}/eway-json")
def export_eway_bill_json(
    doc_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """Returns NIC GST Portal compatible E-Way Bill JSON payload."""
    doc = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.id == doc_id,
        SalesDocument.organization_id == auth_ctx.organization_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    org = db.query(Organization).filter(Organization.id == auth_ctx.organization_id).first()
    return {
        "version": "1.0.0421",
        "billLists": [
            {
                "supplyType": "O",
                "subSupplyType": "1",
                "docType": "INV" if doc.document_type == "TAX_INVOICE" else "CHL",
                "docNo": doc.document_number,
                "docDate": doc.document_date,
                "fromGstin": org.gstin if org and org.gstin else "URP",
                "fromTrdName": org.legal_name or org.name if org else "Seller",
                "fromPincode": int(doc.from_pincode) if doc.from_pincode and doc.from_pincode.isdigit() else 560001,
                "toGstin": doc.party_gstin or "URP",
                "toTrdName": doc.party_name,
                "toPincode": int(doc.to_pincode) if doc.to_pincode and doc.to_pincode.isdigit() else 400001,
                "totalValue": float(doc.taxable_amount),
                "cgstValue": float(doc.cgst),
                "sgstValue": float(doc.sgst),
                "igstValue": float(doc.igst),
                "totInvValue": float(doc.grand_total),
                "transMode": "1" if doc.transport_mode == "ROAD" else "2",
                "transDistance": doc.distance_km or 50,
                "transporterName": doc.transporter_name or "",
                "vehicleNo": doc.vehicle_number or "",
                "itemList": [
                    {
                        "productName": it.item_name,
                        "hsnCode": int(it.hsn_sac) if it.hsn_sac and it.hsn_sac.isdigit() else 9983,
                        "quantity": float(it.quantity),
                        "qtyUnit": it.unit,
                        "taxableAmount": float(it.taxable_value),
                        "sgstRate": float(it.tax_rate / 2) if not doc.is_interstate else 0.0,
                        "cgstRate": float(it.tax_rate / 2) if not doc.is_interstate else 0.0,
                        "igstRate": float(it.tax_rate) if doc.is_interstate else 0.0,
                    }
                    for it in doc.items
                ],
            }
        ],
    }


@router.delete("/{doc_id}")
def delete_sales_document(
    doc_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    doc = db.query(SalesDocument).filter(
        SalesDocument.id == doc_id,
        SalesDocument.organization_id == auth_ctx.organization_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    db.delete(doc)
    db.commit()
    return {"status": "deleted", "id": doc_id}
