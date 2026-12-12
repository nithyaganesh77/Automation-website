import io
import os
import re
import uuid
import hashlib
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Tuple, Optional
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from app.core.config import settings

IST_TZ = timezone(timedelta(hours=5, minutes=30))

_FONTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "fonts"))
_FONT_REG_PATH = os.path.join(_FONTS_DIR, "DejaVuSans.ttf")
_FONT_BOLD_PATH = os.path.join(_FONTS_DIR, "DejaVuSans-Bold.ttf")

_HAS_UNICODE_FONT = False
try:
    if os.path.exists(_FONT_REG_PATH) and os.path.exists(_FONT_BOLD_PATH):
        pdfmetrics.registerFont(TTFont("DocuSans", _FONT_REG_PATH))
        pdfmetrics.registerFont(TTFont("DocuSans-Bold", _FONT_BOLD_PATH))
        _HAS_UNICODE_FONT = True
except Exception:
    _HAS_UNICODE_FONT = False

FONT_REGULAR = "DocuSans" if _HAS_UNICODE_FONT else "Helvetica"
FONT_BOLD = "DocuSans-Bold" if _HAS_UNICODE_FONT else "Helvetica-Bold"
RUPEE_PREFIX = "₹" if _HAS_UNICODE_FONT else "Rs. "


def format_indian_rupee(val: Decimal) -> str:
    """Format Decimal using Indian numbering system (e.g. ₹1,85,535.00)."""
    q = val.quantize(Decimal("0.01"))
    neg = q < 0
    s = f"{abs(q):.2f}"
    int_part, frac_part = s.split(".")
    if len(int_part) <= 3:
        grouped = int_part
    else:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        chunks = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        grouped = ",".join(reversed(chunks)) + "," + last3
    return f"{'-' if neg else ''}{RUPEE_PREFIX}{grouped}.{frac_part}"


def format_ist_timestamp(raw: Optional[str]) -> Optional[str]:
    """Normalize observed timestamp to 'YYYY-MM-DD HH:MM IST' without inventing missing values."""
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}\s+IST$", s):
        return s
    try:
        iso_candidate = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST_TZ).strftime("%Y-%m-%d %H:%M IST")
    except ValueError:
        return s


def _safe(text: Optional[str], fallback: str = "") -> str:
    if text is None:
        return escape(fallback)
    s = str(text).strip()
    return escape(s if s else fallback)


