# DocuMind AI — Neon PostgreSQL & Intellekt Academy Persistence Verification

**Date:** December 2, 2026  
**Frontend URL:** `https://documind.kizuna2026.workers.dev` (Integrations Console: `https://documind.kizuna2026.workers.dev/integrations`)  
**Backend API URL:** `https://automation-website-pyp9.onrender.com`  
**Mode:** `mock_mode=true` (`academy_production_invoicing_enabled=false`)

---

## 1. Root Cause Resolved

Previous `401 Unauthorized` failures on `POST /api/v1/integrations/academy/payments` were caused by running the Render backend without `DATABASE_URL`, `JWT_SECRET_KEY`, or `ENVIRONMENT=production`, which caused fallback to container-local SQLite (`backend/documind.db`) and ephemeral disk PDF storage. Each Render container restart wiped `api_keys` and receipt PDFs.

### Permanent Fixes Implemented
1. **Managed Neon PostgreSQL + Connection Pooling** ([`backend/app/database/session.py`](../backend/app/database/session.py)): Configured SQLAlchemy `QueuePool` (`pool_size=10`, `max_overflow=10`, `pool_recycle=300`, `pool_pre_ping=True`).
2. **Fail-Fast Production Guards** ([`backend/app/core/config.py`](../backend/app/core/config.py)): Refuses startup if `ENVIRONMENT=production` or Render runtime detects SQLite or a missing/short `<64`-char `JWT_SECRET_KEY`.
3. **Alembic Migrations** ([`backend/alembic/versions/e8f1a2b3c4d5_add_gimbooks_academy_and_pdf_blobs.py`](../backend/alembic/versions/e8f1a2b3c4d5_add_gimbooks_academy_and_pdf_blobs.py)): Added PostgreSQL schema migrations including `academy_pdf_blobs`, invoked cleanly on startup (`e8f1a2b3c4d5`).
4. **PostgreSQL `BYTEA` PDF Storage** ([`backend/app/models/all_models.py`](../backend/app/models/all_models.py), [`backend/app/services/academy_pdf.py`](../backend/app/services/academy_pdf.py), [`backend/app/api/v1/academy_integration.py`](../backend/app/api/v1/academy_integration.py)): ReportLab receipts render in-memory and persist atomically to `academy_pdf_blobs` (`LargeBinary`) alongside SHA-256 verification.
5. **Demo Account Hardening** ([`backend/app/main.py`](../backend/app/main.py)): Disables seeded default demo accounts in production (`POST /api/v1/auth/login` with default demo credentials returns `401`).

---

## 2. Pre-Deployment Backup & Automated Tests

- **Pre-migration hosted snapshot**: `storage/backups/pre_pg_migration_backup_2026-12-02.json` (`0` existing records across hosted tables prior to Neon switchover).
- **Local Backend Test Suite**: `52 passed, 0 failed` (`pytest backend/tests/ -v`, covering local BYTEA persistence after cache deletion, unpaid/zero rejection, optional `installment_number`, concurrency, Alembic migrations, PostgreSQL validation, and security audits).
- **Frontend Production Build**: `30/30` Next.js static/dynamic routes compiled (`npm run build`, exit code `0`).

---

## 3. Live Hosted Verification (Pre-Restart & Post-Restart)

### Hosted Health & Environment Verification
- `GET https://documind.kizuna2026.workers.dev` -> `200 OK`
- `GET https://documind.kizuna2026.workers.dev/integrations` -> `200 OK`
- `GET https://automation-website-pyp9.onrender.com/health` (latest restart `boot_id: 672ec97147c0`, replacing prior `boot_id: a7475d65c603` / `d290ca8054f2`):
  - `environment`: `production`
  - `database.dialect`: `postgresql`
  - `database.alembic_revision`: `e8f1a2b3c4d5`
  - `database.pdf_storage`: `postgresql_bytea`
  - `database.academy_production_invoicing_enabled`: `false`
  - `database.pool_size`: `10`
  - `database.storage`: `10.59 MB` used (`11,108,352` bytes total DB, `122,880` bytes in `academy_pdf_blobs`) out of `512 MB` Neon free tier (`2.07%` utilization)
- Default demo login check (`admin@documind.ai`): `401 Unauthorized` (both pre-restart and post-restart).

