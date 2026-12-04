import io
import os
import uuid
import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from typing import Tuple, Optional

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.core.config import settings


def _fmt_inr(val: Decimal) -> str:
    return f"Rs. {val:,.2f}"


def generate_academy_receipt_pdf(
    *,
    organization_id: str,
    academy_name: str,
    academy_gstin: Optional[str],
    academy_address: Optional[str],
    academy_phone: Optional[str],
    invoice_number: str,
    document_type: str,
    student_name: str,
    parent_name: Optional[str],
    ia_admission_number: str,
    roll_number: Optional[str] = None,
    class_board: str,
    total_agreed_fee: Decimal,
    previously_paid_amount: Optional[Decimal] = None,
    payment_amount: Decimal,
    total_paid_amount: Decimal,
    remaining_balance: Decimal,
    payment_method: Optional[str],
    transaction_reference: Optional[str],
    automation_event_id: Optional[str] = None,
    installment_number: int,
    installment_number_authoritative: bool = True,
    payment_date: Optional[str],
    payment_detection_timestamp: Optional[str] = None,
    next_payment_due_date: Optional[str],
    is_gst_applicable: bool,
    gst_rate: Decimal,
    taxable_amount: Decimal,
    cgst: Decimal,
    sgst: Decimal,
    igst: Decimal,
    sac_code: str = "999293",
    subjects: Optional[str] = None,
    academic_year: Optional[str] = None,
    verification_status: Optional[str] = None,
    signature_label: Optional[str] = None,
    generated_at: Optional[str] = None,
    is_mock: bool = False,
) -> Tuple[str, str, bytes]:
    """
    Deterministically renders an academy-branded A4 PDF (Payment Acknowledgement,
    Verified Official Receipt, Tax Invoice, Bill of Supply, or Test Receipt)
    into an in-memory buffer for PostgreSQL BYTEA persistence.
    Returns: (pdf_storage_path, sha256_hex, pdf_bytes)
    """
    mode_folder = "mock" if is_mock else "live"
    base_upload_dir = os.path.abspath(settings.UPLOAD_DIR)
    target_dir = os.path.abspath(os.path.join(base_upload_dir, organization_id, "academy", mode_folder))

    file_name = f"{uuid.uuid4()}.pdf"
    pdf_path = os.path.abspath(os.path.join(target_dir, file_name))

    if not pdf_path.startswith(base_upload_dir):
        raise ValueError("Security violation: PDF destination outside allowed storage directory.")

    gen_date_str = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    is_ack = document_type == "PAYMENT_ACKNOWLEDGEMENT"
    is_test_doc = is_mock or document_type == "TEST_RECEIPT"

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Diagonal watermark for test/mock mode
    if is_test_doc:
        c.saveState()
        c.setFillColor(colors.Color(0.92, 0.25, 0.25, alpha=0.14))
        c.setFont("Helvetica-Bold", 44)
        c.translate(width / 2, height / 2)
        c.rotate(38)
        c.drawCentredString(0, 20, "MOCK / TEST DOCUMENT")
        c.setFont("Helvetica-Bold", 18)
        c.drawCentredString(0, -16, "NOT FOR PRODUCTION ACCOUNTING")
        c.restoreState()

    navy = colors.HexColor("#0F2544")
    accent = colors.HexColor("#1D4ED8")
    slate = colors.HexColor("#475569")
    light_bg = colors.HexColor("#F8FAFC")
    border_col = colors.HexColor("#CBD5E1")

    # Header Banner with Academy Monogram
    c.setFillColor(navy)
    c.rect(0, height - 38 * mm, width, 38 * mm, fill=1, stroke=0)

    c.setFillColor(accent)
    c.roundRect(18 * mm, height - 25 * mm, 13 * mm, 13 * mm, 3, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(24.5 * mm, height - 20.5 * mm, "IA")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(35 * mm, height - 16 * mm, academy_name[:42])

    c.setFont("Helvetica", 9)
    sub_y = height - 22.5 * mm
    if academy_address:
        c.drawString(35 * mm, sub_y, academy_address[:72])
        sub_y -= 4.2 * mm
    contact_line = []
    if academy_phone:
        contact_line.append(f"Phone: {academy_phone}")
    if is_gst_applicable and academy_gstin:
        contact_line.append(f"GSTIN: {academy_gstin}")
    if contact_line:
        c.drawString(35 * mm, sub_y, "  |  ".join(contact_line))

    if is_test_doc and is_ack:
        doc_title = "TEST PAYMENT ACKNOWLEDGEMENT"
    elif is_ack:
        doc_title = "PAYMENT ACKNOWLEDGEMENT"
    elif document_type == "TEST_RECEIPT" or is_test_doc:
        doc_title = "TEST FEE RECEIPT"
    elif document_type == "TAX_INVOICE":
        doc_title = "TAX INVOICE"
    elif document_type == "BILL_OF_SUPPLY":
        doc_title = "BILL OF SUPPLY"
    else:
        doc_title = "VERIFIED OFFICIAL FEE RECEIPT"

    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(width - 18 * mm, height - 15.5 * mm, doc_title)
    c.setFont("Helvetica", 9)
    c.drawRightString(width - 18 * mm, height - 22 * mm, f"Doc No: {invoice_number}")
    c.drawRightString(width - 18 * mm, height - 27.5 * mm, f"Generated: {gen_date_str}")
    if payment_date:
        c.drawRightString(width - 18 * mm, height - 33 * mm, f"Payment Date: {payment_date}")

    # Notice Strip for Acknowledgements or Test Mode
    y = height - 45 * mm
    if is_ack or is_test_doc:
        banner_bg = colors.HexColor("#FEF3C7") if is_ack else colors.HexColor("#FEE2E2")
        banner_fg = colors.HexColor("#92400E") if is_ack else colors.HexColor("#991B1B")
        c.setFillColor(banner_bg)
        c.roundRect(18 * mm, y - 7 * mm, width - 36 * mm, 7 * mm, 3, fill=1, stroke=0)
        c.setFillColor(banner_fg)
        c.setFont("Helvetica-Bold", 8)
        if is_test_doc and is_ack:
            banner_text = "TEST PAYMENT ACKNOWLEDGEMENT — CUMULATIVE FEE SYNC PREVIEW (NOT AN OFFICIAL RECEIPT)"
        elif is_ack:
            banner_text = "PAYMENT ACKNOWLEDGEMENT — DERIVED FROM CUMULATIVE FEE_PAID UPDATE (NOT AN OFFICIAL BANK/TAX RECEIPT)"
        else:
            banner_text = "TEST RECEIPT — MOCK ENVIRONMENT DOCUMENT (NOT VALID FOR PRODUCTION ACCOUNTING)"
        c.drawCentredString(width / 2, y - 4.7 * mm, banner_text)
        y -= 10 * mm

    # Student & Event/Payment Meta Box
    box_h = 44 * mm
    c.setFillColor(light_bg)
    c.setStrokeColor(border_col)
    c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 4, fill=1, stroke=1)

    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(23 * mm, y - 6.5 * mm, "STUDENT & ACADEMIC DETAILS")
    c.drawString(110 * mm, y - 6.5 * mm, "PAYMENT & EVENT DETAILS")

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 8.8)
    c.drawString(23 * mm, y - 13 * mm, f"Student Name: {student_name[:34]}")
    c.drawString(23 * mm, y - 18.5 * mm, f"Roll / ID No: {(roll_number or ia_admission_number)[:32]}")
    c.drawString(23 * mm, y - 24 * mm, f"Class & Board: {class_board[:34]}")
    c.drawString(23 * mm, y - 29.5 * mm, f"Subjects: {(subjects or 'Not Specified')[:36]}")
    c.drawString(23 * mm, y - 35 * mm, f"Academic Year: {academic_year or 'Not Specified'}")
    if parent_name:
        c.drawString(23 * mm, y - 40.5 * mm, f"Parent / Guardian: {parent_name[:30]}")

    ver_label = verification_status or (
        "Cumulative Fee Sync (Pending Official Verification)"
        if is_ack
        else ("Test / Mock Mode" if is_test_doc else "Verified Official Receipt")
    )
    ref_line = (
        f"Txn Reference: {transaction_reference[:28]}"
        if transaction_reference
        else (f"Event ID: {automation_event_id[:30]}" if automation_event_id else "Reference: Cumulative Fee Sync")
    )
    mode_display = payment_method or ("Cumulative Fee Sync" if is_ack else "Not Specified")
    date_line = (
        f"Detected At: {payment_detection_timestamp[:26]}"
        if payment_detection_timestamp and not payment_date
        else f"Payment Date: {payment_date or 'Cumulative Sync'}"
    )
    due_display = next_payment_due_date if next_payment_due_date else ("Paid in Full" if remaining_balance == Decimal("0.00") else "Not Provided")

    c.drawString(110 * mm, y - 13 * mm, f"Installment: #{installment_number}" if installment_number_authoritative else f"Sequence: Payment Update #{installment_number}")
    c.drawString(110 * mm, y - 18.5 * mm, f"Source / Mode: {mode_display[:30]}")
    c.drawString(110 * mm, y - 24 * mm, ref_line)
    c.drawString(110 * mm, y - 29.5 * mm, date_line)
    c.drawString(110 * mm, y - 35 * mm, f"Next Due Date: {due_display[:28]}")
    c.drawString(110 * mm, y - 40.5 * mm, f"Verification: {ver_label[:30]}")

    # Fee & Tax Breakdown Table
    y = y - box_h - 8 * mm
    c.setFillColor(navy)
    c.rect(18 * mm, y - 8 * mm, width - 36 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(22 * mm, y - 5.5 * mm, "Description")
    c.drawString(116 * mm, y - 5.5 * mm, "SAC / Status")
    c.drawRightString(width - 22 * mm, y - 5.5 * mm, "Amount (INR)")

    y -= 8 * mm
    line_label = (
        f"Detected Fee Increase — Update #{installment_number} ({class_board[:24]})"
        if is_ack
        else (
            f"Tuition Fee — Installment #{installment_number} ({class_board[:28]})"
            if installment_number_authoritative
            else f"Tuition & Academic Fee Payment ({class_board[:28]})"
        )
    )
    rows = [
        (line_label, sac_code if is_gst_applicable else "Exempt", _fmt_inr(taxable_amount if is_gst_applicable else payment_amount)),
    ]
    if is_gst_applicable:
        if igst > Decimal("0.00"):
            rows.append((f"IGST @ {gst_rate}%", "Tax", _fmt_inr(igst)))
        else:
            half_rate = gst_rate / Decimal("2")
            rows.append((f"CGST @ {half_rate}%", "Tax", _fmt_inr(cgst)))
            rows.append((f"SGST @ {half_rate}%", "Tax", _fmt_inr(sgst)))
    else:
        rows.append(("GST Tax Status: Non-GST / Educational Fee Exemption", "N/A", "Rs. 0.00"))

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    for desc, sac, amt in rows:
        c.setStrokeColor(border_col)
        c.rect(18 * mm, y - 8.5 * mm, width - 36 * mm, 8.5 * mm, fill=0, stroke=1)
        c.drawString(22 * mm, y - 5.7 * mm, desc[:55])
        c.drawString(116 * mm, y - 5.7 * mm, sac)
        c.drawRightString(width - 22 * mm, y - 5.7 * mm, amt)
        y -= 8.5 * mm

    # Highlight Row
    c.setFillColor(colors.HexColor("#EFF6FF"))
    c.rect(18 * mm, y - 9.5 * mm, width - 36 * mm, 9.5 * mm, fill=1, stroke=1)
    c.setFillColor(accent)
    c.setFont("Helvetica-Bold", 10.5)
    highlight_label = "NEWLY DETECTED PAYMENT AMOUNT" if is_ack else "AMOUNT RECEIVED (THIS INSTALLMENT)"
    c.drawString(22 * mm, y - 6.5 * mm, highlight_label)
    c.drawRightString(width - 22 * mm, y - 6.5 * mm, _fmt_inr(payment_amount))
    y -= 16 * mm

    # Student Fee Summary Box
    is_fully_paid = remaining_balance == Decimal("0.00")
    payment_status_label = "Fully Paid" if is_fully_paid else "Partially Paid"
    status_color = colors.HexColor("#047857") if is_fully_paid else colors.HexColor("#B45309")

    summary_h = 38 * mm if previously_paid_amount is not None else 33 * mm
    c.setFillColor(light_bg)
    c.setStrokeColor(border_col)
    c.roundRect(18 * mm, y - summary_h, width - 36 * mm, summary_h, 4, fill=1, stroke=1)
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(23 * mm, y - 6.5 * mm, "STUDENT FEE ACCOUNT SUMMARY")
    c.setFillColor(status_color)
    c.drawRightString(width - 23 * mm, y - 6.5 * mm, f"Status: {payment_status_label}")

    row_y = y - 13 * mm
    c.setFont("Helvetica", 9.2)
    c.setFillColor(colors.black)
    c.drawString(23 * mm, row_y, "Total Agreed Academic Fee:")
    c.drawRightString(width - 23 * mm, row_y, _fmt_inr(total_agreed_fee))
    row_y -= 5.5 * mm

    if previously_paid_amount is not None:
        c.drawString(23 * mm, row_y, "Previously Paid Amount:")
        c.drawRightString(width - 23 * mm, row_y, _fmt_inr(previously_paid_amount))
        row_y -= 5.5 * mm

    c.drawString(23 * mm, row_y, "Cumulative Paid Amount:")
    c.setFillColor(colors.HexColor("#047857"))
    c.setFont("Helvetica-Bold", 9.2)
    c.drawRightString(width - 23 * mm, row_y, _fmt_inr(total_paid_amount))
    row_y -= 6 * mm

    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9.8)
    c.drawString(23 * mm, row_y, "Pending Fee Balance:")
    c.setFillColor(status_color)
    c.drawRightString(width - 23 * mm, row_y, _fmt_inr(remaining_balance))
    row_y -= 5 * mm

    c.setFillColor(slate)
    c.setFont("Helvetica", 8.2)
    c.drawString(23 * mm, row_y, f"Payment Status: {payment_status_label}")

    # Authorized Signature Section
    c.setStrokeColor(border_col)
    c.line(width - 82 * mm, 36 * mm, width - 18 * mm, 36 * mm)
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 8.5)
    default_sig = (
        "Automated Sync (Verification Pending)"
        if is_ack
        else ("Test Environment Signatory" if is_test_doc else "Authorized Academy Signatory")
    )
    c.drawRightString(width - 18 * mm, 31.5 * mm, signature_label or default_sig)

    # Footer
    c.setFillColor(slate)
    c.setFont("Helvetica", 7.8)
    footer_msg = (
        "Payment Acknowledgement generated from cumulative fee_paid increase via DocuMind AI. Does not constitute an official tax/bank receipt."
        if is_ack
        else (
            "Test Receipt generated in sandbox/mock mode via DocuMind AI. Not valid for accounting or statutory filings."
            if is_test_doc
            else "Official Payment Receipt verified and issued by Intellekt Academy via DocuMind AI."
        )
    )
    c.drawString(18 * mm, 20 * mm, footer_msg)
    c.drawString(
        18 * mm,
        15 * mm,
        f"Doc ID: {invoice_number}  |  Student Ref: {roll_number or ia_admission_number}  |  Generated: {gen_date_str}",
    )

    c.showPage()
    c.save()

    pdf_bytes = buffer.getvalue()
    sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()

    try:
        os.makedirs(target_dir, exist_ok=True)
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)
    except OSError:
        pass

    return pdf_path, sha256_hex, pdf_bytes
