import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pymupdf
from PIL import Image, ImageDraw
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.models.all_models import Document, DocumentPage, ExtractedField, Invoice
from app.services.llm import LLMService
from app.services.ocr import DocumentParserService
from app.services.validation_engine import ValidationEngine


def _make_image_only_pdf(path, page_labels):
    """Creates a multi-page scanned (image-only, zero text layer) PDF."""
    doc = pymupdf.open()
    for label in page_labels:
        img = Image.new("RGB", (800, 400), color="white")
        draw = ImageDraw.Draw(img)
        draw.text((40, 60), label, fill="black")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        page = doc.new_page(width=595, height=842)
        page.insert_image(pymupdf.Rect(20, 20, 575, 420), stream=buf.getvalue())
    doc.save(str(path))
    doc.close()


def test_scanned_pdf_respects_privacy_mode_and_tenant_privacy(tmp_path, monkeypatch):
    pdf_path = tmp_path / "scan_privacy.pdf"
    _make_image_only_pdf(pdf_path, ["SALES INVOICE PAGE 1", "TAX SUMMARY PAGE 2"])

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "DISABLE_EXTERNAL_AI", True)

    with patch("google.genai.Client") as mock_client:
        pages = DocumentParserService.parse_document(str(pdf_path), "application/pdf")
        mock_client.assert_not_called()
    assert len(pages) == 2
    assert all(p.engine == "pdf_scanned_ocr" for p in pages)
    assert all("privacy" in p.text.lower() for p in pages)

    monkeypatch.setattr(settings, "DISABLE_EXTERNAL_AI", False)
    with patch("google.genai.Client") as mock_client:
        pages_t = DocumentParserService.parse_document(
            str(pdf_path), "application/pdf", tenant_privacy_mode=True
        )
        mock_client.assert_not_called()
    assert len(pages_t) == 2
    assert all("privacy" in p.text.lower() for p in pages_t)


