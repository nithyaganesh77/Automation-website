from decimal import Decimal
import uuid

from app.models.all_models import (
    ApprovalRequest,
    BusinessExpense,
    Document,
    Invoice,
    InvoiceLineItem,
    SalesDocument,
    Supplier,
)


def _create_pending_invoice_doc(db_session, org_id, user_id, inv_no, supplier_name, customer_name, grand_total, total_tax):
    suffix = uuid.uuid4().hex[:8]
    supplier = Supplier(
        organization_id=org_id,
        name=supplier_name,
        gstin="33AAJCT0367K1Z6",
        total_spend=Decimal("0.00"),
        invoice_count=0,
    )
    db_session.add(supplier)
    db_session.flush()

    doc = Document(
        organization_id=org_id,
        user_id=user_id,
        file_name=f"bill_{suffix}.pdf",
        file_path=f"storage/uploads/bill_{suffix}.pdf",
        file_size=1024,
        mime_type="application/pdf",
        file_hash_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
        status="NEEDS_REVIEW",
        document_type="Other",
    )
    db_session.add(doc)
    db_session.flush()

    taxable = Decimal(str(grand_total)) - Decimal(str(total_tax))
    half_tax = (Decimal(str(total_tax)) / Decimal("2")).quantize(Decimal("0.01"))
    inv = Invoice(
        document_id=doc.id,
        organization_id=org_id,
        invoice_number=inv_no,
        invoice_date="2026-12-17",
        supplier_id=supplier.id,
        supplier_name_raw=supplier_name,
        supplier_gstin_raw="33AAJCT0367K1Z6",
        customer_name_raw=customer_name,
        customer_gstin_raw="33AAICI3331D1Z3",
        subtotal=taxable,
        taxable_amount=taxable,
        cgst=half_tax,
        sgst=Decimal(str(total_tax)) - half_tax,
        igst=Decimal("0.00"),
        total_tax=Decimal(str(total_tax)),
        grand_total=Decimal(str(grand_total)),
        status="PENDING_APPROVAL",
    )
    db_session.add(inv)
    db_session.flush()
    db_session.add(
        InvoiceLineItem(
            invoice_id=inv.id,
            line_number=1,
            description="Sample Service",
            quantity=Decimal("1.000"),
            unit="NOS",
            unit_price=taxable,
            tax_rate=Decimal("18.00"),
            tax_amount=Decimal(str(total_tax)),
            line_total=Decimal(str(grand_total)),
        )
    )
    req = ApprovalRequest(
        document_id=doc.id,
        invoice_id=inv.id,
        organization_id=org_id,
        status="PENDING",
        priority="NORMAL",
    )
    db_session.add(req)
    db_session.commit()
    return doc, inv, supplier, req


