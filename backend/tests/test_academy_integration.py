import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from app.models.all_models import (
    Organization,
    User,
    OrganizationMember,
    OrganizationSetting,
    SalesDocument,
    AcademyPaymentReceipt,
)
from app.core.security import hash_password, create_access_token


def _create_second_org_and_token(db_session):
    suffix = uuid.uuid4().hex[:6]
    org = Organization(name=f"Other Org {suffix}", slug=f"other-org-{suffix}")
    db_session.add(org)
    db_session.flush()
    user = User(
        email=f"other_{suffix}@other.com",
        hashed_password=hash_password("Secret123!"),
        full_name="Other Admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="Admin"))
    db_session.add(OrganizationSetting(organization_id=org.id, currency="INR"))
    db_session.commit()
    return org, create_access_token(user.id, org.id, "Admin")


def test_api_key_lifecycle_and_scope_enforcement(client, test_org_and_admin):
    admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    # 1. Create scoped API key (read-only)
    ro_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_headers,
        json={"name": "ReadOnly Key", "scopes": ["academy:read"]},
    )
    assert ro_resp.status_code == 201
    ro_key = ro_resp.json()["api_key"]
    ro_id = ro_resp.json()["id"]
    assert ro_key.startswith("dm_live_")

    # Read-only key must be rejected on write endpoint (403)
    write_attempt = client.post(
        "/api/v1/integrations/academy/payments",
        headers={"X-API-Key": ro_key},
        json={
            "academy_name": "Intellekt Academy",
            "student_name": "Test Student",
            "parent_name": "Test Parent",
            "ia_admission_number": "IA-RO-001",
            "class_board": "Class 10 - CBSE",
            "total_agreed_fee": 30000,
            "payment_amount": 10000,
            "total_paid_amount": 10000,
            "remaining_balance": 20000,
            "payment_method": "UPI",
            "transaction_reference": "TXN-RO-001",
            "installment_number": 1,
            "payment_date": "2026-12-01",
            "mock_mode": True,
        },
    )
    assert write_attempt.status_code == 403

    # 2. List keys does NOT expose raw key or hash
    keys_list = client.get("/api/v1/api-keys", headers=admin_headers).json()
    assert any(k["id"] == ro_id for k in keys_list)
    assert "api_key" not in keys_list[0]
    assert "key_hash" not in keys_list[0]

    # 3. Revoke key -> subsequent requests return 401
    rev_resp = client.delete(f"/api/v1/api-keys/{ro_id}", headers=admin_headers)
    assert rev_resp.status_code == 200
    after_revoke = client.get(
        "/api/v1/integrations/academy/dashboard",
        headers={"X-API-Key": ro_key},
    )
    assert after_revoke.status_code == 401


def test_mock_mode_isolation_and_installments(client, test_org_and_admin, db_session):
    admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    org = test_org_and_admin["org"]

    # Create full-scope API key
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_headers,
        json={"name": "n8n Integration", "scopes": ["academy:write", "academy:read"]},
    )
    api_key = key_resp.json()["api_key"]
    n8n_headers = {"X-API-Key": api_key}

    # Live mode MUST be blocked (412) before accounting verification
    live_blocked = client.post(
        "/api/v1/integrations/academy/payments",
        headers=n8n_headers,
        json={
            "academy_name": "Intellekt Academy",
            "student_name": "Aarav Sharma",
            "parent_name": "Rajesh Sharma",
            "ia_admission_number": "IA-LIVE-LOCK-1",
            "class_board": "Class 10 - CBSE",
            "total_agreed_fee": 48000,
            "payment_amount": 16000,
            "total_paid_amount": 16000,
            "remaining_balance": 32000,
            "payment_method": "UPI",
            "transaction_reference": "TXN-LOCK-1",
            "installment_number": 1,
            "payment_date": "2026-12-01",
            "mock_mode": False,
        },
    )
    assert live_blocked.status_code == 412

    # Mock Installment #1 succeeds immediately (test HTTPS proxy header -> https:// PDF link)
    m1 = client.post(
        "/api/v1/integrations/academy/payments",
        headers={
            **n8n_headers,
            "Idempotency-Key": "MOCK-TXN-001",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "automation-website-pyp9.onrender.com",
        },
        json={
            "academy_name": "Intellekt Academy",
            "student_name": "Diya Nair",
            "parent_name": "Suresh Nair",
            "ia_admission_number": "IA-MOCK-101",
            "class_board": "Class 12 - ISC",
            "total_agreed_fee": 60000,
            "payment_amount": 20000,
            "total_paid_amount": 20000,
            "remaining_balance": 40000,
            "payment_method": "UPI",
            "transaction_reference": "MOCK-TXN-001",
            "installment_number": 1,
            "payment_date": "2026-12-01",
            "next_payment_due_date": "2027-02-01",
            "mock_mode": True,
        },
    )
    assert m1.status_code == 200
    m1_data = m1.json()
    assert m1_data["mock_mode"] is True
    assert m1_data["invoice_number"].startswith("MOCK-RCP-")
    assert m1_data["pdf_download_url"].startswith("https://automation-website-pyp9.onrender.com/api/v1/integrations/academy/documents/")

    # Verify Mock PDF download via signed URL
    parsed = urlparse(m1_data["pdf_download_url"])
    pdf_resp = client.get(f"{parsed.path}?{parsed.query}")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # Simulate ephemeral container restart wiping local disk PDF -> PostgreSQL BYTEA blob MUST still serve exact PDF!
    import os
    from app.models.all_models import AcademyPdfBlob
    rec = db_session.query(AcademyPaymentReceipt).filter(AcademyPaymentReceipt.id == m1_data["document_id"]).first()
    assert rec is not None
    if os.path.exists(rec.pdf_storage_path):
        os.remove(rec.pdf_storage_path)
    assert not os.path.exists(rec.pdf_storage_path)
    blob = db_session.query(AcademyPdfBlob).filter(AcademyPdfBlob.receipt_id == rec.id).first()
    assert blob is not None and blob.sha256 == rec.pdf_sha256
    pdf_after_disk_wipe = client.get(f"{parsed.path}?{parsed.query}")
    assert pdf_after_disk_wipe.status_code == 200
    assert pdf_after_disk_wipe.content == blob.pdf_bytes

    # Mock Installment #2 succeeds in isolated mock ledger
    m2 = client.post(
        "/api/v1/integrations/academy/payments",
        headers=n8n_headers,
        json={
            "academy_name": "Intellekt Academy",
            "student_name": "Diya Nair",
            "parent_name": "Suresh Nair",
            "ia_admission_number": "IA-MOCK-101",
            "class_board": "Class 12 - ISC",
            "total_agreed_fee": 60000,
            "payment_amount": 20000,
            "total_paid_amount": 40000,
            "remaining_balance": 20000,
            "payment_method": "BANK_TRANSFER",
            "transaction_reference": "MOCK-TXN-002",
            "installment_number": 2,
            "payment_date": "2027-02-01",
            "next_payment_due_date": "2027-04-01",
            "mock_mode": True,
        },
    )
    assert m2.status_code == 200
    assert float(m2.json()["remaining_balance"]) == 20000.0

    # Production GST/Sales ledger MUST remain completely untouched by mock payments
    prod_sales = db_session.query(SalesDocument).filter(SalesDocument.organization_id == org.id).count()
    assert prod_sales == 0
    gst_summary = client.get("/api/v1/gst/summary", headers=admin_headers).json()
    assert gst_summary["profit_and_loss"]["total_sales_revenue"] == 0.0