def generate_academy_receipt_pdf(
    *,
    organization_id: str,
    academy_name: str,
    academy_gstin: Optional[str],
    academy_address: Optional[str],
    academy_phone: Optional[str],
    academy_email: Optional[str] = None,
    invoice_number: str,
    document_type: str,
    student_name: str,
    parent_name: Optional[str],
    ia_admission_number: str,
    roll_number: Optional[str] = None,
    class_board: str,
    board: Optional[str] = None,
    student_class: Optional[str] = None,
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
    Deterministically renders an academy-branded A4 Payment Acknowledgement,
    Verified Official Receipt, Tax Invoice, Bill of Supply, or Test Receipt
    using ReportLab Platypus with automatic line wrapping, Indian rupee formatting,
    IST timestamps, and multi-page support.
    Returns: (pdf_storage_path, sha256_hex, pdf_bytes)
    """
    mode_folder = "mock" if is_mock else "live"
    base_upload_dir = os.path.abspath(settings.UPLOAD_DIR)
    target_dir = os.path.abspath(os.path.join(base_upload_dir, organization_id, "academy", mode_folder))

    file_name = f"{uuid.uuid4()}.pdf"
    pdf_path = os.path.abspath(os.path.join(target_dir, file_name))

    if not pdf_path.startswith(base_upload_dir):
        raise ValueError("Security violation: PDF destination outside allowed storage directory.")

    now_ist = datetime.now(IST_TZ)
    gen_date_str = generated_at or now_ist.strftime("%Y-%m-%d")
    is_ack = document_type == "PAYMENT_ACKNOWLEDGEMENT"
    is_test_doc = is_mock or document_type == "TEST_RECEIPT"

    navy = colors.HexColor("#0F2544")
    accent = colors.HexColor("#1D4ED8")
    slate = colors.HexColor("#475569")
    muted = colors.HexColor("#64748B")
    light_bg = colors.HexColor("#F8FAFC")
    border_col = colors.HexColor("#CBD5E1")
    emerald = colors.HexColor("#047857")
    amber = colors.HexColor("#B45309")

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

    # Typography styles
    st_brand = ParagraphStyle("Brand", fontName=FONT_BOLD, fontSize=16, leading=20, textColor=colors.white)
    st_brand_sub = ParagraphStyle("BrandSub", fontName=FONT_REGULAR, fontSize=8.2, leading=11, textColor=colors.HexColor("#CBD5E1"))
    st_title_r = ParagraphStyle("TitleR", fontName=FONT_BOLD, fontSize=11.5, leading=15, textColor=colors.white, alignment=TA_RIGHT)
    st_meta_r = ParagraphStyle("MetaR", fontName=FONT_REGULAR, fontSize=8.5, leading=11.5, textColor=colors.HexColor("#E2E8F0"), alignment=TA_RIGHT)
    st_sec = ParagraphStyle("Sec", fontName=FONT_BOLD, fontSize=9, leading=12, textColor=navy)
    st_lbl = ParagraphStyle("Lbl", fontName=FONT_BOLD, fontSize=8.2, leading=11.5, textColor=slate)
    st_val = ParagraphStyle("Val", fontName=FONT_REGULAR, fontSize=8.5, leading=11.8, textColor=colors.HexColor("#0F172A"))
    st_val_b = ParagraphStyle("ValB", fontName=FONT_BOLD, fontSize=8.8, leading=12, textColor=colors.HexColor("#0F172A"))
    st_th = ParagraphStyle("TH", fontName=FONT_BOLD, fontSize=8.8, leading=12, textColor=colors.white)
    st_th_r = ParagraphStyle("THR", fontName=FONT_BOLD, fontSize=8.8, leading=12, textColor=colors.white, alignment=TA_RIGHT)
    st_td = ParagraphStyle("TD", fontName=FONT_REGULAR, fontSize=8.6, leading=12, textColor=colors.HexColor("#0F172A"))
    st_td_r = ParagraphStyle("TDR", fontName=FONT_REGULAR, fontSize=8.8, leading=12, textColor=colors.HexColor("#0F172A"), alignment=TA_RIGHT)
    st_hi_l = ParagraphStyle("HiL", fontName=FONT_BOLD, fontSize=9.5, leading=13, textColor=accent)
    st_hi_r = ParagraphStyle("HiR", fontName=FONT_BOLD, fontSize=10.5, leading=13, textColor=accent, alignment=TA_RIGHT)
    st_sum_l = ParagraphStyle("SumL", fontName=FONT_REGULAR, fontSize=9, leading=13, textColor=colors.HexColor("#0F172A"))
    st_sum_r = ParagraphStyle("SumR", fontName=FONT_REGULAR, fontSize=9.2, leading=13, textColor=colors.HexColor("#0F172A"), alignment=TA_RIGHT)
    st_sum_rb = ParagraphStyle("SumRB", fontName=FONT_BOLD, fontSize=9.5, leading=13, textColor=emerald, alignment=TA_RIGHT)
    st_disc = ParagraphStyle("Disc", fontName=FONT_REGULAR, fontSize=8, leading=11.5, textColor=slate)
    st_sig = ParagraphStyle("Sig", fontName=FONT_BOLD, fontSize=8.5, leading=11, textColor=navy, alignment=TA_RIGHT)
    st_banner_ack = ParagraphStyle("BnkAck", fontName=FONT_BOLD, fontSize=8.2, leading=11.5, textColor=colors.HexColor("#92400E"), alignment=TA_CENTER)
    st_banner_tst = ParagraphStyle("BnkTst", fontName=FONT_BOLD, fontSize=8.2, leading=11.5, textColor=colors.HexColor("#991B1B"), alignment=TA_CENTER)

    buffer = io.BytesIO()
    page_w, page_h = A4
    margin_x = 16 * mm
    usable_w = page_w - 2 * margin_x

    def _draw_page_chrome(c, doc):
        c.saveState()
        if is_test_doc:
            c.setFillColor(colors.Color(0.92, 0.25, 0.25, alpha=0.13))
            c.setFont(FONT_BOLD, 40)
            c.translate(page_w / 2, page_h / 2)
            c.rotate(38)
            c.drawCentredString(0, 18, "MOCK / TEST DOCUMENT")
            c.setFont(FONT_BOLD, 16)
            c.drawCentredString(0, -14, "NOT FOR PRODUCTION ACCOUNTING")
        c.restoreState()

        c.saveState()
        c.setFont(FONT_REGULAR, 7.5)
        c.setFillColor(muted)
        c.drawString(
            margin_x,
            11 * mm,
            f"Doc No: {invoice_number}  |  Student ID: {roll_number or ia_admission_number}  |  Generated: {gen_date_str}",
        )
        c.drawRightString(page_w - margin_x, 11 * mm, f"Page {doc.page}")
        c.restoreState()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=14 * mm,
        bottomMargin=18 * mm,
        title=f"{doc_title} - {invoice_number}",
        author=academy_name,
    )

    story = []

    # 1. Header Banner Table (IA Monogram + Configurable Academy Details + Document Meta)
    contact_lines = []
    if academy_address:
        contact_lines.append(_safe(academy_address))
    contact_parts = []
    if academy_phone:
        contact_parts.append(f"Phone: {_safe(academy_phone)}")
    if academy_email:
        contact_parts.append(f"Email: {_safe(academy_email)}")
    if is_gst_applicable and academy_gstin:
        contact_parts.append(f"GSTIN: {_safe(academy_gstin)}")
    if contact_parts:
        contact_lines.append("  |  ".join(contact_parts))

    left_header = [Paragraph(_safe(academy_name), st_brand)]
    if contact_lines:
        left_header.append(Paragraph("<br/>".join(contact_lines), st_brand_sub))

    right_meta_lines = [
        f"Acknowledgement No: <b>{_safe(invoice_number)}</b>" if is_ack else f"Document No: <b>{_safe(invoice_number)}</b>",
        f"Generated Date: {_safe(gen_date_str)}",
    ]
    if payment_date:
        right_meta_lines.append(f"Payment Date: {_safe(payment_date)}")
    right_header = [
        Paragraph(_safe(doc_title), st_title_r),
        Paragraph("<br/>".join(right_meta_lines), st_meta_r),
    ]

    monogram = Table(
        [[Paragraph("<b>IA</b>", ParagraphStyle("Mono", fontName=FONT_BOLD, fontSize=13, textColor=colors.white, alignment=TA_CENTER))]],
        colWidths=[12 * mm],
        rowHeights=[12 * mm],
    )
    monogram.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), accent),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("ROUNDEDCORNERS", [3, 3, 3, 3]),
            ]
        )
    )

    header_tbl = Table(
        [[monogram, left_header, right_header]],
        colWidths=[15 * mm, usable_w * 0.50 - 15 * mm, usable_w * 0.50],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), navy),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (0, 0), 10),
                ("RIGHTPADDING", (0, 0), (0, 0), 6),
                ("LEFTPADDING", (1, 0), (1, 0), 4),
                ("RIGHTPADDING", (2, 0), (2, 0), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 12),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    story.append(header_tbl)
    story.append(Spacer(1, 4 * mm))

    # 2. Notice Strip for Test Mode
    if is_test_doc:
        banner_text = (
            "TEST PAYMENT ACKNOWLEDGEMENT — SANDBOX / MOCK PREVIEW (NOT VALID FOR PRODUCTION)"
            if is_ack
            else "TEST RECEIPT — MOCK ENVIRONMENT DOCUMENT (NOT VALID FOR PRODUCTION ACCOUNTING)"
        )
        banner_tbl = Table([[Paragraph(banner_text, st_banner_tst)]], colWidths=[usable_w])
        banner_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEE2E2")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(banner_tbl)
        story.append(Spacer(1, 4 * mm))

    # 3. Student & Payment Details Cards (wrapped cleanly, zero truncation!)
    is_fully_paid = remaining_balance == Decimal("0.00")
    payment_status_label = "Fully Paid" if is_fully_paid else "Partially Paid"
    due_display = (
        next_payment_due_date.strip()
        if next_payment_due_date and str(next_payment_due_date).strip()
        else ("Fully Paid" if is_fully_paid else "To Be Scheduled")
    )
    parent_display = parent_name.strip() if parent_name and str(parent_name).strip() else "Parent"
    detected_ist = format_ist_timestamp(payment_detection_timestamp)
    ver_label = (
        verification_status.strip()
        if verification_status and str(verification_status).strip()
        else ("Cumulative Fee Sync" if is_ack else ("Test / Mock Mode" if is_test_doc else "Verified Official Receipt"))
    )

    # Resolve Board & Class display cleanly
    board_display = board.strip() if board and str(board).strip() else None
    cls_display = student_class.strip() if student_class and str(student_class).strip() else None
    if cls_display and cls_display.isdigit():
        cls_display = f"Class {cls_display}"
    if not board_display and " - " in class_board:
        parts = [p.strip() for p in class_board.split(" - ", 1)]
        cls_display = cls_display or parts[0]
        board_display = parts[1]

    left_rows = [
        ("Student Name", student_name),
        ("Admission / Roll No.", roll_number or ia_admission_number),
        ("Parent / Guardian", parent_display),
    ]
    if board_display and cls_display:
        left_rows.append(("Class & Board", f"{cls_display} ({board_display})"))
    else:
        left_rows.append(("Class & Board", class_board))
    left_rows.append(("Subjects", subjects or "Not Specified"))
    left_rows.append(("Academic Year", academic_year or "Not Specified"))

    right_rows = [
        ("Installment No.", f"#{installment_number}" if installment_number_authoritative else f"Update #{installment_number}"),
        ("Verification", ver_label),
    ]
    if is_ack:
        if detected_ist:
            right_rows.append(("Observed At", detected_ist))
        if automation_event_id:
            right_rows.append(("Event Reference", automation_event_id))
    else:
        if payment_method:
            right_rows.append(("Payment Method", payment_method))
        if transaction_reference:
            right_rows.append(("Txn Reference", transaction_reference))
        elif automation_event_id:
            right_rows.append(("Event Reference", automation_event_id))
        if payment_date:
            right_rows.append(("Payment Date", payment_date))
        elif detected_ist:
            right_rows.append(("Observed At", detected_ist))
    right_rows.append(("Next Payment Due", due_display))
    right_rows.append(("Payment Status", payment_status_label))

    def _kv_table(title: str, pairs: list[tuple[str, str]], col_w: float) -> Table:
        data = [[Paragraph(_safe(title), st_sec), ""]]
        for k, v in pairs:
            data.append([Paragraph(f"{_safe(k)}:", st_lbl), Paragraph(_safe(v), st_val)])
        t = Table(data, colWidths=[col_w * 0.38, col_w * 0.62])
        t.setStyle(
            TableStyle(
                [
                    ("SPAN", (0, 0), (1, 0)),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                    ("BOTTOMPADDING", (0, 0), (1, 0), 5),
                ]
            )
        )
        return t

    half_w = (usable_w - 8 * mm) / 2
    meta_box = Table(
        [[_kv_table("STUDENT & ACADEMIC DETAILS", left_rows, half_w), _kv_table("PAYMENT & OBSERVATION DETAILS", right_rows, half_w)]],
        colWidths=[usable_w / 2, usable_w / 2],
    )
    meta_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), light_bg),
                ("BOX", (0, 0), (-1, -1), 0.75, border_col),
                ("LINEAFTER", (0, 0), (0, -1), 0.5, border_col),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(meta_box)
    story.append(Spacer(1, 5 * mm))

    # 4. Payment Line-Item Table
    line_desc = (
        f"Observed Cumulative Fee Increase — Installment #{installment_number} ({class_board})"
        if is_ack
        else (
            f"Academic Tuition Fee — Installment #{installment_number} ({class_board})"
            if installment_number_authoritative
            else f"Academic Tuition Fee Payment ({class_board})"
        )
    )
    table_data = [
        [Paragraph("Description", st_th), Paragraph("Classification", st_th), Paragraph("Amount (INR)", st_th_r)],
        [
            Paragraph(_safe(line_desc), st_td),
            Paragraph(_safe(sac_code if is_gst_applicable else "Non-GST"), st_td),
            Paragraph(format_indian_rupee(taxable_amount if is_gst_applicable else payment_amount), st_td_r),
        ],
    ]
    if is_gst_applicable:
        if igst > Decimal("0.00"):
            table_data.append([Paragraph(f"IGST @ {gst_rate}%", st_td), Paragraph("Tax", st_td), Paragraph(format_indian_rupee(igst), st_td_r)])
        else:
            half_rate = gst_rate / Decimal("2")
            table_data.append([Paragraph(f"CGST @ {half_rate}%", st_td), Paragraph("Tax", st_td), Paragraph(format_indian_rupee(cgst), st_td_r)])
            table_data.append([Paragraph(f"SGST @ {half_rate}%", st_td), Paragraph("Tax", st_td), Paragraph(format_indian_rupee(sgst), st_td_r)])

    hi_label = "NEWLY DETECTED PAYMENT AMOUNT" if is_ack else "AMOUNT RECEIVED (THIS INSTALLMENT)"
    table_data.append([Paragraph(hi_label, st_hi_l), "", Paragraph(format_indian_rupee(payment_amount), st_hi_r)])

    fee_tbl = Table(table_data, colWidths=[usable_w * 0.62, usable_w * 0.16, usable_w * 0.22], repeatRows=1)
    last_row = len(table_data) - 1
    fee_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), navy),
                ("BACKGROUND", (0, last_row), (-1, last_row), colors.HexColor("#EFF6FF")),
                ("SPAN", (0, last_row), (1, last_row)),
                ("GRID", (0, 0), (-1, -1), 0.5, border_col),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6.5),
            ]
        )
    )
    story.append(fee_tbl)
    story.append(Spacer(1, 5 * mm))

    # 5. Student Fee Account Summary Box
    status_hex = "#047857" if is_fully_paid else "#B45309"
    st_bal_r = ParagraphStyle("BalR", fontName=FONT_BOLD, fontSize=10, leading=13, textColor=colors.HexColor(status_hex), alignment=TA_RIGHT)
    st_stat_r = ParagraphStyle("StatR", fontName=FONT_BOLD, fontSize=9.2, leading=12, textColor=colors.HexColor(status_hex), alignment=TA_RIGHT)

    sum_rows = [
        [Paragraph("STUDENT FEE ACCOUNT SUMMARY", st_sec), Paragraph(f"Status: {_safe(payment_status_label)}", st_stat_r)],
        [Paragraph("Total Agreed Academic Fee", st_sum_l), Paragraph(format_indian_rupee(total_agreed_fee), st_sum_r)],
    ]
    if previously_paid_amount is not None:
        sum_rows.append([Paragraph("Previously Paid Amount", st_sum_l), Paragraph(format_indian_rupee(previously_paid_amount), st_sum_r)])
    sum_rows.append([Paragraph("Newly Detected Payment Amount" if is_ack else "Current Payment Amount", st_sum_l), Paragraph(format_indian_rupee(payment_amount), st_sum_r)])
    sum_rows.append([Paragraph("Total Cumulative Paid Amount", st_val_b), Paragraph(format_indian_rupee(total_paid_amount), st_sum_rb)])
    sum_rows.append([Paragraph("Remaining Fee Balance", st_val_b), Paragraph(format_indian_rupee(remaining_balance), st_bal_r)])
    sum_rows.append([Paragraph("Next Payment Due Date", st_sum_l), Paragraph(_safe(due_display), st_sum_r)])

    sum_tbl = Table(sum_rows, colWidths=[usable_w * 0.65, usable_w * 0.35])
    sum_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), light_bg),
                ("BOX", (0, 0), (-1, -1), 0.75, border_col),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, border_col),
                ("LINEABOVE", (0, -2), (-1, -2), 0.5, border_col),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(sum_tbl)
    story.append(Spacer(1, 6 * mm))

    # 6. Clear, Readable Disclaimer Box
    if is_ack:
        disclaimer_text = (
            "<b>Acknowledgement Notice:</b> This payment acknowledgement is generated from an observed cumulative fee update "
            "recorded in the academy management system. It does not constitute an independently verified bank receipt or official tax invoice."
        )
        disc_bg = colors.HexColor("#FFFBEB")
        disc_border = colors.HexColor("#FDE68A")
    elif is_test_doc:
        disclaimer_text = (
            "<b>Test Document Notice:</b> Generated in isolated mock/test mode via DocuMind AI. "
            "Not valid for accounting, statutory filings, or production parent distribution."
        )
        disc_bg = colors.HexColor("#FEF2F2")
        disc_border = colors.HexColor("#FECACA")
    else:
        disclaimer_text = (
            "<b>Verification Notice:</b> This official payment receipt is issued by Intellekt Academy based on verified payment records."
        )
        disc_bg = light_bg
        disc_border = border_col

    disc_tbl = Table([[Paragraph(disclaimer_text, st_disc)]], colWidths=[usable_w])
    disc_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), disc_bg),
                ("BOX", (0, 0), (-1, -1), 0.6, disc_border),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(disc_tbl)
    story.append(Spacer(1, 8 * mm))

    # 7. Signatory Line
    default_sig = (
        "Intellekt Academy — Cumulative Fee Sync Acknowledgement"
        if is_ack
        else ("Test Environment Signatory" if is_test_doc else "Authorized Academy Signatory")
    )
    story.append(Paragraph(_safe(signature_label or default_sig), st_sig))

    doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)

    pdf_bytes = buffer.getvalue()
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
        raise RuntimeError("PDF renderer returned empty or invalid PDF stream.")
    sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()

    try:
        os.makedirs(target_dir, exist_ok=True)
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)
    except OSError:
        pass

    return pdf_path, sha256_hex, pdf_bytes
