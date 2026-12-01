from decimal import Decimal
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.database.session import get_db
from app.models.all_models import SalesDocument, Invoice, BusinessExpense, Organization
from app.api.deps import AuthenticatedContext, get_current_user_context

router = APIRouter(prefix="/gst", tags=["GST Returns & Profit/Loss"])


@router.get("/summary")
def get_gst_returns_and_pnl(
    month: Optional[str] = Query(None, description="Optional YYYY-MM filter"),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
):
    """
    Aggregates real-time GSTR-1 (Outward Sales), GSTR-2B (Eligible Input Tax Credit),
    GSTR-3B (Net Tax Payable), and Profit & Loss Statement.
    """
    org_id = auth_ctx.organization_id
    org = db.query(Organization).filter(Organization.id == org_id).first()

    # 1. Sales Invoices (Outward Supplies -> GSTR-1)
    sales_q = db.query(SalesDocument).options(joinedload(SalesDocument.items)).filter(
        SalesDocument.organization_id == org_id,
        SalesDocument.document_type.in_(["TAX_INVOICE", "BILL_OF_SUPPLY", "DEBIT_NOTE", "CREDIT_NOTE"]),
        SalesDocument.status != "CANCELLED",
    )
    sales_docs = sales_q.all()
    if month:
        sales_docs = [d for d in sales_docs if str(d.document_date).startswith(month)]

    b2b_sales: List[Dict[str, Any]] = []
    b2c_total = Decimal("0.00")
    b2c_tax = Decimal("0.00")
    outward_taxable = Decimal("0.00")
    outward_cgst = Decimal("0.00")
    outward_sgst = Decimal("0.00")
    outward_igst = Decimal("0.00")
    hsn_map: Dict[str, Dict[str, Any]] = {}

    for doc in sales_docs:
        sign = Decimal("-1") if doc.document_type == "CREDIT_NOTE" else Decimal("1")
        outward_taxable += sign * doc.taxable_amount
        outward_cgst += sign * doc.cgst
        outward_sgst += sign * doc.sgst
        outward_igst += sign * doc.igst

        if doc.party_gstin and len(doc.party_gstin.strip()) >= 15:
            b2b_sales.append({
                "invoice_number": doc.document_number,
                "invoice_date": doc.document_date,
                "customer_name": doc.party_name,
                "customer_gstin": doc.party_gstin,
                "place_of_supply": doc.place_of_supply or "Local",
                "taxable_value": float(doc.taxable_amount),
                "total_tax": float(doc.total_tax),
                "invoice_value": float(doc.grand_total),
                "document_type": doc.document_type,
            })
        else:
            b2c_total += sign * doc.taxable_amount
            b2c_tax += sign * doc.total_tax

        for it in doc.items:
            hsn = it.hsn_sac or "N/A"
            if hsn not in hsn_map:
                hsn_map[hsn] = {
                    "hsn_sac": hsn,
                    "description": it.item_name,
                    "uqc": it.unit,
                    "total_qty": Decimal("0.000"),
                    "taxable_value": Decimal("0.00"),
                    "total_tax": Decimal("0.00"),
                }
            hsn_map[hsn]["total_qty"] += sign * it.quantity
            hsn_map[hsn]["taxable_value"] += sign * it.taxable_value
            hsn_map[hsn]["total_tax"] += sign * (it.cgst_amount + it.sgst_amount + it.igst_amount)

    # 2. Purchase Bills (AI-scanned supplier invoices -> GSTR-2B ITC)
    purchase_invoices = db.query(Invoice).filter(
        Invoice.organization_id == org_id,
        Invoice.status.in_(["APPROVED", "COMPLETED", "PENDING_APPROVAL"]),
    ).all()
    if month:
        purchase_invoices = [inv for inv in purchase_invoices if str(inv.invoice_date).startswith(month)]

    itc_cgst = Decimal("0.00")
    itc_sgst = Decimal("0.00")
    itc_igst = Decimal("0.00")
    purchase_taxable = Decimal("0.00")
    purchase_records: List[Dict[str, Any]] = []

    for inv in purchase_invoices:
        purchase_taxable += inv.taxable_amount
        itc_cgst += inv.cgst
        itc_sgst += inv.sgst
        itc_igst += inv.igst
        purchase_records.append({
            "invoice_number": inv.invoice_number,
            "invoice_date": inv.invoice_date,
            "supplier_name": inv.supplier_name_raw or "Unknown Vendor",
            "supplier_gstin": inv.supplier_gstin_raw or "Unregistered",
            "taxable_value": float(inv.taxable_amount),
            "itc_eligible": float(inv.total_tax),
            "grand_total": float(inv.grand_total),
            "status": inv.status,
        })

    # 3. GST Eligible Business Expenses (adds to ITC)
    expenses = db.query(BusinessExpense).filter(
        BusinessExpense.organization_id == org_id
    ).all()
    if month:
        expenses = [e for e in expenses if str(e.expense_date).startswith(month)]

    total_expenses_base = Decimal("0.00")
    expense_itc = Decimal("0.00")
    for e in expenses:
        total_expenses_base += e.amount
        if e.is_gst_eligible and e.gst_amount > 0:
            expense_itc += e.gst_amount
            itc_cgst += e.gst_amount / Decimal("2")
            itc_sgst += e.gst_amount / Decimal("2")

    total_outward_tax = outward_cgst + outward_sgst + outward_igst
    total_itc = itc_cgst + itc_sgst + itc_igst
    net_gst_payable = max(Decimal("0.00"), total_outward_tax - total_itc)
    excess_itc_credit = max(Decimal("0.00"), total_itc - total_outward_tax)

    # Profit & Loss Summary (Sales revenue vs Purchase & Expenses)
    total_revenue = outward_taxable
    total_costs = purchase_taxable + total_expenses_base
    net_profit = total_revenue - total_costs

    return {
        "organization_name": org.legal_name or org.name if org else "Your Business",
        "gstin": org.gstin if org and org.gstin else "Not Configured",
        "period": month or "All Periods",
        "gstr1": {
            "total_sales_invoices": len(sales_docs),
            "b2b_count": len(b2b_sales),
            "b2b_invoices": b2b_sales,
            "b2c_taxable": float(b2c_total),
            "b2c_tax": float(b2c_tax),
            "total_taxable_outward": float(outward_taxable),
            "cgst": float(outward_cgst),
            "sgst": float(outward_sgst),
            "igst": float(outward_igst),
            "total_outward_tax": float(total_outward_tax),
            "hsn_summary": [
                {
                    "hsn_sac": v["hsn_sac"],
                    "description": v["description"],
                    "uqc": v["uqc"],
                    "total_qty": float(v["total_qty"]),
                    "taxable_value": float(v["taxable_value"]),
                    "total_tax": float(v["total_tax"]),
                }
                for v in hsn_map.values()
            ],
        },
        "gstr2b": {
            "purchase_bill_count": len(purchase_records),
            "purchase_records": purchase_records,
            "expense_itc": float(expense_itc),
            "cgst_itc": float(itc_cgst),
            "sgst_itc": float(itc_sgst),
            "igst_itc": float(itc_igst),
            "total_itc_available": float(total_itc),
        },
        "gstr3b": {
            "outward_tax_liability": float(total_outward_tax),
            "input_tax_credit_claimed": float(total_itc),
            "net_gst_payable": float(net_gst_payable),
            "excess_itc_carryforward": float(excess_itc_credit),
        },
        "profit_and_loss": {
            "total_sales_revenue": float(total_revenue),
            "purchase_bills_cost": float(purchase_taxable),
            "operating_expenses": float(total_expenses_base),
            "total_costs": float(total_costs),
            "net_profit": float(net_profit),
        },
    }