### Academy API Key & Multi-Restart Persistence (`mock_mode=true`)
- **API Key ID**: `19cf43db-aef3-46d9-adc6-db997f856865` (prefix `dm_live_aa6374`, scopes `["academy:read", "academy:write"]`)
- **Prior Restart Student (`IA-NEON-8099F8`, Total Agreed Fee: `Rs. 30,000.00`, Paid: `Rs. 30,000.00`, Balance: `Rs. 0.00`)**: Survived both Render container restarts (`d290ca8054f2` and `672ec97147c0`) with identical receipts and PDF SHA-256 checksums:

| Installment | Invoice Number | Document ID | PDF Size | PDF SHA-256 | Multi-Restart Match |
| --- | --- | --- | --- | --- | --- |
| 1 (`Rs. 10,000`) | `MOCK-RCP-2026-0001` | `b6a844d5-9e19-4dac-8a8b-13886e6bf229` | `3327` bytes | `a63402afdd01831c49c837e76aaf1398d4a7f2fefb29e4d8485d8533e6f5d8fc` | Verified (`200 OK`) |
| 2 (`Rs. 10,000`) | `MOCK-RCP-2026-0002` | `08f4707a-ec71-4afc-9e1c-660e0f3a9f6a` | `3337` bytes | `e408e51b3a95d92461a3bcf8e97de04f21924fa6dd52c7348e5f9c61ef18d45c` | Verified (`200 OK`) |
| 3 (`Rs. 10,000`) | `MOCK-RCP-2026-0003` | `1ed60776-f342-4e5f-a8f6-7d8041e441a6` | `3324` bytes | `7a890b95e99b53c9a479b43694384b8a88a3ea69fd38e650df153b2c877d83dd` | Verified (`200 OK`) |

- **Post-Deployment 3-Installment + Concurrency + PDF Text Verification (`IA-FINAL-AF7F25`, commit `f126d8f`, `boot_id: 672ec97147c0`)**:
  - 3x simultaneous Installment #1 requests with identical `Idempotency-Key` produced **1** unique receipt (`MOCK-RCP-2026-0004`, `200 OK`).
  - Zero/unpaid payment payload returned `422 Unprocessable Content`; conflicting payment reuse returned `409 Conflict`.
  - PDF text content inspection verified `Partially Paid` (Installments 1 & 2), `Fully Paid` (Installment 3), and `MOCK / TEST RECEIPT`:

| Installment | Invoice Number | Document ID | PDF Status Text | PDF Size | PDF SHA-256 |
| --- | --- | --- | --- | --- | --- |
| 1 (`Rs. 10,000`) | `MOCK-RCP-2026-0004` | `d76b2c1a-f4ce-4208-be90-7dc2da447749` | `Partially Paid` | `3383` bytes | `00400a7a87e0b952b5eb07b24804e9cb162c8b2a9adf2dd4b9732ed35d0ff407` |
| 2 (`Rs. 10,000`) | `MOCK-RCP-2026-0005` | `c81be0b8-8c88-4448-b385-65602dbbe3a7` | `Partially Paid` | `3397` bytes | `87de876990edb671e7d265f8a2bb7a6bf19f7c134d50ea3c9409da12b0de1664` |
| 3 (`Rs. 10,000`) | `MOCK-RCP-2026-0006` | `323e2e15-f47b-479c-aab6-87b441e3b866` | `Fully Paid` | `3374` bytes | `d991329a22e86325824b201218d8cf8be5a33968354fb456657a27b3eb6e4ab5` |

### Security, Idempotency & Persistence Checks
- **Signed PDF URL & API Key PDF Downloads**: `200 OK` pre-restart and post-restart (`d290ca8054f2`), identical SHA-256 digests and byte sizes.
- **Unauthenticated PDF Access**: Rejected with `401`.
- **Duplicate Request Prevention**: Re-submitting Installment 1 with identical `Idempotency-Key` both pre-restart and post-restart returned `200 OK` with `duplicate: true`, `MOCK-RCP-2026-0001`, and kept receipt count at `3`.
- **Conflicting Payment Payload Rejection**: Same key with altered amount returned `409 Conflict`.
- **Cross-Tenant Isolation**: Second organization querying student history or PDF returned `404`.
