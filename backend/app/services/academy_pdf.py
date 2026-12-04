import io
import os
import uuid
import hashlib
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
    parent_name: str,
    ia_admission_number: str,
    class_board: str,
    total_agreed_fee: Decimal,
    payment_amount: Decimal,
    total_paid_amount: Decimal,
    remaining_balance: Decimal,
    payment_method: str,
    transaction_reference: str,
    installment_number: int,
    installment_number_authoritative: bool = True,
    payment_date: str,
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
    is_mock: bool = False,
) -> Tuple[str, str, bytes]:
    """
    Deterministically renders an academy-branded A4 Fee Receipt / GST Tax Invoice PDF
    using ReportLab into an in-memory buffer for PostgreSQL BYTEA persistence, and
    optionally caches locally under UPLOAD_DIR/{org_id}/academy/{live|mock}/{uuid}.pdf.
    Returns: (pdf_storage_path, sha256_hex, pdf_bytes)
    """
    mode_folder = "mock" if is_mock else "live"
    base_upload_dir = os.path.abspath(settings.UPLOAD_DIR)
    target_dir = os.path.abspath(os.path.join(base_upload_dir, organization_id, "academy", mode_folder))

    file_name = f"{uuid.uuid4()}.pdf"
    pdf_path = os.path.abspath(os.path.join(target_dir, file_name))

    # Strict path containment guard
    if not pdf_path.startswith(base_upload_dir):
        raise ValueError("Security violation: PDF destination outside allowed storage directory.")

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Optional diagonal watermark for mock/test mode
    if is_mock:
        c.saveState()
        c.setFillColor(colors.Color(0.92, 0.25, 0.25, alpha=0.14))
        c.setFont("Helvetica-Bold", 46)
        c.translate(width / 2, height / 2)
        c.rotate(38)
        c.drawCentredString(0, 20, "MOCK / TEST RECEIPT")
        c.setFont("Helvetica-Bold", 20)
        c.drawCentredString(0, -18, "NOT FOR PRODUCTION ACCOUNTING")
        c.restoreState()

    # Header Banner with Academy Monogram
    navy = colors.HexColor("#0F2544")
    accent = colors.HexColor("#1D4ED8")
    slate = colors.HexColor("#475569")
    light_bg = colors.HexColor("#F8FAFC")
    border_col = colors.HexColor("#CBD5E1")

    c.setFillColor(navy)
    c.rect(0, height - 38 * mm, width, 38 * mm, fill=1, stroke=0)

    # Branded IA Monogram Badge
    c.setFillColor(accent)
    c.roundRect(18 * mm, height - 25 * mm, 13 * mm, 13 * mm, 3, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(24.5 * mm, height - 20.5 * mm, "IA")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 19)
    c.drawString(35 * mm, height - 16 * mm, academy_name)

    c.setFont("Helvetica", 9)
    sub_y = height - 22.5 * mm
    if academy_address:
        c.drawString(35 * mm, sub_y, academy_address[:75])
        sub_y -= 4.2 * mm
    contact_line = []
    if academy_phone:
        contact_line.append(f"Phone: {academy_phone}")
    if is_gst_applicable and academy_gstin:
        contact_line.append(f"GSTIN: {academy_gstin}")
    if contact_line:
        c.drawString(35 * mm, sub_y, "  |  ".join(contact_line))

    doc_title = (
        "PAYMENT ACKNOWLEDGEMENT" if document_type == "PAYMENT_ACKNOWLEDGEMENT"
        else "TAX INVOICE" if document_type == "TAX_INVOICE"
        else "BILL OF SUPPLY" if document_type == "BILL_OF_SUPPLY"
        else "OFFICIAL FEE RECEIPT"
    )
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(width - 18 * mm, height - 16 * mm, doc_title)
    c.setFont("Helvetica", 9.5)
    c.drawRightString(width - 18 * mm, height - 23 * mm, f"No: {invoice_number}")
    c.drawRightString(width - 18 * mm, height - 28.5 * mm, f"Date: {payment_date}")

    # Student & Payment Meta Cards
    y = height - 46 * mm
    c.setFillColor(light_bg)
    c.setStrokeColor(border_col)
    c.roundRect(18 * mm, y - 42 * mm, width - 36 * mm, 42 * mm, 4, fill=1, stroke=1)

    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(23 * mm, y - 7 * mm, "STUDENT & ADMISSION DETAILS")
    c.drawString(112 * mm, y - 7 * mm, "PAYMENT DETAILS")

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9)
    c.drawString(23 * mm, y - 13.5 * mm, f"Student Name: {student_name}")
    c.drawString(23 * mm, y - 19 * mm, f"Parent / Guardian: {parent_name}")
    c.drawString(23 * mm, y - 24.5 * mm, f"Roll / Admission No: {ia_admission_number}")
    c.drawString(23 * mm, y - 30 * mm, f"Class & Board: {class_board}")
    c.drawString(23 * mm, y - 35.5 * mm, f"Subjects: {(subjects or 'Not Specified')[:38]}  |  Year: {academic_year or 'N/A'}")

    ver_label = verification_status or (
        "Cumulative Fee Sync (Acknowledgement)" if document_type == "PAYMENT_ACKNOWLEDGEMENT" else "Verified Payment"
    )
    c.drawString(112 * mm, y - 13.5 * mm, f"Installment No: #{installment_number}" if installment_number_authoritative else "Installment No: Cumulative Sync")
    c.drawString(112 * mm, y - 19 * mm, f"Source / Mode: {payment_method}")
    c.drawString(112 * mm, y - 24.5 * mm, f"Document Event Ref: {transaction_reference[:28]}")
    due_display = next_payment_due_date if next_payment_due_date else ("Paid in Full" if remaining_balance == Decimal("0.00") else "Not Provided")
    c.drawString(112 * mm, y - 30 * mm, f"Next Due Date: {due_display}")
    c.drawString(112 * mm, y - 35.5 * mm, f"Verification: {ver_label[:34]}")

    # Fee & Tax Table
    y = y - 50 * mm
    c.setFillColor(navy)
    c.rect(18 * mm, y - 8 * mm, width - 36 * mm, 8 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(22 * mm, y - 5.5 * mm, "Description")
    c.drawString(112 * mm, y - 5.5 * mm, "SAC")
    c.drawRightString(width - 22 * mm, y - 5.5 * mm, "Amount (INR)")

    y -= 8 * mm
    inst_desc = f"Installment #{installment_number}" if installment_number_authoritative else "Confirmed Fee Payment"
    rows = [
        (f"Tuition & Academic Fee — {inst_desc} ({class_board})", sac_code if is_gst_applicable else "Exempt", _fmt_inr(taxable_amount if is_gst_applicable else payment_amount)),
    ]
    if is_gst_applicable:
        if igst > Decimal("0.00"):
            rows.append((f"IGST @ {gst_rate}%", "", _fmt_inr(igst)))
        else:
            half_rate = gst_rate / Decimal("2")
            rows.append((f"CGST @ {half_rate}%", "", _fmt_inr(cgst)))
            rows.append((f"SGST @ {half_rate}%", "", _fmt_inr(sgst)))
    else:
        rows.append(("GST Tax Status: Non-GST / Educational Fee Exemption", "", "Rs. 0.00"))

    c.setFillColor(colors.black)
    c.setFont("Helvetica", 9.5)
    for desc, sac, amt in rows:
        c.setStrokeColor(border_col)
        c.rect(18 * mm, y - 9 * mm, width - 36 * mm, 9 * mm, fill=0, stroke=1)
        c.drawString(22 * mm, y - 6 * mm, desc)
        c.drawString(112 * mm, y - 6 * mm, sac)
        c.drawRightString(width - 22 * mm, y - 6 * mm, amt)
        y -= 9 * mm

    # Total Paid Now Highlight Row
    c.setFillColor(colors.HexColor("#EFF6FF"))
    c.rect(18 * mm, y - 10 * mm, width - 36 * mm, 10 * mm, fill=1, stroke=1)
    c.setFillColor(accent)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(22 * mm, y - 6.8 * mm, "AMOUNT RECEIVED (THIS INSTALLMENT)")
    c.drawRightString(width - 22 * mm, y - 6.8 * mm, _fmt_inr(payment_amount))
    y -= 20 * mm

    # Student Account Balance Summary Box
    is_fully_paid = remaining_balance == Decimal("0.00")
    payment_status_label = "Fully Paid" if is_fully_paid else "Partially Paid"
    status_color = colors.HexColor("#047857") if is_fully_paid else colors.HexColor("#B45309")

    c.setFillColor(light_bg)
    c.setStrokeColor(border_col)
    c.roundRect(18 * mm, y - 34 * mm, width - 36 * mm, 34 * mm, 4, fill=1, stroke=1)
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(23 * mm, y - 7 * mm, "STUDENT FEE ACCOUNT SUMMARY")
    c.setFillColor(status_color)
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(width - 23 * mm, y - 7 * mm, f"Status: {payment_status_label}")

    c.setFont("Helvetica", 9.5)
    c.setFillColor(colors.black)
    c.drawString(23 * mm, y - 14 * mm, "Total Agreed Academic Fee:")
    c.drawRightString(width - 23 * mm, y - 14 * mm, _fmt_inr(total_agreed_fee))

    c.drawString(23 * mm, y - 20 * mm, "Total Paid to Date (Including This Receipt):")
    c.setFillColor(colors.HexColor("#047857"))
    c.setFont("Helvetica-Bold", 9.5)
    c.drawRightString(width - 23 * mm, y - 20 * mm, _fmt_inr(total_paid_amount))

    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(23 * mm, y - 26.5 * mm, "Remaining Fee Balance:")
    c.setFillColor(status_color)
    c.drawRightString(width - 23 * mm, y - 26.5 * mm, _fmt_inr(remaining_balance))

    c.setFillColor(slate)
    c.setFont("Helvetica", 8.5)
    c.drawString(23 * mm, y - 31.5 * mm, f"Payment Status: {payment_status_label}")

    # Authorized Signature Section
    c.setStrokeColor(border_col)
    c.line(width - 78 * mm, 42 * mm, width - 18 * mm, 42 * mm)
    c.setFillColor(navy)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawRightString(width - 18 * mm, 37.5 * mm, signature_label or "Authorized Signatory (Pending Academy Approval)")

    # Footer
    c.setFillColor(slate)
    c.setFont("Helvetica", 8)
    footer_msg = (
        "Payment Acknowledgement derived from cumulative fee_paid sync via DocuMind AI. Not an official tax/bank receipt."
        if document_type == "PAYMENT_ACKNOWLEDGEMENT"
        else "This is a computer-generated official receipt. Payment confirmed by Intellekt Academy and documented via DocuMind AI."
    )
    c.drawString(18 * mm, 22 * mm, footer_msg)
    c.drawString(
        18 * mm,
        17 * mm,
        f"Document Integrity Reference: {invoice_number}  |  Admission ID: {ia_admission_number}",
    )

    c.showPage()
    c.save()

    pdf_bytes = buffer.getvalue()
    sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()

    # Best-effort local disk cache (primary permanent storage is PostgreSQL BYTEA)
    try:
        os.makedirs(target_dir, exist_ok=True)
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)
    except OSError:
        pass

    return pdf_path, sha256_hex, pdf_bytes
