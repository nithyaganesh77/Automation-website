import io
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional
from app.core.logging import logger
from app.core.config import settings

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

try:
    import docx
except ImportError:
    docx = None

try:
    import openpyxl
except ImportError:
    openpyxl = None

try:
    from PIL import Image
except ImportError:
    Image = None

MAX_SCANNED_OCR_PAGES = 15
VISION_OCR_PROMPT = (
    "Transcribe ALL visible text from this scanned document/invoice page verbatim. "
    "Preserve headers, supplier/customer names, addresses, GSTIN, PAN, IRN, AckNo, Invoice No, "
    "LPO/PO numbers, dates, EVERY line item row (S.No., Description, HSN/SAC, UoM, Qty, Unit Price, "
    "CGST%, CGST Amt, SGST%, SGST Amt, IGST, Amount), HSN summary tables, Tax Breakup, "
    "Round Off, Total Tax, Grand Total, and bank/terms details. "
    "Format table rows clearly using ' | ' column separators. "
    "Do not skip, summarize, or invent any number or word."
)


class ExtractedPageResult:
    def __init__(self, page_number: int, text: str, engine: str, confidence: float, metadata: Dict[str, Any] = None):
        self.page_number = page_number
        self.text = text
        self.engine = engine
        self.confidence = confidence
        self.metadata = metadata or {}


