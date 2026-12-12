# DocuMind AI — Intellekt Academy Production Integration Guide

**DocuMind API Base URL:** `https://automation-website-pyp9.onrender.com/api/v1`  
**DocuMind Staff Console:** `https://documind.kizuna2026.workers.dev/integrations`  
**Intellekt Academy Admissions Dashboard:** `https://admissions-production-71643f70.up.railway.app`  
**Authentication:** Scoped `X-API-Key` (`academy:read`, `academy:write`) or Admin `Bearer` JWT.

---

## 1. Current Production Architecture & Responsibility Split

Intellekt Academy runs fully cloud-hosted on **Railway** (FastAPI + React + PostgreSQL + embedded 60-second Python worker + GenieCampus read-only PostgreSQL + Google People API + direct Meta WhatsApp Cloud API). **WATI, n8n, Google Cloud hosting, and local always-on machines are not used.**

| System | Responsibilities |
| --- | --- |
| **Intellekt Academy Admissions (Railway)** | Student eligibility (new students post-cutover only), GenieCampus `fees` polling (`fee_paid` delta detection), invalid payment isolation, billing retry queue, Google Contacts creation/verification, Meta WhatsApp Cloud API PDF & group invite delivery, parent consent/opt-out enforcement, student removal/restoration. |
| **DocuMind AI (Render + Neon PostgreSQL + Cloudflare Workers)** | Scoped API key authentication, durable transaction-safe acknowledgement numbering (`IA-ACK-2026-XXXX`), deterministic `Decimal` balance validation, idempotent deduplication, A4 PDF generation (`DejaVuSans` Unicode `₹` + Indian numbering + IST timestamps), permanent PostgreSQL `BYTEA` PDF storage with SHA-256 verification, authenticated PDF downloads, and tenant-isolated document dashboard. |

---

## 2. Production Document Types & Configuration Gates

| Document Type | Request Value (`document_type`) | Requirements | Live Production Gate (`mock_mode=false`) |
| --- | --- | --- | --- |
| **Payment Acknowledgement** *(Active Production)* | `"PAYMENT_ACKNOWLEDGEMENT"` | Observed cumulative `fee_paid` increase + durable `automation_event_id`. Does not require or fabricate bank transaction IDs, payment methods, or exact bank dates. | `acknowledgement_verified=true` AND `production_acknowledgements_enabled=true` |
| **Verified Official Receipt / Tax Invoice** *(Disabled Until Approved)* | `"FEE_RECEIPT"`, `"TAX_INVOICE"`, `"BILL_OF_SUPPLY"` | Requires verified `transaction_reference` + `payment_date` (`422` if missing in live mode). | `accounting_verified=true` AND `production_invoicing_enabled=true` (`gst_enabled=true` for `TAX_INVOICE`) |
| **Test Receipt / Mock Mode** | `"TEST_RECEIPT"` or `mock_mode=true` | Isolated in mock ledger (`is_mock=true`), watermarked `MOCK / TEST DOCUMENT`. | Always permitted with valid `academy:write` key |

**Authorized Live Configuration:**
- `production_acknowledgements_enabled = true`
- `acknowledgement_verified = true`
- `production_invoicing_enabled = false`
- `accounting_verified = false`

---

## 3. Production API Contract

### Endpoints
- `GET /api/v1/integrations/academy/config`
- `GET /api/v1/integrations/academy/dashboard?mock_mode=false`
- `POST /api/v1/integrations/academy/payments`
- `GET /api/v1/integrations/academy/students/{ia_admission_number}/history?mock_mode=false`
- `GET /api/v1/integrations/academy/documents/{document_id}/pdf` (supports `X-API-Key`, expiring `?token=`, or Admin `Bearer` JWT)
- `DELETE /api/v1/integrations/academy/students/{ia_admission_number}` & `POST /api/v1/integrations/academy/retention/purge` (Admin-only retention controls; removing a student in Admissions does **not** auto-delete DocuMind documents)

### Request Example (`POST /api/v1/integrations/academy/payments`)
Headers: `X-API-Key: <DOCUMIND_ACADEMY_API_KEY>`, `Idempotency-Key: FEE-ACK-197-0-TO-858`

```json
{
  "academy_name": "Intellekt Academy",
  "student_name": "Nithya Ganesh",
  "parent_name": "Parent",
  "ia_admission_number": "IA190",
  "roll_number": "IA190",
  "board": "CBSE",
  "class": "10",
  "subjects": "Mathematics, Physics",
  "academic_year": "27-28",
  "total_agreed_fee": 185535,
  "previously_paid_amount": 0,
  "newly_detected_payment_amount": 858,
  "cumulative_paid_amount": 858,
  "pending_balance": 184677,
  "next_due_date": null,
  "automation_event_id": "FEE-ACK-197-0-TO-858",
  "payment_detection_timestamp": "2026-12-11 18:42 IST",
  "verification_status": "Cumulative Fee Sync",
  "document_type": "PAYMENT_ACKNOWLEDGEMENT",
  "mock_mode": false
}
```