def test_approve_as_sales_routes_to_billing_without_vendor_spend(client, test_org_and_admin, db_session):
    org = test_org_and_admin["org"]
    user = test_org_and_admin["user"]
    hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    doc, inv, supplier, req = _create_pending_invoice_doc(
        db_session, org.id, user.id, "SAL-2026-001", "My Company", "Acme Client", 11800.00, 1800.00
    )

    bad = client.post(f"/api/v1/approvals/{req.id}/approve", json={"bill_type": "UNKNOWN"}, headers=hdr)
    assert bad.status_code == 400

    res = client.post(
        f"/api/v1/approvals/{req.id}/approve",
        json={"bill_type": "SALES", "payment_status": "PAID", "comments": "Verified revenue bill"},
        headers=hdr,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "APPROVED"
    assert body["document"]["document_type"] == "Sales Invoice"
    assert body["history"][0]["field_changes"]["bill_type"] == "SALES"
    assert body["history"][0]["field_changes"]["posted_to"] == "billing"

    sales_docs = db_session.query(SalesDocument).filter(
        SalesDocument.organization_id == org.id,
        SalesDocument.notes.ilike(f"%[DOC:{doc.id}]%"),
    ).all()
    assert len(sales_docs) == 1
    assert sales_docs[0].document_type == "TAX_INVOICE"
    assert sales_docs[0].party_name == "Acme Client"
    assert sales_docs[0].payment_status == "PAID"
    assert float(sales_docs[0].grand_total) == 11800.0

    # Sales bill must NOT inflate vendor spend
    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 0.0
    assert supplier.invoice_count == 0

    # Re-approving is idempotent (no duplicate SalesDocument)
    res2 = client.post(
        f"/api/v1/approvals/{doc.id}/approve",
        json={"bill_type": "SALES", "comments": "Retry"},
        headers=hdr,
    )
    assert res2.status_code == 200
    assert db_session.query(SalesDocument).filter(
        SalesDocument.organization_id == org.id,
        SalesDocument.notes.ilike(f"%[DOC:{doc.id}]%"),
    ).count() == 1

    # Sales Invoice must NOT show up in /reports/expenses
    exp_report = client.get("/api/v1/reports/expenses", headers=hdr)
    assert exp_report.status_code == 200
    assert exp_report.json() == []


def test_approve_as_expense_routes_to_expenses_and_updates_supplier(client, test_org_and_admin, db_session):
    org = test_org_and_admin["org"]
    user = test_org_and_admin["user"]
    hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    doc, inv, supplier, req = _create_pending_invoice_doc(
        db_session, org.id, user.id, "CBE/26-27/A 862", "Tomson Electronics", "Intellekt Genie", 6232.00, 950.66
    )

    res = client.post(
        f"/api/v1/approvals/{doc.id}/approve",
        json={"bill_type": "EXPENSE", "expense_category": "OFFICE_SUPPLIES", "comments": "Hardware purchase"},
        headers=hdr,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["document"]["document_type"] == "Expense Bill"
    assert body["history"][0]["field_changes"]["bill_type"] == "EXPENSE"
    assert body["history"][0]["field_changes"]["posted_to"] == "expenses"

    exps = db_session.query(BusinessExpense).filter(
        BusinessExpense.organization_id == org.id,
        BusinessExpense.notes.ilike(f"%[DOC:{doc.id}]%"),
    ).all()
    assert len(exps) == 1
    assert exps[0].category == "OFFICE_SUPPLIES"
    assert exps[0].vendor_name == "Tomson Electronics"
    assert exps[0].is_gst_eligible is True
    assert float(exps[0].total_amount) == 6232.0

    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 6232.0
    assert supplier.invoice_count == 1

    # Re-approving does not duplicate BusinessExpense or double-count Supplier spend
    client.post(f"/api/v1/approvals/{req.id}/approve", json={"bill_type": "EXPENSE"}, headers=hdr)
    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 6232.0
    assert supplier.invoice_count == 1
    assert db_session.query(BusinessExpense).filter(
        BusinessExpense.organization_id == org.id,
        BusinessExpense.notes.ilike(f"%[DOC:{doc.id}]%"),
    ).count() == 1

    # /reports/expenses counts the expense bill ONCE (no double counting between Invoice and [DOC:...] BusinessExpense)
    exp_report = client.get("/api/v1/reports/expenses", headers=hdr)
    assert exp_report.status_code == 200
    items = exp_report.json()
    assert len(items) == 1
    assert float(items[0]["total_amount"]) == 6232.0
    assert items[0]["invoice_count"] == 1


def test_reclassify_sales_purchase_and_edit_invoice_and_field_sync(client, test_org_and_admin, db_session):
    from app.models.all_models import ExtractedField

    org = test_org_and_admin["org"]
    user = test_org_and_admin["user"]
    hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    doc, inv, supplier, req = _create_pending_invoice_doc(
        db_session, org.id, user.id, "INV-SWITCH-01", "Tomson Electronics", "Intellekt Genie", 6232.00, 950.66
    )
    ef = ExtractedField(
        document_id=doc.id,
        field_name="po_number",
        field_value="047",
        confidence=0.80,
        source_page=1,
    )
    db_session.add(ef)
    db_session.commit()

    # 1. Approve initially as SALES
    r1 = client.post(
        f"/api/v1/approvals/{doc.id}/approve",
        json={"bill_type": "SALES", "payment_status": "UNPAID"},
        headers=hdr,
    )
    assert r1.status_code == 200
    assert db_session.query(SalesDocument).filter(SalesDocument.notes.ilike(f"%[DOC:{doc.id}]%")).count() == 1
    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 0.0

    # 2. Switch APPROVED document SALES -> EXPENSE (Purchase)
    r2 = client.post(
        f"/api/v1/approvals/{doc.id}/reclassify",
        json={"bill_type": "EXPENSE", "expense_category": "OFFICE_SUPPLIES"},
        headers=hdr,
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["document"]["document_type"] == "Expense Bill"
    assert db_session.query(SalesDocument).filter(SalesDocument.notes.ilike(f"%[DOC:{doc.id}]%")).count() == 0
    assert db_session.query(BusinessExpense).filter(BusinessExpense.notes.ilike(f"%[DOC:{doc.id}]%")).count() == 1
    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 6232.0
    assert supplier.invoice_count == 1

    # 3. Edit invoice line items + grand_total and verify Expense mirror & supplier spend delta sync
    edit_res = client.patch(
        f"/api/v1/invoices/{inv.id}",
        json={
            "grand_total": 7000.00,
            "line_items": [
                {
                    "line_number": 1,
                    "description": "Updated Arduino Kit",
                    "hsn_sac": "84733020",
                    "quantity": 2,
                    "unit": "NOS",
                    "unit_price": 3000,
                    "discount": 0,
                    "tax_rate": 18,
                    "tax_amount": 1000,
                    "line_total": 7000,
                }
            ],
        },
        headers=hdr,
    )
    assert edit_res.status_code == 200, edit_res.text
    assert edit_res.json()["line_items"][0]["description"] == "Updated Arduino Kit"
    exp = db_session.query(BusinessExpense).filter(BusinessExpense.notes.ilike(f"%[DOC:{doc.id}]%")).first()
    assert float(exp.total_amount) == 7000.0
    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 7000.0

    # 4. Edit arbitrary extracted field inline
    ef_res = client.patch(
        f"/api/v1/documents/{doc.id}/fields/{ef.id}",
        json={"field_value": "LPO-047-VERIFIED"},
        headers=hdr,
    )
    assert ef_res.status_code == 200, ef_res.text
    assert ef_res.json()["field_value"] == "LPO-047-VERIFIED"
    assert ef_res.json()["is_corrected"] is True
    assert ef_res.json()["confidence"] == 1.0

    # 5. Switch EXPENSE -> SALES and verify BusinessExpense deleted, SalesDocument recreated with updated total, vendor spend back to 0
    r3 = client.post(
        f"/api/v1/approvals/{doc.id}/reclassify",
        json={"bill_type": "SALES", "payment_status": "PAID"},
        headers=hdr,
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["document"]["document_type"] == "Sales Invoice"
    assert db_session.query(BusinessExpense).filter(BusinessExpense.notes.ilike(f"%[DOC:{doc.id}]%")).count() == 0
    sd = db_session.query(SalesDocument).filter(SalesDocument.notes.ilike(f"%[DOC:{doc.id}]%")).first()
    assert sd is not None
    assert float(sd.grand_total) == 7000.0
    assert sd.payment_status == "PAID"
    db_session.refresh(supplier)
    assert float(supplier.total_spend) == 0.0
    assert supplier.invoice_count == 0

