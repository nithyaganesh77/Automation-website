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
- **Local Backend Test Suite**: `51 passed, 0 failed` (`pytest backend/tests/ -v`).
- **Frontend Production Build**: `30/30` Next.js static/dynamic routes compiled (`npm run build`, exit code `0`).

---

## 3. Live Hosted Verification (Pre-Restart & Post-Restart)

### Hosted Health & Environment Verification
- `GET https://documind.kizuna2026.workers.dev` -> `200 OK`
- `GET https://documind.kizuna2026.workers.dev/integrations` -> `200 OK`
- `GET https://automation-website-pyp9.onrender.com/health` (post-restart `boot_id: d290ca8054f2`):
  - `environment`: `production`
  - `database.dialect`: `postgresql`
  - `database.alembic_revision`: `e8f1a2b3c4d5`
  - `database.pdf_storage`: `postgresql_bytea`
  - `database.academy_production_invoicing_enabled`: `false`
  - `database.pool_size`: `10`
- Default demo login check (`admin@documind.ai`): `401 Unauthorized` (both pre-restart and post-restart).

### Academy API Key & 3-Installment Test (`mock_mode=true`)
- **API Key ID**: `19cf43db-aef3-46d9-adc6-db997f856865` (prefix `dm_live_aa6374`, scopes `["academy:read", "academy:write"]`)
- **Student Admission Number**: `IA-NEON-8099F8` (Total Agreed Fee: `Rs. 30,000.00`, Collected: `Rs. 30,000.00`, Remaining Balance: `Rs. 0.00`)

| Installment | Invoice Number | Document ID | PDF Size | PDF SHA-256 | Pre & Post-Restart Match |
| --- | --- | --- | --- | --- | --- |
| 1 (`Rs. 10,000`) | `MOCK-RCP-2026-0001` | `b6a844d5-9e19-4dac-8a8b-13886e6bf229` | `3327` bytes | `a63402afdd01831c49c837e76aaf1398d4a7f2fefb29e4d8485d8533e6f5d8fc` | Verified (`200 OK`) |
| 2 (`Rs. 10,000`) | `MOCK-RCP-2026-0002` | `08f4707a-ec71-4afc-9e1c-660e0f3a9f6a` | `3337` bytes | `e408e51b3a95d92461a3bcf8e97de04f21924fa6dd52c7348e5f9c61ef18d45c` | Verified (`200 OK`) |
| 3 (`Rs. 10,000`) | `MOCK-RCP-2026-0003` | `1ed60776-f342-4e5f-a8f6-7d8041e441a6` | `3324` bytes | `7a890b95e99b53c9a479b43694384b8a88a3ea69fd38e650df153b2c877d83dd` | Verified (`200 OK`) |

### Security, Idempotency & Persistence Checks
- **Signed PDF URL & API Key PDF Downloads**: `200 OK` pre-restart and post-restart (`d290ca8054f2`), identical SHA-256 digests and byte sizes.
- **Unauthenticated PDF Access**: Rejected with `401`.
- **Duplicate Request Prevention**: Re-submitting Installment 1 with identical `Idempotency-Key` both pre-restart and post-restart returned `200 OK` with `duplicate: true`, `MOCK-RCP-2026-0001`, and kept receipt count at `3`.
- **Conflicting Payment Payload Rejection**: Same key with altered amount returned `409 Conflict`.
- **Cross-Tenant Isolation**: Second organization querying student history or PDF returned `404`.