def test_scanned_pdf_runs_gemini_vision_ocr_on_all_pages(tmp_path, monkeypatch):
    pdf_path = tmp_path / "scan_invoice.pdf"
    _make_image_only_pdf(
        pdf_path,
        [
            "Tomson Electronics Private Limited | Invoice No: CBE/26-27/A 862",
            "Tax Breakup | Grand Total: 6232.00",
        ],
    )

    monkeypatch.setattr(settings, "DISABLE_EXTERNAL_AI", False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    call_counter = {"n": 0}

    def fake_generate_content(model, contents):
        call_counter["n"] += 1
        img = contents[0]
        assert isinstance(img, Image.Image)
        return SimpleNamespace(
            text=(
                "SALES INVOICE\nTomson Electronics Private Limited\nInvoice No: CBE/26-27/A 862\nGrand Total: 6232.00"
                if call_counter["n"] == 1
                else "Total: 5281.19 | CGST: 475.33 | SGST: 475.33 | Round Off: 0.15 | GRAND TOTAL: 6232.00"
            ),
            usage_metadata=SimpleNamespace(total_token_count=250),
        )

    mock_instance = MagicMock()
    mock_instance.models.generate_content.side_effect = fake_generate_content

    with patch("google.genai.Client", return_value=mock_instance):
        pages = DocumentParserService.parse_document(str(pdf_path), "application/pdf")

    assert len(pages) == 2
    assert call_counter["n"] == 2
    assert all(p.engine == "gemini_vision_ocr" for p in pages)
    assert all(p.confidence >= 0.95 for p in pages)
    joined = "\n".join(p.text for p in pages)
    assert "CBE/26-27/A 862" in joined
    assert "6232.00" in joined


def test_reprocess_clears_stale_rows_and_handles_missing_file(client, test_org_and_admin, db_session, tmp_path):
    org = test_org_and_admin["org"]
    user = test_org_and_admin["user"]
    hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    # 1. Missing original file returns 404 cleanly
    missing_doc = Document(
        organization_id=org.id,
        user_id=user.id,
        file_name="gone.pdf",
        file_path=str(tmp_path / "does_not_exist.pdf"),
        file_size=123,
        mime_type="application/pdf",
        file_hash_sha256="a" * 64,
        status="NEEDS_REVIEW",
    )
    db_session.add(missing_doc)
    db_session.commit()
    resp_missing = client.post(f"/api/v1/documents/{missing_doc.id}/reprocess", headers=hdr)
    assert resp_missing.status_code == 404
    assert "re-upload" in resp_missing.json()["detail"].lower()

    # 2. Valid scanned PDF reprocess clears stale pages/fields/invoice before re-running workflow
    pdf_path = tmp_path / "scan_reprocess.pdf"
    _make_image_only_pdf(pdf_path, ["Page 1", "Page 2"])

    doc = Document(
        organization_id=org.id,
        user_id=user.id,
        file_name="scan_reprocess.pdf",
        file_path=str(pdf_path),
        file_size=pdf_path.stat().st_size,
        mime_type="application/pdf",
        file_hash_sha256="b" * 64,
        status="NEEDS_REVIEW",
    )
    db_session.add(doc)
    db_session.flush()
    db_session.add(
        DocumentPage(
            document_id=doc.id,
            page_number=1,
            extracted_text="[Scanned PDF Page 1]",
            ocr_engine="pdf_scanned_ocr",
            confidence=0.85,
            page_metadata={},
        )
    )
    db_session.add(
        ExtractedField(
            document_id=doc.id,
            field_name="invoice_number",
            field_value=None,
            confidence=0.0,
            source_page=1,
        )
    )
    db_session.add(
        Invoice(
            document_id=doc.id,
            organization_id=org.id,
            invoice_number="INV-UNKNOWN",
            invoice_date="2026-11-01",
            grand_total=0,
        )
    )
    db_session.commit()

    def fake_ocr(file_path, mime_type, tenant_privacy_mode=False):
        return [
            SimpleNamespace(
                page_number=1,
                text="SALES INVOICE\nTomson Electronics Private Limited\nGSTIN: 33AAJCT0367K1Z6\nInvoice No: CBE/26-27/A 862\nDate: 17-Dec-2026",
                engine="gemini_vision_ocr",
                confidence=0.96,
                metadata={"total_pages": 2},
            ),
            SimpleNamespace(
                page_number=2,
                text="Total: 5281.19\nCGST: 475.33\nSGST: 475.33\nRound Off: 0.15\nGrand Total: 6232.00",
                engine="gemini_vision_ocr",
                confidence=0.96,
                metadata={"total_pages": 2},
            ),
        ]

    extracted_payload = {
        "invoice_number": "CBE/26-27/A 862",
        "invoice_date": "2026-12-17",
        "due_date": None,
        "supplier_name": "Tomson Electronics Private Limited",
        "supplier_gstin": "33AAJCT0367K1Z6",
        "customer_name": "M/s. INTELLEKT GENIE PRIVATE LIMITED",
        "customer_gstin": "33AAICI3331D1Z3",
        "currency": "INR",
        "subtotal": 5281.19,
        "taxable_amount": 5281.19,
        "cgst": 475.33,
        "sgst": 475.33,
        "igst": 0.0,
        "total_tax": 950.66,
        "discount": 0.0,
        "other_charges": 0.15,
        "grand_total": 6232.00,
        "line_items": [],
        "confidence_scores": {"invoice_number": 0.99, "grand_total": 0.99},
    }

    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db_session.get_bind())

    with patch("app.agents.nodes.SessionLocal", TestSessionLocal), patch.object(
        DocumentParserService, "parse_document", side_effect=fake_ocr
    ), patch.object(
        LLMService, "classify_document", return_value=("GST Invoice", 0.99, {"reason": "mocked"})
    ), patch.object(
        LLMService, "extract_invoice_data", return_value=(extracted_payload, 900, 0.000225)
    ):
        resp = client.post(f"/api/v1/documents/{doc.id}/reprocess", headers=hdr)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["pages"]) == 2
    assert all(p["ocr_engine"] == "gemini_vision_ocr" for p in body["pages"])
    assert body["invoice"]["invoice_number"] == "CBE/26-27/A 862"
    assert float(body["invoice"]["grand_total"]) == 6232.0
    assert body["validations"][0]["status"] == "PASSED"
    due_field = next(f for f in body["extracted_fields"] if f["field_name"] == "due_date")
    assert due_field["field_value"] is None
    assert due_field["confidence"] == 0.0