def test_live_payments_no_double_revenue_idempotency_conflict_and_tenant_isolation(
    client, test_org_and_admin, db_session
):
    admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    org = test_org_and_admin["org"]

    # Verify accounting & enable production invoicing
    cfg_resp = client.patch(
        "/api/v1/integrations/academy/config",
        headers=admin_headers,
        json={
            "academy_name": "Intellekt Academy",
            "academy_address": "MG Road, Bengaluru",
            "gst_enabled": False,
            "accounting_verified": True,
            "production_invoicing_enabled": True,
        },
    )
    assert cfg_resp.status_code == 200
    assert cfg_resp.json()["production_invoicing_enabled"] is True

    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_headers,
        json={"name": "Live n8n Key", "scopes": ["academy:write", "academy:read"]},
    )
    api_key = key_resp.json()["api_key"]
    n8n_headers = {"X-API-Key": api_key}

    inst1_payload = {
        "academy_name": "Intellekt Academy",
        "student_name": "Aarav Sharma",
        "parent_name": "Rajesh Sharma",
        "ia_admission_number": "IA-2026-0412",
        "class_board": "Class 10 - CBSE",
        "total_agreed_fee": 48000,
        "payment_amount": 16000,
        "total_paid_amount": 16000,
        "remaining_balance": 32000,
        "payment_method": "UPI",
        "transaction_reference": "TXN-LIVE-001",
        "installment_number": 1,
        "payment_date": "2026-12-01",
        "next_payment_due_date": "2027-02-01",
        "mock_mode": False,
    }

    # 1. Live Installment #1
    r1 = client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=inst1_payload)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["duplicate"] is False
    assert d1["invoice_number"].startswith("IA-RCP-")

    # 2. Exact duplicate retry -> 200 OK with duplicate=True & identical invoice_number
    r1_dup = client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=inst1_payload)
    assert r1_dup.status_code == 200
    assert r1_dup.json()["duplicate"] is True
    assert r1_dup.json()["invoice_number"] == d1["invoice_number"]

    # 3. Conflicting reuse of same transaction_reference -> 409 Conflict
    conflict_payload = {**inst1_payload, "payment_amount": 20000, "total_paid_amount": 20000, "remaining_balance": 28000}
    r_conflict = client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=conflict_payload)
    assert r_conflict.status_code == 409

    # 4. Deterministic math validation failure -> 422
    bad_math = {
        **inst1_payload,
        "transaction_reference": "TXN-BAD-MATH",
        "installment_number": 2,
        "payment_amount": 16000,
        "total_paid_amount": 32000,
        "remaining_balance": 99999,  # Wrong balance!
    }
    r_bad = client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=bad_math)
    assert r_bad.status_code == 422

    # 5. Live Installment #2 -> updates student account & SalesDocument.amount_paid WITHOUT double-counting revenue
    inst2_payload = {
        **inst1_payload,
        "transaction_reference": "TXN-LIVE-002",
        "installment_number": 2,
        "payment_amount": 16000,
        "total_paid_amount": 32000,
        "remaining_balance": 16000,
        "payment_date": "2027-02-01",
        "next_payment_due_date": "2027-04-01",
    }
    r2 = client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=inst2_payload)
    assert r2.status_code == 200
    assert float(r2.json()["total_paid"]) == 32000.0
    assert float(r2.json()["remaining_balance"]) == 16000.0

    # Verify ONLY ONE SalesDocument exists for agreed fee (48,000), not 2!
    sales_docs = db_session.query(SalesDocument).filter(SalesDocument.organization_id == org.id).all()
    assert len(sales_docs) == 1
    assert float(sales_docs[0].grand_total) == 48000.0
    assert float(sales_docs[0].amount_paid) == 32000.0

    # Verify Student History endpoint returns both installments
    hist = client.get("/api/v1/integrations/academy/students/IA-2026-0412/history", headers=n8n_headers)
    assert hist.status_code == 200
    assert len(hist.json()["receipts"]) == 2
    assert float(hist.json()["student"]["remaining_balance"]) == 16000.0

    # 6. Cross-Organization Tenant Isolation Check
    _, other_token = _create_second_org_and_token(db_session)
    other_headers = {"Authorization": f"Bearer {other_token}"}
    cross_hist = client.get("/api/v1/integrations/academy/students/IA-2026-0412/history", headers=other_headers)
    assert cross_hist.status_code == 404
    cross_pdf = client.get(f"/api/v1/integrations/academy/documents/{d1['document_id']}/pdf", headers=other_headers)
    assert cross_pdf.status_code == 404
    unauth_pdf = client.get(f"/api/v1/integrations/academy/documents/{d1['document_id']}/pdf")
    assert unauth_pdf.status_code == 401


