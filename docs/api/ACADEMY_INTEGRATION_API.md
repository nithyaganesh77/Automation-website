# Intellekt Academy Integration API Reference

**Base Path:** `/api/v1/integrations/academy`  
**Authentication:** Scoped `X-API-Key` header (`academy:write` for mutations, `academy:read` for queries) or Admin `Bearer` JWT.  
**Idempotency:** Pass `Idempotency-Key` header (or `automation_event_id` / `transaction_reference` in body).

---

## 1. Document Types & Authorization Gates

| Document Type | Request Value (`document_type`) | Requirements | Live Production Gate (`mock_mode=false`) |
| --- | --- | --- | --- |
| **Payment Acknowledgement** | `"PAYMENT_ACKNOWLEDGEMENT"` / `"Payment Acknowledgement"` | Cumulative `fee_paid` increase + `automation_event_id`. No `transaction_reference` or exact `payment_date` required. | `acknowledgement_verified=true` AND `production_acknowledgements_enabled=true` |
| **Verified Official Payment Receipt** | `"FEE_RECEIPT"`, `"VERIFIED_OFFICIAL_RECEIPT"`, `"TAX_INVOICE"`, `"BILL_OF_SUPPLY"` | Requires verified `transaction_reference` AND `payment_date` (`422` if missing in live mode). | `accounting_verified=true` AND `production_invoicing_enabled=true` (`gst_enabled=true` required for `TAX_INVOICE`) |
| **Test Receipt** | `"TEST_RECEIPT"` (or any type with `mock_mode=true`) | Isolated in test ledger (`is_mock=true`), watermarked `MOCK / TEST DOCUMENT`. | Always permitted with valid `academy:write` key |

---

## 2. `POST /api/v1/integrations/academy/payments`

### Request Example (Cumulative `fee_paid` Payment Acknowledgement)

```json
{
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
  "automation_event_id": "evt-fees-20261204-101-1",
  "payment_detection_timestamp": "2026-12-04T18:30:00Z",
  "verification_status": "Cumulative Fee Sync (Pending Official Receipt)",
  "document_type": "PAYMENT_ACKNOWLEDGEMENT",
  "mock_mode": true
}
```

### Response Example (`200 OK`)

```json
{
  "status": "success",
  "duplicate": false,
  "mock_mode": true,
  "document_id": "323e2e15-f47b-479c-aab6-87b441e3b866",
  "invoice_number": "MOCK-ACK-2026-0001",
  "document_type": "PAYMENT_ACKNOWLEDGEMENT",
  "student_ia_number": "ROLL-2026-101",
  "roll_number": "ROLL-2026-101",
  "payment_reference": null,
  "automation_event_id": "evt-fees-20261204-101-1",
  "previously_paid_amount": "0.00",
  "amount_paid": "10000.00",
  "total_paid": "10000.00",
  "remaining_balance": "20000.00",
  "installment_number": 1,
  "verification_status": "Cumulative Fee Sync (Pending Official Receipt)",
  "payment_detection_timestamp": "2026-12-04T18:30:00Z",
  "is_gst_applicable": false,
  "taxable_amount": "10000.00",
  "cgst": "0.00",
  "sgst": "0.00",
  "igst": "0.00",
  "pdf_download_url": "https://automation-website-pyp9.onrender.com/api/v1/integrations/academy/documents/323e2e15-f47b-479c-aab6-87b441e3b866/pdf?token=...",
  "pdf_expires_in_seconds": 86400,
  "created_at": "2026-12-04T18:30:02Z"
}
```

---

## 3. Additional Endpoints

- `GET /api/v1/integrations/academy/students/{roll_or_ia_number}/history?mock_mode=true`
- `GET /api/v1/integrations/academy/documents/{document_id}/pdf` (supports `?token=...`, `X-API-Key`, or `Bearer` JWT)
- `GET /api/v1/integrations/academy/dashboard?mock_mode=true`
- `GET` / `PATCH /api/v1/integrations/academy/config`
- `DELETE /api/v1/integrations/academy/students/{roll_or_ia_number}?mock_mode=true&confirm_delete=true` (Admin)
- `POST /api/v1/integrations/academy/retention/purge` (Admin)