def test_parse_json_object_and_round_off_math_validation():
    parsed = LLMService._parse_json_object('```json\n{"invoice_number": "CBE/26-27/A 862", "grand_total": 6232.0}\n```')
    assert parsed == {"invoice_number": "CBE/26-27/A 862", "grand_total": 6232.0}
    assert LLMService._parse_json_object("not valid json") is None

    status, is_valid, errors, warnings, _ = ValidationEngine.validate_invoice(
        {
            "invoice_number": "CBE/26-27/A 862",
            "invoice_date": "2026-12-17",
            "supplier_name": "Tomson Electronics Private Limited",
            "supplier_gstin": "33AAJCT0367K1Z6",
            "subtotal": 5281.19,
            "taxable_amount": 5281.19,
            "cgst": 475.33,
            "sgst": 475.33,
            "igst": 0.0,
            "total_tax": 950.66,
            "discount": 0.0,
            "other_charges": 0.15,
            "grand_total": 6232.00,
        }
    )
    assert is_valid is True
    assert status == "PASSED"
    assert errors == []
    assert warnings == []


def test_raw_pdf_auto_deleted_after_successful_extraction(client, test_org_and_admin, db_session, tmp_path, monkeypatch):
    import os
    from app.api.v1.documents import PURGED_FILE_SENTINEL, _purge_raw_upload_if_enabled
    from app.api.deps import AuthenticatedContext

    org = test_org_and_admin["org"]
    user = test_org_and_admin["user"]
    hdr = {"Authorization": f"Bearer {test_org_and_admin['token']}"}

    upload_dir = tmp_path / "uploads"
    org_dir = upload_dir / org.id
    org_dir.mkdir(parents=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(settings, "DELETE_RAW_UPLOAD_AFTER_EXTRACTION", True)

    ctx = AuthenticatedContext(user=user, organization_id=org.id, role="Admin")

    # 1. Failed extraction keeps raw file on disk for retry
    failed_file = org_dir / "failed.pdf"
    failed_file.write_bytes(b"%PDF-1.4 failed")
    failed_doc = Document(
        organization_id=org.id,
        user_id=user.id,
        file_name="failed.pdf",
        file_path=str(failed_file),
        file_size=15,
        mime_type="application/pdf",
        file_hash_sha256="c" * 64,
        status="FAILED",
    )
    db_session.add(failed_doc)
    db_session.commit()
    _purge_raw_upload_if_enabled(db_session, failed_doc, ctx)
    assert os.path.exists(failed_file)
    assert failed_doc.file_path == str(failed_file)

    # 2. Successful extraction deletes raw file and marks purged sentinel
    ok_file = org_dir / "ok.pdf"
    ok_file.write_bytes(b"%PDF-1.4 extracted")
    ok_doc = Document(
        organization_id=org.id,
        user_id=user.id,
        file_name="ok.pdf",
        file_path=str(ok_file),
        file_size=18,
        mime_type="application/pdf",
        file_hash_sha256="d" * 64,
        status="NEEDS_REVIEW",
    )
    db_session.add(ok_doc)
    db_session.commit()
    _purge_raw_upload_if_enabled(db_session, ok_doc, ctx)
    db_session.refresh(ok_doc)
    assert not os.path.exists(ok_file)
    assert ok_doc.file_path == PURGED_FILE_SENTINEL

    dl = client.get(f"/api/v1/documents/{ok_doc.id}/download", headers=hdr)
    assert dl.status_code == 404
    assert "automatically deleted" in dl.json()["detail"].lower()

    rp = client.post(f"/api/v1/documents/{ok_doc.id}/reprocess", headers=hdr)
    assert rp.status_code == 404
    assert "automatically deleted" in rp.json()["detail"].lower()

    # 3. Deleting the document metadata succeeds cleanly even after raw file was purged
    del_res = client.delete(f"/api/v1/documents/{ok_doc.id}", headers=hdr)
    assert del_res.status_code == 200