### Response Example (`200 OK`)

```json
{
  "status": "success",
  "duplicate": false,
  "mock_mode": false,
  "document_id": "8430b7c1-b827-4dea-82d2-4d1c8cf7bda9",
  "invoice_number": "IA-ACK-2026-0015",
  "receipt_number": "IA-ACK-2026-0015",
  "document_type": "PAYMENT_ACKNOWLEDGEMENT",
  "student_ia_number": "IA190",
  "roll_number": "IA190",
  "payment_reference": null,
  "automation_event_id": "FEE-ACK-197-0-TO-858",
  "previously_paid_amount": "0.00",
  "amount_paid": "858.00",
  "total_paid": "858.00",
  "remaining_balance": "184677.00",
  "installment_number": 1,
  "verification_status": "Cumulative Fee Sync",
  "payment_detection_timestamp": "2026-12-11 18:42 IST",
  "is_gst_applicable": false,
  "taxable_amount": "858.00",
  "cgst": "0.00",
  "sgst": "0.00",
  "igst": "0.00",
  "pdf_download_url": "https://automation-website-pyp9.onrender.com/api/v1/integrations/academy/documents/8430b7c1-b827-4dea-82d2-4d1c8cf7bda9/pdf?token=...",
  "pdf_expires_in_seconds": 86400,
  "created_at": "2026-12-11T13:12:15.117980Z"
}
```

---

## 4. Academic Mapping & PDF Formatting Rules

- **Boards**: Recognizes `CBSE`, `ICSE`, `ISC`, and normalizes `State Board`, `Stateboard`, `State_Board`, and `TN_State` to **`TN State Board`**.
- **Academic Years**: Preserves actual supplied academic years (`26-27`, `27-28`, `28-29`, etc.); sanitizes placeholder `Regular Batch` to `None`.
- **PDF Rendering**: Uses bundled open-source `DejaVuSans` TTF for crisp Unicode `₹` rendering with Indian numbering (`₹1,85,535.00`), Platypus word wrapping (no clipped names/descriptions), `YYYY-MM-DD HH:MM IST` timestamps, `To Be Scheduled` when balance > 0 without due date, `Fully Paid` only when balance == 0, neutral `Parent` fallback when parent name is blank, and clear acknowledgement disclaimer.

---

## 5. Idempotency, Retry Behaviour & Known Limitations

- **Idempotency**: Backed by PostgreSQL unique constraints `(organization_id, idempotency_key, is_mock)` and `(organization_id, automation_event_id, is_mock)` plus row-level `SELECT FOR UPDATE` locking. Identical retries return `200 OK` with `duplicate: true` and the original `document_id`/`invoice_number`; conflicting payloads under the same key return `409 Conflict`.
- **Render Free-Tier Cold Starts**: Idle Render web services sleep after ~15 minutes and take ~30–65 seconds to cold-boot. Admissions uses a 90-second HTTP timeout with bounded exponential backoff retries and its durable billing queue so cold starts recover automatically without duplicates.
- **Neon Free-Tier Storage**: Monitor `GET /health` → `database.storage.utilization_pct` (`512 MB` free-tier ceiling).

---

## 6. Staff Operating & Troubleshooting Procedures

- **Viewing Live Production Acknowledgements**: Sign in at `https://documind.kizuna2026.workers.dev/login` → open **Academy & API** (`/integrations`) → ensure **Live Production Ledger** is selected. Use the search bar and Academic Year filter to locate any student or download their PDF.
- **Updating Academy Contact Details on PDFs**: Open **Academy & Verification Settings**, set optional Address, Phone, or Email, and save. Keep **Verified Official Payment Receipts** unchecked until accounting approval.
- **Troubleshooting Timeout / `5xx` from Admissions**: Check `GET https://automation-website-pyp9.onrender.com/health` (`dialect: postgresql`, `alembic_revision: f2b3c4d5e6a7`). Because requests carry durable `Idempotency-Key` (`FEE-ACK-...`), Admissions' billing queue can safely retry failed jobs without issuing duplicate acknowledgements.
- **Troubleshooting `401 Unauthorized`**: Confirm the active key in **Academy & API → API Keys** matches `DOCUMIND_ACADEMY_API_KEY` in Railway (`positive-consideration`) and has `academy:read` + `academy:write` scopes.