class DocumentParserService:
    @classmethod
    def parse_document(
        cls,
        file_path: str,
        mime_type: str,
        tenant_privacy_mode: bool = False,
    ) -> List[ExtractedPageResult]:
        """
        Parses multi-page documents (PDF, DOCX, XLSX, images) and extracts text per page.
        For scanned (image-only) PDF pages, renders each page with PyMuPDF and runs
        Gemini Vision OCR when AI Vision is enabled and privacy mode allows external calls.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        ext = file_path.split(".")[-1].lower()

        if ext == "pdf" or "pdf" in mime_type:
            return cls._parse_pdf(file_path, tenant_privacy_mode=tenant_privacy_mode)
        elif ext in ["docx"] or "wordprocessingml" in mime_type:
            return cls._parse_docx(file_path)
        elif ext in ["xlsx"] or "spreadsheetml" in mime_type:
            return cls._parse_xlsx(file_path)
        elif ext in ["png", "jpg", "jpeg"] or "image" in mime_type:
            return cls._parse_image(file_path, tenant_privacy_mode=tenant_privacy_mode)
        else:
            return cls._parse_plain_text(file_path)

    @classmethod
    def _ocr_image_bytes_with_gemini(
        cls,
        image_bytes: bytes,
        page_label: str = "page",
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Transcribes a single rendered PNG/image page using Gemini Vision.
        Returns: (transcribed_text, error_message).
        """
        if settings.DISABLE_EXTERNAL_AI:
            return None, "Privacy mode active (external AI disabled)"
        if not settings.GEMINI_API_KEY:
            return None, "GEMINI_API_KEY is not configured"
        if not Image:
            return None, "Pillow (PIL) is not installed"

        last_err: Optional[str] = None
        for attempt in range(2):
            try:
                from google import genai
                from app.services.llm import AI_METRICS

                client = genai.Client(api_key=settings.GEMINI_API_KEY)
                with Image.open(io.BytesIO(image_bytes)) as img:
                    img.load()
                    res = client.models.generate_content(
                        model=settings.GEMINI_MODEL,
                        contents=[img, VISION_OCR_PROMPT],
                    )
                text = (res.text or "").strip() if res else ""
                if text:
                    try:
                        tokens = getattr(getattr(res, "usage_metadata", None), "total_token_count", 0) or 0
                        AI_METRICS["gemini_requests"] += 1
                        AI_METRICS["gemini_tokens"] += int(tokens)
                        AI_METRICS["last_active_provider"] = "gemini"
                        AI_METRICS["gemini_status"] = "ONLINE"
                    except Exception:
                        pass
                    return text, None
                last_err = "Empty transcription returned by Gemini Vision"
            except Exception as e:
                last_err = str(e)
                logger.warning(f"Gemini vision OCR failed for {page_label} (attempt {attempt + 1}): {e}")
                try:
                    from app.services.llm import AI_METRICS
                    AI_METRICS["gemini_failures"] += 1
                except Exception:
                    pass
                if attempt == 0:
                    time.sleep(0.75)

        return None, last_err

    @classmethod
    def _parse_pdf(cls, file_path: str, tenant_privacy_mode: bool = False) -> List[ExtractedPageResult]:
        if not fitz:
            logger.warning("PyMuPDF is not installed. Falling back to plain text reading.")
            return cls._parse_plain_text(file_path)

        allow_vision = (
            not tenant_privacy_mode
            and not settings.DISABLE_EXTERNAL_AI
            and bool(settings.GEMINI_API_KEY)
            and Image is not None
        )

        page_slots: List[Optional[ExtractedPageResult]] = []
        scanned_jobs: List[tuple[int, bytes, Dict[str, Any]]] = []
        total_pages = 0

        doc = fitz.open(file_path)
        try:
            total_pages = len(doc)
            page_slots = [None] * total_pages
            for page_idx in range(total_pages):
                page = doc[page_idx]
                page_text = page.get_text("text").strip()
                has_images = len(page.get_images()) > 0
                is_scanned = len(page_text) <= 10 or (has_images and len(page_text) < 40)
                base_meta = {
                    "width": page.rect.width,
                    "height": page.rect.height,
                    "total_pages": total_pages,
                }

                if not is_scanned:
                    page_slots[page_idx] = ExtractedPageResult(
                        page_number=page_idx + 1,
                        text=page_text,
                        engine="native_pdf_fitz",
                        confidence=0.98,
                        metadata=base_meta,
                    )
                elif not allow_vision:
                    reason = (
                        "OCR disabled by privacy settings"
                        if (tenant_privacy_mode or settings.DISABLE_EXTERNAL_AI)
                        else "AI Vision key not configured"
                    )
                    page_slots[page_idx] = ExtractedPageResult(
                        page_number=page_idx + 1,
                        text=f"[Scanned PDF Page {page_idx + 1} — {reason}]",
                        engine="pdf_scanned_ocr",
                        confidence=0.0,
                        metadata={**base_meta, "ocr_skipped_reason": reason},
                    )
                elif len(scanned_jobs) >= MAX_SCANNED_OCR_PAGES:
                    page_slots[page_idx] = ExtractedPageResult(
                        page_number=page_idx + 1,
                        text=f"[Scanned PDF Page {page_idx + 1} — skipped (exceeds {MAX_SCANNED_OCR_PAGES}-page OCR cap)]",
                        engine="pdf_scanned_ocr",
                        confidence=0.0,
                        metadata={**base_meta, "ocr_skipped_reason": "page_cap_exceeded"},
                    )
                else:
                    # Render in main thread because PyMuPDF Document/Page objects are not thread-safe
                    pix = page.get_pixmap(dpi=180, colorspace=fitz.csRGB)
                    png_bytes = pix.tobytes("png")
                    scanned_jobs.append((page_idx, png_bytes, {**base_meta, "dpi": 180, "has_images": has_images}))
        finally:
            doc.close()

        if scanned_jobs:
            def _run_ocr(job: tuple[int, bytes, Dict[str, Any]]):
                idx, png_bytes, meta = job
                text, err = cls._ocr_image_bytes_with_gemini(
                    png_bytes, page_label=f"{os.path.basename(file_path)} p{idx + 1}"
                )
                return idx, text, err, meta

            workers = min(4, len(scanned_jobs))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for idx, text, err, meta in pool.map(_run_ocr, scanned_jobs):
                    if text:
                        page_slots[idx] = ExtractedPageResult(
                            page_number=idx + 1,
                            text=text,
                            engine="gemini_vision_ocr",
                            confidence=0.96,
                            metadata=meta,
                        )
                    else:
                        page_slots[idx] = ExtractedPageResult(
                            page_number=idx + 1,
                            text=f"[Scanned PDF Page {idx + 1} — OCR failed: {err or 'unknown error'}]",
                            engine="pdf_scanned_ocr_failed",
                            confidence=0.0,
                            metadata={**meta, "ocr_error": err},
                        )

        return [p for p in page_slots if p is not None]

    @classmethod
    def _parse_docx(cls, file_path: str) -> List[ExtractedPageResult]:
        if not docx:
            return cls._parse_plain_text(file_path)

        doc = docx.Document(file_path)
        full_text = []
        for para in doc.paragraphs:
            if para.text.strip():
                full_text.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    full_text.append(row_text)

        joined_text = "\n".join(full_text)
        return [
            ExtractedPageResult(
                page_number=1,
                text=joined_text,
                engine="python_docx",
                confidence=0.99,
                metadata={"total_paragraphs": len(doc.paragraphs), "total_tables": len(doc.tables)}
            )
        ]

    @classmethod
    def _parse_xlsx(cls, file_path: str) -> List[ExtractedPageResult]:
        if not openpyxl:
            return cls._parse_plain_text(file_path)

        wb = openpyxl.load_workbook(file_path, data_only=True)
        results = []
        for idx, sheet_name in enumerate(wb.sheetnames):
            sheet = wb[sheet_name]
            lines = []
            for row in sheet.iter_rows(values_only=True):
                row_vals = [str(cell) for cell in row if cell is not None]
                if row_vals:
                    lines.append(" | ".join(row_vals))
            sheet_text = "\n".join(lines)
            results.append(ExtractedPageResult(
                page_number=idx + 1,
                text=f"Sheet: {sheet_name}\n" + sheet_text,
                engine="openpyxl",
                confidence=0.99,
                metadata={"sheet_name": sheet_name}
            ))
        return results

    @classmethod
    def _parse_image(cls, file_path: str, tenant_privacy_mode: bool = False) -> List[ExtractedPageResult]:
        meta = {}
        extracted_text = ""
        engine = "image_ocr_engine"
        confidence = 0.0

        if Image:
            try:
                with Image.open(file_path) as img:
                    meta = {"width": img.width, "height": img.height, "format": img.format}
            except Exception as e:
                logger.warning(f"Failed to open image with PIL: {e}")

        # Use Gemini Vision for high-accuracy OCR on image files if available and not in privacy mode
        if not tenant_privacy_mode and not settings.DISABLE_EXTERNAL_AI and settings.GEMINI_API_KEY and Image:
            try:
                with open(file_path, "rb") as f:
                    img_bytes = f.read()
                text, err = cls._ocr_image_bytes_with_gemini(img_bytes, page_label=os.path.basename(file_path))
                if text:
                    extracted_text = text
                    engine = "gemini_vision_ocr"
                    confidence = 0.98
                elif err:
                    meta["ocr_error"] = err
            except Exception as e:
                logger.warning(f"Gemini vision OCR extraction failed, falling back: {e}")

        if not extracted_text:
            extracted_text = f"[Image Document Extracted: {os.path.basename(file_path)}]"

        return [
            ExtractedPageResult(
                page_number=1,
                text=extracted_text,
                engine=engine,
                confidence=confidence,
                metadata=meta
            )
        ]

    @classmethod
    def _parse_plain_text(cls, file_path: str) -> List[ExtractedPageResult]:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            content = "[Binary or unreadable file content]"
        return [
            ExtractedPageResult(
                page_number=1,
                text=content,
                engine="fallback_reader",
                confidence=0.70,
                metadata={}
            )
        ]