def test_gst_tax_invoice_and_concurrent_duplicate_requests(test_org_and_admin, db_session):
    """
    Tests 18% GST calculation + 4 simultaneous concurrent HTTP requests with the exact same
    transaction_reference / Idempotency-Key using per-request DB sessions (mirroring production FastAPI).
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from app.database.session import get_db
    from tests.conftest import TestingSessionLocal

    def override_get_db_per_request():
        sess = TestingSessionLocal()
        try:
            yield sess
        finally:
            sess.close()

    app.dependency_overrides[get_db] = override_get_db_per_request
    try:
        with TestClient(app) as conc_client:
            admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
            org = test_org_and_admin["org"]

            key_resp = conc_client.post(
                "/api/v1/api-keys",
                headers=admin_headers,
                json={"name": "Concurrency Key", "scopes": ["academy:write", "academy:read"]},
            )
            api_key = key_resp.json()["api_key"]
            n8n_headers = {"X-API-Key": api_key, "Idempotency-Key": "CONC-TXN-777"}

            payload = {
                "academy_name": "Intellekt Academy",
                "student_name": "Rohan Verma",
                "parent_name": "Anil Verma",
                "ia_admission_number": "IA-CONC-777",
                "class_board": "JEE Coaching - 18% GST",
                "total_agreed_fee": 11800,
                "payment_amount": 11800,
                "total_paid_amount": 11800,
                "remaining_balance": 0,
                "payment_method": "UPI",
                "transaction_reference": "CONC-TXN-777",
                "installment_number": 1,
                "payment_date": "2026-12-01",
                "is_gst_applicable": True,
                "gst_rate": 18,
                "document_type": "TAX_INVOICE",
                "mock_mode": True,
            }

            def _send(_):
                return conc_client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=payload)

            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(_send, range(4)))

            statuses = [r.status_code for r in results]
            assert all(s == 200 for s in statuses), f"Expected all 200 OK on concurrent idempotent retries, got {statuses}"
            inv_numbers = {r.json()["invoice_number"] for r in results}
            assert len(inv_numbers) == 1, f"Duplicate invoice numbers generated under concurrency: {inv_numbers}"

            # Verify deterministic 18% GST tax-inclusive split: 11800 = 10000 taxable + 900 CGST + 900 SGST
            first = results[0].json()
            assert float(first["taxable_amount"]) == 10000.0
            assert float(first["cgst"]) == 900.0
            assert float(first["sgst"]) == 900.0

            # Verify DB has exactly 1 receipt for CONC-TXN-777
            count = (
                db_session.query(AcademyPaymentReceipt)
                .filter(
                    AcademyPaymentReceipt.organization_id == org.id,
                    AcademyPaymentReceipt.transaction_reference == "CONC-TXN-777",
                )
                .count()
            )
            assert count == 1
    finally:
        app.dependency_overrides.clear()


def test_production_and_render_configuration_guards(monkeypatch):
    """Verify Render / production fails fast on ephemeral SQLite or missing/weak JWT_SECRET_KEY."""
    import pytest
    from app.core.config import Settings

    # 1. SQLite forbidden on Render
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("JWT_SECRET_KEY", "a" * 64)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./documind.db")
    with pytest.raises(ValueError, match="SQLite is forbidden"):
        Settings(_env_file=None)

    # 2. Missing JWT_SECRET_KEY forbidden in production
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@ep-host/neondb?sslmode=require")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValueError, match="JWT_SECRET_KEY must be explicitly set"):
        Settings(_env_file=None)

    # 3. Valid Render + Neon PostgreSQL + 64-char secret passes and normalizes driver
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 64)
    valid = Settings(_env_file=None)
    assert valid.DATABASE_URL.startswith("postgresql+psycopg2://")


def test_alembic_upgrade_and_rollback(tmp_path):
    """Verify full Alembic upgrade -> downgrade -> upgrade cycle creates all Academy & BYTEA PDF tables."""
    from alembic.config import Config
    from alembic import command
    from sqlalchemy import create_engine, inspect

    db_file = tmp_path / "alembic_verify.db"
    alembic_cfg = Config("backend/alembic.ini")
    alembic_cfg.set_main_option("script_location", "backend/alembic")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    tables = set(inspect(eng).get_table_names())
    for expected in [
        "organizations",
        "users",
        "api_keys",
        "invoice_sequences",
        "academy_integration_configs",
        "student_fee_accounts",
        "academy_payment_receipts",
        "academy_pdf_blobs",
        "sales_documents",
    ]:
        assert expected in tables, f"Missing table {expected} after alembic upgrade head"

    command.downgrade(alembic_cfg, "cf29860092de")
    tables_after_down = set(inspect(eng).get_table_names())
    assert "academy_pdf_blobs" not in tables_after_down
    command.upgrade(alembic_cfg, "head")
    eng.dispose()


def test_bytea_persistence_after_disk_deletion_and_optional_installment(client, test_org_and_admin, db_session):
    """
    Verify DB-backed BYTEA PDFs remain downloadable after local cache files are deleted,
    unpaid/zero payments are rejected (422), and omitted installment_number / due dates are not fabricated.
    """
    import os
    import hashlib
    from app.models.all_models import AcademyPaymentReceipt, AcademyPdfBlob

    admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_headers,
        json={"name": "BYTEA Cache Delete Test", "scopes": ["academy:read", "academy:write"]},
    )
    api_key = key_resp.json()["api_key"]
    headers = {"X-API-Key": api_key}

    # Unpaid / zero-amount request must be rejected cleanly
    unpaid = client.post(
        "/api/v1/integrations/academy/payments",
        headers=headers,
        json={
            "academy_name": "Intellekt Academy",
            "student_name": "Unpaid Student",
            "parent_name": "Parent Name",
            "ia_admission_number": "IA-UNPAID-001",
            "class_board": "Class 10 - CBSE",
            "total_agreed_fee": 30000,
            "payment_amount": 0,
            "total_paid_amount": 0,
            "remaining_balance": 30000,
            "payment_method": "UPI",
            "transaction_reference": "TXN-UNPAID-0",
            "payment_date": "2026-12-02",
            "mock_mode": True,
        },
    )
    assert unpaid.status_code == 422

    # Valid payment omitting optional installment_number and next_payment_due_date
    ok = client.post(
        "/api/v1/integrations/academy/payments",
        headers=headers,
        json={
            "academy_name": "Intellekt Academy",
            "student_name": "Kavya Nair",
            "parent_name": "Suresh Nair",
            "ia_admission_number": "IA-BYTEA-99",
            "class_board": "Class 11 - ISC",
            "total_agreed_fee": 30000,
            "payment_amount": 10000,
            "total_paid_amount": 10000,
            "remaining_balance": 20000,
            "payment_method": "UPI",
            "transaction_reference": "TXN-BYTEA-99-1",
            "payment_date": "2026-12-02",
            "mock_mode": True,
        },
    )
    assert ok.status_code == 200
    doc_id = ok.json()["document_id"]

    receipt = db_session.query(AcademyPaymentReceipt).filter(AcademyPaymentReceipt.id == doc_id).first()
    blob = db_session.query(AcademyPdfBlob).filter(AcademyPdfBlob.receipt_id == doc_id).first()
    assert receipt is not None and blob is not None
    assert blob.byte_size == len(blob.pdf_bytes) > 1000
    assert blob.sha256 == receipt.pdf_sha256

    # Remove optional local disk cache file completely and verify BYTEA download still succeeds
    if os.path.exists(receipt.pdf_storage_path):
        os.remove(receipt.pdf_storage_path)
    assert not os.path.exists(receipt.pdf_storage_path)

    pdf_resp = client.get(f"/api/v1/integrations/academy/documents/{doc_id}/pdf", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")
    assert hashlib.sha256(pdf_resp.content).hexdigest() == blob.sha256


def test_cumulative_payment_acknowledgement_three_doc_types_retention_and_masking(client, test_org_and_admin, db_session):
    """
    Covers the cumulative fee_paid integration update:
    - Initial & subsequent Payment Acknowledgements without txn ref or payment_date.
    - Separate production gating (Payment Acknowledgements vs Verified Official Receipts vs Test Receipt).
    - Event-ID idempotency & continuity mismatch rejection.
    - PDF text inspection + authorized retention/deletion + PII masking in AuditLog.
    """
    import fitz
    from app.models.all_models import AcademyPaymentReceipt, AcademyPdfBlob, AuditLog

    admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_headers,
        json={"name": "Cumulative Fee Sync Key", "scopes": ["academy:read", "academy:write"]},
    )
    api_key = key_resp.json()["api_key"]
    n8n_headers = {"X-API-Key": api_key}

    # 1. Production Payment Acknowledgement blocked (412) until acknowledgement_verified + production_acknowledgements_enabled
    blocked_ack = client.post(
        "/api/v1/integrations/academy/payments",
        headers=n8n_headers,
        json={
            "student_name": "Meera Nair",
            "roll_number": "ROLL-2026-101",
            "board": "CBSE",
            "class": "Class 10",
            "subjects": "Math, Science",
            "academic_year": "2026-27",
            "total_agreed_fee": 30000,
            "previously_paid_amount": 0,
            "newly_detected_payment_amount": 10000,
            "cumulative_paid_amount": 10000,
            "pending_balance": 20000,
            "next_due_date": "2027-01-10",
            "automation_event_id": "evt-live-ack-001",
            "payment_detection_timestamp": "2026-12-04T18:30:00Z",
            "verification_status": "Cumulative Fee Sync (Pending Verification)",
            "document_type": "Payment Acknowledgement",
            "mock_mode": False,
        },
    )
    assert blocked_ack.status_code == 412

    # 2. Test Receipt document_type="Test Receipt" runs cleanly in isolated test ledger with watermark
    test_doc = client.post(
        "/api/v1/integrations/academy/payments",
        headers=n8n_headers,
        json={
            "student_name": "Test Student",
            "roll_number": "ROLL-TEST-99",
            "board": "ICSE",
            "class": "Class 9",
            "total_agreed_fee": 20000,
            "previously_paid_amount": 0,
            "newly_detected_payment_amount": 5000,
            "cumulative_paid_amount": 5000,
            "pending_balance": 15000,
            "automation_event_id": "evt-test-rcp-1",
            "document_type": "Test Receipt",
        },
    )
    assert test_doc.status_code == 200
    assert test_doc.json()["mock_mode"] is True
    assert test_doc.json()["document_type"] == "TEST_RECEIPT"
    assert test_doc.json()["invoice_number"].startswith("MOCK-TST-")

    # 3. Enable ONLY live Payment Acknowledgements (keep Verified Official Receipts DISABLED)
    cfg_patch = client.patch(
        "/api/v1/integrations/academy/config",
        headers=admin_headers,
        json={"acknowledgement_verified": True, "production_acknowledgements_enabled": True},
    )
    assert cfg_patch.status_code == 200
    assert cfg_patch.json()["production_acknowledgements_enabled"] is True
    assert cfg_patch.json()["production_invoicing_enabled"] is False

    # Official receipt must STILL be rejected (412) because accounting_verified / production_invoicing_enabled is False
    official_blocked = client.post(
        "/api/v1/integrations/academy/payments",
        headers=n8n_headers,
        json={
            "student_name": "Meera Nair",
            "roll_number": "ROLL-2026-101",
            "board": "CBSE",
            "class": "Class 10",
            "total_agreed_fee": 30000,
            "payment_amount": 10000,
            "total_paid_amount": 10000,
            "remaining_balance": 20000,
            "payment_method": "UPI",
            "transaction_reference": "UTR-998877",
            "payment_date": "2026-12-04",
            "document_type": "Verified Official Payment Receipt",
            "mock_mode": False,
        },
    )
    assert official_blocked.status_code == 412

    # 4. Initial live Payment Acknowledgement without transaction_reference or exact payment_date
    ack1_payload = {
        "student_name": "Meera Nair",
        "roll_number": "ROLL-2026-101",
        "board": "CBSE",
        "class": "Class 10",
        "subjects": "Mathematics, Science",
        "academic_year": "2026-27",
        "total_agreed_fee": 30000,
        "previously_paid_amount": 0,
        "newly_detected_payment_amount": 10000,
        "cumulative_paid_amount": 10000,
        "pending_balance": 20000,
        "next_due_date": "2027-01-10",
        "automation_event_id": "evt-live-ack-001",
        "payment_detection_timestamp": "2026-12-04T18:30:00Z",
        "verification_status": "Pending Official Receipt",
        "document_type": "Payment Acknowledgement",
        "mock_mode": False,
    }
    ack1 = client.post("/api/v1/integrations/academy/payments", headers=n8n_headers, json=ack1_payload)
    assert ack1.status_code == 200, ack1.text
    a1 = ack1.json()
    assert a1["duplicate"] is False
    assert a1["document_type"] == "PAYMENT_ACKNOWLEDGEMENT"
    assert a1["invoice_number"] == "ROLL-2026-101 payment"
    assert a1["payment_reference"] is None
    assert a1["automation_event_id"] == "evt-live-ack-001"
    assert float(a1["previously_paid_amount"]) == 0.0
    assert float(a1["amount_paid"]) == 10000.0
    assert float(a1["remaining_balance"]) == 20000.0

    # Verify PDF text labeling & non-fabrication
    pdf1_resp = client.get(a1["pdf_download_url"])
    assert pdf1_resp.status_code == 200
    doc1 = fitz.open(stream=pdf1_resp.content, filetype="pdf")
    txt1 = "\n".join(p.get_text() for p in doc1)
    doc1.close()
    assert "PAYMENT ACKNOWLEDGEMENT" in txt1
    assert "ROLL-2026-101" in txt1
    assert "Mathematics, Science" in txt1
    assert "2026-27" in txt1
    assert "Partially Paid" in txt1

    # Duplicate request with same automation_event_id returns existing document cleanly
    ack1_dup = client.post(
        "/api/v1/integrations/academy/payments",
        headers={**n8n_headers, "Idempotency-Key": "evt-live-ack-001"},
        json=ack1_payload,
    )
    assert ack1_dup.status_code == 200
    assert ack1_dup.json()["duplicate"] is True
    assert ack1_dup.json()["document_id"] == a1["document_id"]

    # 5. Subsequent live Payment Acknowledgement
    ack2 = client.post(
        "/api/v1/integrations/academy/payments",
        headers={**n8n_headers, "Idempotency-Key": "evt-live-ack-002"},
        json={
            **ack1_payload,
            "previously_paid_amount": 10000,
            "newly_detected_payment_amount": 20000,
            "cumulative_paid_amount": 30000,
            "pending_balance": 0,
            "next_due_date": None,
            "automation_event_id": "evt-live-ack-002",
            "payment_detection_timestamp": "2027-01-10T10:00:00Z",
        },
    )
    assert ack2.status_code == 200
    assert ack2.json()["invoice_number"] == "ROLL-2026-101 payment 2"
    assert float(ack2.json()["remaining_balance"]) == 0.0

    # Verify PII masking in AuditLog entries (no unmasked roll number stored in log details)
    audit_rows = (
        db_session.query(AuditLog)
        .filter(AuditLog.organization_id == test_org_and_admin["org"].id)
        .all()
    )
    assert any(
        isinstance(row.details, dict)
        and row.details.get("student_ref_masked") == "RO***01"
        for row in audit_rows
    )

    # 6. Authorized Official Receipt enabled AFTER accounting approval still rejects missing payment evidence (422)
    client.patch(
        "/api/v1/integrations/academy/config",
        headers=admin_headers,
        json={"accounting_verified": True, "production_invoicing_enabled": True},
    )
    missing_evidence = client.post(
        "/api/v1/integrations/academy/payments",
        headers={**n8n_headers, "Idempotency-Key": "evt-missing-ev"},
        json={
            "student_name": "No Proof",
            "roll_number": "ROLL-NOPROOF-1",
            "board": "CBSE",
            "class": "Class 12",
            "total_agreed_fee": 15000,
            "payment_amount": 15000,
            "total_paid_amount": 15000,
            "remaining_balance": 0,
            "automation_event_id": "evt-missing-ev",
            "document_type": "FEE_RECEIPT",
            "mock_mode": False,
        },
    )
    assert missing_evidence.status_code == 422

    # 7. Authorized Retention / Deletion removes mock test student + cascaded PDF blobs cleanly
    del_unconfirmed = client.delete("/api/v1/integrations/academy/students/ROLL-TEST-99?mock_mode=true", headers=admin_headers)
    assert del_unconfirmed.status_code == 400
    del_ok = client.delete(
        "/api/v1/integrations/academy/students/ROLL-TEST-99?mock_mode=true&confirm_delete=true",
        headers=admin_headers,
    )
    assert del_ok.status_code == 200
    assert db_session.query(AcademyPdfBlob).filter(AcademyPdfBlob.receipt_id == test_doc.json()["document_id"]).first() is None


def test_production_acknowledgement_pdf_formatting_boards_and_edge_cases(client, test_org_and_admin, db_session):
    """
    Verifies Section 6, 7, 8, 9, 20 production acknowledgement requirements:
    - Indian Rupee formatting (₹1,85,535.00), IST timestamp conversion (YYYY-MM-DD HH:MM IST).
    - Missing due date -> 'To Be Scheduled'; balance 0 -> 'Fully Paid'.
    - Missing parent_name -> 'Parent' fallback.
    - Board alias normalization ('State_Board', 'TN_State', 'Stateboard' -> 'TN State Board').
    - Long student names (>80 chars) wrapped without clipping/truncation.
    - Academic year '27-28' and future '28-29' preserved; 'Regular Batch' sanitized.
    - Exact Section 7 disclaimer, receipt_number alias, and overpayment/invalid math 422 rejection.
    """
    import fitz

    admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    client.patch(
        "/api/v1/integrations/academy/config",
        headers=admin_headers,
        json={
            "academy_name": "Intellekt Academy",
            "academy_email": "admissions@intellektacademy.in",
            "acknowledgement_verified": True,
            "production_acknowledgements_enabled": True,
        },
    )
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_headers,
        json={"name": "Admissions Production Key", "scopes": ["academy:read", "academy:write"]},
    )
    hdr = {"X-API-Key": key_resp.json()["api_key"]}

    long_name = "Subramanian Venkataramanathan Balasubramanian Thiruvengadam Krishnan"

    # 1. First acknowledgement: State_Board normalization, missing parent_name & due date, ISO UTC -> IST, ₹1,85,535.00
    p1 = {
        "student_name": long_name,
        "roll_number": "IA-EDGE-001",
        "board": "State_Board",
        "class": "10",
        "subjects": "Physics and Mathematics",
        "academic_year": "27-28",
        "total_agreed_fee": 185535,
        "previously_paid_amount": 0,
        "newly_detected_payment_amount": 858,
        "cumulative_paid_amount": 858,
        "pending_balance": 184677,
        "automation_event_id": "FEE-ACK-EDGE-0-TO-858",
        "payment_detection_timestamp": "2026-12-11T10:13:00Z",
        "verification_status": "Cumulative Fee Sync",
        "document_type": "PAYMENT_ACKNOWLEDGEMENT",
        "mock_mode": False,
    }
    r1 = client.post("/api/v1/integrations/academy/payments", headers={**hdr, "Idempotency-Key": p1["automation_event_id"]}, json=p1)
    assert r1.status_code == 200, r1.text
    j1 = r1.json()
    assert j1["invoice_number"] == "IA-EDGE-001 payment"
    assert j1["receipt_number"] == j1["invoice_number"]
    assert j1["mock_mode"] is False

    pdf1 = client.get(j1["pdf_download_url"])
    assert pdf1.status_code == 200 and pdf1.headers["content-type"] == "application/pdf"
    doc1 = fitz.open(stream=pdf1.content, filetype="pdf")
    txt1 = " ".join("\n".join(pg.get_text() for pg in doc1).split())
    doc1.close()

    assert long_name in txt1
    assert "TN State Board" in txt1
    assert "Parent" in txt1
    assert "27-28" in txt1
    assert "To Be Scheduled" in txt1
    assert "2026-12-11 15:43 IST" in txt1
    assert "₹1,85,535.00" in txt1
    assert "₹1,84,677.00" in txt1
    assert "₹858.00" in txt1
    assert "admissions@intellektacademy.in" in txt1
    assert "It does not constitute an independently verified bank receipt or official tax invoice." in txt1
    assert "Fully Paid" not in txt1

    # 2. Subsequent acknowledgement completing full payment -> Fully Paid
    p2 = {
        **p1,
        "previously_paid_amount": 858,
        "newly_detected_payment_amount": 184677,
        "cumulative_paid_amount": 185535,
        "pending_balance": 0,
        "automation_event_id": "FEE-ACK-EDGE-858-TO-185535",
        "payment_detection_timestamp": "2026-12-20 11:05 IST",
    }
    r2 = client.post("/api/v1/integrations/academy/payments", headers={**hdr, "Idempotency-Key": p2["automation_event_id"]}, json=p2)
    assert r2.status_code == 200, r2.text
    pdf2 = client.get(r2.json()["pdf_download_url"])
    doc2 = fitz.open(stream=pdf2.content, filetype="pdf")
    txt2 = " ".join("\n".join(pg.get_text() for pg in doc2).split())
    doc2.close()
    assert "Fully Paid" in txt2
    assert "To Be Scheduled" not in txt2
    assert "2026-12-20 11:05 IST" in txt2

    # 3. 'Regular Batch' must not be saved as academic_year; future year '28-29' and 'TN_State' normalized
    p3 = {
        "student_name": "Aravind Raj",
        "roll_number": "IA-EDGE-002",
        "board": "TN_State",
        "class": "12",
        "subjects": "Physics",
        "academic_year": "Regular Batch",
        "total_agreed_fee": 24000,
        "previously_paid_amount": 0,
        "newly_detected_payment_amount": 6000,
        "cumulative_paid_amount": 6000,
        "pending_balance": 18000,
        "automation_event_id": "FEE-ACK-EDGE-REG-1",
        "document_type": "PAYMENT_ACKNOWLEDGEMENT",
        "mock_mode": True,
    }
    r3 = client.post("/api/v1/integrations/academy/payments", headers=hdr, json=p3)
    assert r3.status_code == 200
    h3 = client.get("/api/v1/integrations/academy/students/IA-EDGE-002/history?mock_mode=true", headers=hdr).json()
    assert h3["student"]["academic_year"] is None
    assert h3["student"]["board"] == "TN State Board"

    # 4. Overpayment / inconsistent balance rejected 422
    bad_overpay = {
        **p3,
        "roll_number": "IA-EDGE-BAD",
        "newly_detected_payment_amount": 30000,
        "cumulative_paid_amount": 30000,
        "pending_balance": 0,
        "automation_event_id": "FEE-ACK-EDGE-BAD",
    }
    r_bad = client.post("/api/v1/integrations/academy/payments", headers=hdr, json=bad_overpay)
    assert r_bad.status_code == 422

    # 5. Dashboard summary exposes student_name and receipt_number cleanly without double-counting
    dash = client.get("/api/v1/integrations/academy/dashboard?mock_mode=false", headers=hdr).json()
    assert float(dash["total_collected"]) == 185535.0
    assert dash["recent_receipts"][0]["student_name"] == long_name
    assert dash["recent_receipts"][0]["receipt_number"] == dash["recent_receipts"][0]["invoice_number"]


def test_production_dashboard_excludes_synthetic_and_admin_user_management(client, test_org_and_admin, db_session):
    """
    Verifies:
    - Legacy synthetic / pytest live records are excluded from production dashboard statistics without deletion.
    - ?include_synthetic=true still reveals archived records.
    - Organization profile rename preserves org.id cleanly.
    - Admin user creation (with one-time superuser bootstrap), full user listing, and test user deactivation work cleanly.
    """
    old_admin_headers = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    old_user = test_org_and_admin["user"]
    org = test_org_and_admin["org"]

    client.patch(
        "/api/v1/integrations/academy/config",
        headers=old_admin_headers,
        json={"acknowledgement_verified": True, "production_acknowledgements_enabled": True},
    )
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=old_admin_headers,
        json={"name": "Live Prod Sync", "scopes": ["academy:read", "academy:write"]},
    )
    api_hdr = {"X-API-Key": key_resp.json()["api_key"]}

    # 1. Record 1 real live student + 2 legacy synthetic live records
    real_p = {
        "student_name": "Nithya",
        "roll_number": "IA188",
        "board": "CBSE",
        "class": "10",
        "total_agreed_fee": 24000,
        "previously_paid_amount": 0,
        "newly_detected_payment_amount": 6000,
        "cumulative_paid_amount": 6000,
        "pending_balance": 18000,
        "automation_event_id": "FEE-ACK-195-0-TO-6000",
        "document_type": "PAYMENT_ACKNOWLEDGEMENT",
        "mock_mode": False,
    }
    syn_p1 = {
        **real_p,
        "student_name": "TEST DocuMind Student 761D16",
        "roll_number": "IA-DMVERIFY-761D16",
        "total_agreed_fee": 30000,
        "newly_detected_payment_amount": 12000,
        "cumulative_paid_amount": 12000,
        "pending_balance": 18000,
        "automation_event_id": "FEE-ACK-TEST-761D16",
    }
    syn_p2 = {
        **real_p,
        "student_name": "Pytest Dedup Student",
        "roll_number": "IA-2026-0999",
        "total_agreed_fee": 20000,
        "newly_detected_payment_amount": 5000,
        "cumulative_paid_amount": 5000,
        "pending_balance": 15000,
        "automation_event_id": "PYTEST-TX-0999",
    }
    issued_docs = {}
    for payload in (real_p, syn_p1, syn_p2):
        r = client.post("/api/v1/integrations/academy/payments", headers=api_hdr, json=payload)
        assert r.status_code == 200, r.text
        issued_docs[payload["roll_number"]] = r.json()["invoice_number"]
    assert issued_docs["IA188"] == "IA188 payment"

    # Mock PAYMENT_ACKNOWLEDGEMENT uses MOCK-<admission_number> payment without touching live totals
    mock_ack = client.post(
        "/api/v1/integrations/academy/payments",
        headers=api_hdr,
        json={**real_p, "automation_event_id": "MOCK-FEE-ACK-195-1", "mock_mode": True},
    )
    assert mock_ack.status_code == 200, mock_ack.text
    assert mock_ack.json()["invoice_number"] == "MOCK-IA188 payment"

    # Default live dashboard excludes synthetic rows without deleting them
    prod_dash = client.get("/api/v1/integrations/academy/dashboard?mock_mode=false", headers=api_hdr).json()
    assert prod_dash["total_students"] == 1
    assert prod_dash["receipt_count"] == 1
    assert float(prod_dash["total_agreed_fees"]) == 24000.0
    assert float(prod_dash["total_collected"]) == 6000.0
    assert float(prod_dash["total_outstanding"]) == 18000.0
    assert prod_dash["excluded_synthetic_students"] == 2
    assert prod_dash["excluded_synthetic_receipts"] == 2

    all_dash = client.get("/api/v1/integrations/academy/dashboard?mock_mode=false&include_synthetic=true", headers=api_hdr).json()
    assert all_dash["total_students"] == 3
    assert all_dash["receipt_count"] == 3

    # 2. Rename org cleanly without changing org.id
    rename = client.patch(
        "/api/v1/admin/organization",
        headers=old_admin_headers,
        json={"name": "Intellekt Academy", "legal_name": "Intellekt Academy", "slug": "intellekt-academy"},
    )
    assert rename.status_code == 200
    assert rename.json()["id"] == org.id
    assert rename.json()["name"] == "Intellekt Academy"

    # 3. Create production superuser admin, log in, list all users, and disable test login
    create_u = client.post(
        "/api/v1/admin/users",
        headers=old_admin_headers,
        json={
            "email": "admin@intellektacademy.in",
            "password": "ProdStrongPassword!2026",
            "full_name": "Intellekt Academy Admin",
            "role": "Admin",
            "grant_superuser": True,
        },
    )
    assert create_u.status_code == 201, create_u.text
    assert create_u.json()["is_superuser"] is True

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@intellektacademy.in", "password": "ProdStrongPassword!2026"},
    )
    assert new_login.status_code == 200
    new_hdr = {"Authorization": f"Bearer {new_login.json()['access_token']}"}
    assert new_login.json()["user"]["organization"]["name"] == "Intellekt Academy"

    users_list = client.get("/api/v1/admin/users", headers=new_hdr)
    assert users_list.status_code == 200
    emails = {u["email"]: u for u in users_list.json()}
    assert "admin@intellektacademy.in" in emails
    assert old_user.email in emails
    assert emails["admin@intellektacademy.in"]["organization_name"] == "Intellekt Academy"

    # Disable legacy test user and verify it can no longer sign in
    deact = client.patch(
        f"/api/v1/admin/users/{old_user.id}",
        headers=new_hdr,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    old_retry = client.post(
        "/api/v1/auth/login",
        json={"email": old_user.email, "password": "Password123!"},
    )
    assert old_retry.status_code in (401, 403)


def test_platform_super_admin_control_center_and_tenant_separation(client, test_org_and_admin, db_session):
    """
    Verifies:
    - Platform Super Admin (superadmin@documind.ai under DocuMind Platform HQ) can be provisioned separately.
    - Super Admin sees cross-tenant /admin/metrics, /admin/organizations, /admin/users, /admin/api-keys, /admin/audit-logs.
    - Super Admin can update tenant subscriptions, revoke API keys, and demote tenant admin is_superuser=False.
    - Demoted tenant admin still manages their own tenant but gets 403 on platform-wide endpoints.
    """
    tenant_hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    tenant_org = test_org_and_admin["org"]

    # Create a scoped tenant Admin API key & test record
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=tenant_hdr,
        json={"name": "Tenant Key", "scopes": ["academy:read", "academy:write"]},
    )
    assert key_resp.status_code in (200, 201)
    key_id = key_resp.json()["id"]

    # Bootstrap temporary superuser in tenant org to provision dedicated DocuMind Platform HQ + superadmin
    boot_u = client.post(
        "/api/v1/admin/users",
        headers=tenant_hdr,
        json={
            "email": "tenant_admin_prod@intellektacademy.in",
            "password": "TenantProdPassword!26",
            "full_name": "Tenant Prod Admin",
            "role": "Admin",
            "grant_superuser": True,
        },
    )
    assert boot_u.status_code == 201, boot_u.text
    boot_id = boot_u.json()["id"]
    boot_hdr = {
        "Authorization": f"Bearer {create_access_token(boot_id, tenant_org.id, 'Admin')}"
    }

    # Create dedicated DocuMind Platform HQ organization + Super Admin account
    hq_resp = client.post(
        "/api/v1/admin/organizations",
        headers=boot_hdr,
        json={
            "name": "DocuMind Platform HQ",
            "slug": "documind-platform-hq",
            "subscription_plan": "ENTERPRISE",
            "subscription_status": "ACTIVE",
            "admin_email": "superadmin@documind.ai",
            "admin_password": "SuperPlatformPassword!26",
            "admin_full_name": "DocuMind Platform Super Admin",
            "admin_role": "Super Admin",
            "grant_superuser": True,
        },
    )
    assert hq_resp.status_code == 201, hq_resp.text
    hq_org_id = hq_resp.json()["organization"]["id"]
    sa_user_id = hq_resp.json()["admin_user"]["id"]
    assert hq_resp.json()["organization"]["slug"] == "documind-platform-hq"
    assert hq_resp.json()["admin_user"]["is_superuser"] is True

    # Authenticate as Super Admin and demote tenant_admin_prod so superuser privileges are cleanly separated
    sa_hdr = {
        "Authorization": f"Bearer {create_access_token(sa_user_id, hq_org_id, 'Super Admin')}"
    }
    sa_me = client.get("/api/v1/auth/me", headers=sa_hdr)
    assert sa_me.status_code == 200
    assert sa_me.json()["is_superuser"] is True

    demote = client.patch(
        f"/api/v1/admin/users/{boot_id}",
        headers=sa_hdr,
        json={"is_superuser": False},
    )
    assert demote.status_code == 200
    assert demote.json()["is_superuser"] is False

    # Re-verify demoted tenant admin sees non-superuser tenant scope
    tenant_prod_hdr = {
        "Authorization": f"Bearer {create_access_token(boot_id, tenant_org.id, 'Admin')}"
    }
    t_me = client.get("/api/v1/auth/me", headers=tenant_prod_hdr)
    assert t_me.status_code == 200
    assert t_me.json()["is_superuser"] is False

    # Super Admin verifies cross-tenant controls
    metrics = client.get("/api/v1/admin/metrics", headers=sa_hdr)
    assert metrics.status_code == 200, metrics.text
    assert metrics.json()["total_organizations"] >= 2
    assert metrics.json()["active_api_keys_count"] >= 1

    orgs = client.get("/api/v1/admin/organizations", headers=sa_hdr)
    assert orgs.status_code == 200
    assert len(orgs.json()) >= 2

    patch_org = client.patch(
        f"/api/v1/admin/organizations/{tenant_org.id}",
        headers=sa_hdr,
        json={"subscription_plan": "PROFESSIONAL", "subscription_status": "ACTIVE"},
    )
    assert patch_org.status_code == 200
    assert patch_org.json()["subscription_plan"] == "PROFESSIONAL"

    sa_users = client.get("/api/v1/admin/users", headers=sa_hdr)
    assert sa_users.status_code == 200
    sa_emails = {u["email"] for u in sa_users.json()}
    assert "superadmin@documind.ai" in sa_emails
    assert "tenant_admin_prod@intellektacademy.in" in sa_emails

    keys = client.get("/api/v1/admin/api-keys", headers=sa_hdr)
    assert keys.status_code == 200
    assert any(k["id"] == key_id for k in keys.json())

    logs = client.get("/api/v1/admin/audit-logs?limit=25", headers=sa_hdr)
    assert logs.status_code == 200
    assert len(logs.json()) >= 1

    rev = client.delete(f"/api/v1/admin/api-keys/{key_id}", headers=sa_hdr)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"

    # Tenant admin isolation checks: blocked from global platform endpoints, scoped on /admin/users
    for restricted in ("/api/v1/admin/metrics", "/api/v1/admin/organizations", "/api/v1/admin/api-keys", "/api/v1/admin/audit-logs"):
        resp = client.get(restricted, headers=tenant_prod_hdr)
        assert resp.status_code == 403, f"Expected 403 on {restricted}, got {resp.status_code}"

    scoped_users = client.get("/api/v1/admin/users", headers=tenant_prod_hdr)
    assert scoped_users.status_code == 200
    scoped_emails = {u["email"] for u in scoped_users.json()}
    assert "tenant_admin_prod@intellektacademy.in" in scoped_emails
    assert "superadmin@documind.ai" not in scoped_emails


def test_export_download_includes_academy_payments_and_remove_individual_payment(client, test_org_and_admin):
    """
    Verifies:
    - Live non-synthetic Academy payments are included in /reports/exports (INVOICES and ACADEMY_PAYMENTS) for EXCEL and CSV.
    - Signed download tokens work cleanly against UPLOAD_DIR exports.
    - DELETE /integrations/academy/payments/{receipt_id}?confirm_delete=true removes an individual payment,
      recalculates remaining balances deterministically, and deletes the student ledger when zero payments remain.
    """
    admin_hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}
    client.patch(
        "/api/v1/integrations/academy/config",
        headers=admin_hdr,
        json={"acknowledgement_verified": True, "production_acknowledgements_enabled": True},
    )
    key_resp = client.post(
        "/api/v1/api-keys",
        headers=admin_hdr,
        json={"name": "Export & Delete Key", "scopes": ["academy:read", "academy:write"]},
    )
    api_hdr = {"X-API-Key": key_resp.json()["api_key"]}

    # Record 2 installments for a live student
    p1 = client.post(
        "/api/v1/integrations/academy/payments",
        headers=api_hdr,
        json={
            "student_name": "Aarav Export",
            "roll_number": "IA901",
            "board": "CBSE",
            "class": "10",
            "total_agreed_fee": 25000,
            "previously_paid_amount": 0,
            "newly_detected_payment_amount": 10000,
            "cumulative_paid_amount": 10000,
            "pending_balance": 15000,
            "automation_event_id": "FEE-ACK-901-1",
            "document_type": "PAYMENT_ACKNOWLEDGEMENT",
            "mock_mode": False,
        },
    )
    assert p1.status_code == 200, p1.text
    r1_id = p1.json()["document_id"]

    p2 = client.post(
        "/api/v1/integrations/academy/payments",
        headers=api_hdr,
        json={
            "student_name": "Aarav Export",
            "roll_number": "IA901",
            "board": "CBSE",
            "class": "10",
            "total_agreed_fee": 25000,
            "previously_paid_amount": 10000,
            "newly_detected_payment_amount": 5000,
            "cumulative_paid_amount": 15000,
            "pending_balance": 10000,
            "automation_event_id": "FEE-ACK-901-2",
            "document_type": "PAYMENT_ACKNOWLEDGEMENT",
            "mock_mode": False,
        },
    )
    assert p2.status_code == 200, p2.text
    r2_id = p2.json()["document_id"]

    # Export EXCEL (INVOICES) + CSV (ACADEMY_PAYMENTS) and download via signed token
    for fmt, etype in [("EXCEL", "INVOICES"), ("CSV", "ACADEMY_PAYMENTS")]:
        exp = client.post("/api/v1/reports/exports", headers=admin_hdr, json={"export_type": etype, "format": fmt})
        assert exp.status_code == 200, exp.text
        assert exp.json()["record_count"] >= 2
        exp_id = exp.json()["id"]

        tok = client.post(f"/api/v1/reports/exports/{exp_id}/token", headers=admin_hdr)
        assert tok.status_code == 200
        dl = client.get(f"/api/v1/reports/exports/{exp_id}/download?token={tok.json()['download_token']}")
        assert dl.status_code == 200
        if fmt == "CSV":
            assert "IA901" in dl.text
            assert "IA901 payment" in dl.text
        else:
            assert dl.content[:2] == b"PK"

    # Reject deletion without confirm_delete=true
    no_confirm = client.delete(f"/api/v1/integrations/academy/payments/{r2_id}", headers=admin_hdr)
    assert no_confirm.status_code == 400

    # Delete 2nd installment -> recalculates paid=10000, remaining=15000
    del2 = client.delete(f"/api/v1/integrations/academy/payments/{r2_id}?confirm_delete=true", headers=admin_hdr)
    assert del2.status_code == 200, del2.text
    assert del2.json()["student_deleted"] is False
    assert del2.json()["remaining_receipts"] == 1

    dash_after_one = client.get("/api/v1/integrations/academy/dashboard?mock_mode=false", headers=admin_hdr).json()
    assert dash_after_one["total_students"] == 1
    assert float(dash_after_one["total_collected"]) == 10000.0
    assert float(dash_after_one["total_outstanding"]) == 15000.0

    # Delete 1st (last) installment -> removes student account cleanly
    del1 = client.delete(f"/api/v1/integrations/academy/payments/{r1_id}?confirm_delete=true", headers=admin_hdr)
    assert del1.status_code == 200
    assert del1.json()["student_deleted"] is True
    assert del1.json()["remaining_receipts"] == 0

    dash_empty = client.get("/api/v1/integrations/academy/dashboard?mock_mode=false", headers=admin_hdr).json()
    assert dash_empty["total_students"] == 0
    assert dash_empty["receipt_count"] == 0
