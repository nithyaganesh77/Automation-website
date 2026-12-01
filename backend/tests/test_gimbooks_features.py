def test_gimbooks_full_business_workflow(client, test_org_and_admin):
    """
    End-to-end verification of all GimBooks modules integrated into DocuMind:
    1. Inventory item creation & stock adjustment
    2. Party Khata (Customer creation & payment ledger)
    3. Quotation -> GST Tax Invoice conversion, stock auto-deduction, E-Way Bill & E-Invoice IRN
    4. Business Expense recording with GST ITC
    5. GSTR-1, GSTR-2B, GSTR-3B & Profit/Loss live aggregation
    """
    token = test_org_and_admin["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create Inventory Item
    inv_resp = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "name": "HP LaserJet Pro Printer",
            "hsn_sac": "8443",
            "unit": "PCS",
            "item_type": "GOODS",
            "sale_price": 10000,
            "purchase_price": 7500,
            "tax_rate": 18,
            "current_stock": 20,
            "low_stock_threshold": 5,
        },
    )
    assert inv_resp.status_code == 200
    item_id = inv_resp.json()["id"]

    # Adjust stock +5 -> 25
    adj_resp = client.post(
        f"/api/v1/inventory/{item_id}/adjust-stock",
        headers=headers,
        json={"adjustment": 5, "reason": "Restock"},
    )
    assert adj_resp.status_code == 200
    assert float(adj_resp.json()["current_stock"]) == 25.0

    # 2. Create Customer in Party Khata
    party_resp = client.post(
        "/api/v1/parties",
        headers=headers,
        json={
            "name": "Apex Retail Pvt Ltd",
            "party_type": "CUSTOMER",
            "gstin": "29ABCDE1234F1Z5",
            "phone": "9876543210",
            "state": "Karnataka",
            "opening_balance": 0,
        },
    )
    assert party_resp.status_code == 200
    party_id = party_resp.json()["id"]

    # 3. Create GST Tax Invoice (2 units @ 10,000 + 18% GST = 23,600; 10,000 paid -> 13,600 due)
    bill_resp = client.post(
        "/api/v1/billing",
        headers=headers,
        json={
            "document_type": "TAX_INVOICE",
            "document_date": "2026-12-01",
            "party_id": party_id,
            "party_name": "Apex Retail Pvt Ltd",
            "party_gstin": "29ABCDE1234F1Z5",
            "party_state": "Karnataka",
            "is_interstate": False,
            "amount_paid": 10000,
            "payment_mode": "UPI",
            "items": [
                {
                    "inventory_item_id": item_id,
                    "item_name": "HP LaserJet Pro Printer",
                    "hsn_sac": "8443",
                    "quantity": 2,
                    "unit": "PCS",
                    "unit_price": 10000,
                    "tax_rate": 18,
                }
            ],
        },
    )
    assert bill_resp.status_code == 200
    bill = bill_resp.json()
    assert float(bill["taxable_amount"]) == 20000.0
    assert float(bill["cgst"]) == 1800.0
    assert float(bill["sgst"]) == 1800.0
    assert float(bill["grand_total"]) == 23600.0
    assert bill["payment_status"] == "PARTIAL"

    # Verify stock auto-deducted (25 - 2 = 23)
    inv_list = client.get("/api/v1/inventory", headers=headers).json()
    assert float(inv_list[0]["current_stock"]) == 23.0

    # Verify Party Khata balance updated (+13,600 receivable)
    stmt = client.get(f"/api/v1/parties/{party_id}/statement", headers=headers).json()
    assert float(stmt["party"]["current_balance"]) == 13600.0

    # Record Payment In (3,600) -> balance should become 10,000
    pay_resp = client.post(
        f"/api/v1/parties/{party_id}/transactions",
        headers=headers,
        json={"transaction_type": "PAYMENT_IN", "amount": 3600, "payment_mode": "UPI"},
    )
    assert pay_resp.status_code == 200
    stmt2 = client.get(f"/api/v1/parties/{party_id}/statement", headers=headers).json()
    assert float(stmt2["party"]["current_balance"]) == 10000.0

    # Generate E-Way Bill & E-Invoice IRN on Tax Invoice
    ewb_resp = client.post(
        f"/api/v1/billing/{bill['id']}/eway-bill",
        headers=headers,
        json={
            "transporter_name": "VRL Logistics",
            "vehicle_number": "KA01AB9999",
            "transport_mode": "ROAD",
            "from_pincode": "560001",
            "to_pincode": "400001",
        },
    )
    assert ewb_resp.status_code == 200
    assert ewb_resp.json()["ewb_number"] is not None

    irn_resp = client.post(f"/api/v1/billing/{bill['id']}/e-invoice", headers=headers)
    assert irn_resp.status_code == 200
    assert len(irn_resp.json()["irn_number"]) == 64

    ewb_json_resp = client.get(f"/api/v1/billing/{bill['id']}/eway-json", headers=headers)
    assert ewb_json_resp.status_code == 200
    assert ewb_json_resp.json()["billLists"][0]["docNo"] == bill["document_number"]

    # Create Quotation & convert to Tax Invoice
    quote_resp = client.post(
        "/api/v1/billing",
        headers=headers,
        json={
            "document_type": "QUOTATION",
            "document_date": "2026-12-01",
            "party_name": "Walk-in Buyer",
            "items": [{"item_name": "Consulting", "hsn_sac": "9983", "quantity": 1, "unit": "HRS", "unit_price": 5000, "tax_rate": 18}],
        },
    )
    assert quote_resp.status_code == 200
    conv_resp = client.post(f"/api/v1/billing/{quote_resp.json()['id']}/convert", headers=headers)
    assert conv_resp.status_code == 200
    assert conv_resp.json()["document_type"] == "TAX_INVOICE"

    # 4. Record Business Expense with GST ITC (2,000 + 18% GST = 360 ITC)
    exp_resp = client.post(
        "/api/v1/expenses",
        headers=headers,
        json={
            "title": "Office Internet & Broadband",
            "category": "UTILITIES",
            "vendor_name": "ACT Fibernet",
            "expense_date": "2026-12-01",
            "amount": 2000,
            "gst_rate": 18,
            "is_gst_eligible": True,
            "payment_mode": "UPI",
        },
    )
    assert exp_resp.status_code == 200
    assert float(exp_resp.json()["gst_amount"]) == 360.0

    # 5. Verify GSTR-1 / GSTR-2B / GSTR-3B & Profit/Loss Summary
    gst_resp = client.get("/api/v1/gst/summary?month=2026-12", headers=headers)
    assert gst_resp.status_code == 200
    gst = gst_resp.json()
    assert gst["gstr1"]["b2b_count"] == 1
    assert gst["gstr2b"]["expense_itc"] == 360.0
    assert gst["gstr3b"]["outward_tax_liability"] > 0
    assert gst["profit_and_loss"]["operating_expenses"] == 2000.0
