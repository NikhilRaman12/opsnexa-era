# OpsNexa Era — Security & Governance

## Controls Implemented
- **Authentication:** Bcrypt password hashing + signed JWT tokens (`HS256`, configurable secret & TTL).
- **RBAC (5 Roles):** `Administrator`, `Operations Manager`, `Operations Engineer`, `Developer`, `Incident Reporter`. Approval decisions enforce server-side authorization (`403 Forbidden` for unauthorized roles). Public self-registration is locked to `Incident Reporter`.
- **IRYS Secret Redaction Gate (`app/core/sanitization.py`):** Blocks/redacts API keys, bearer tokens, private keys (PEM & 64-hex), AWS/Google keys, DB credential URIs, passwords, emails, SSNs, credit cards, and raw log fields **before** checkpoint persistence or external anchoring.
- **Input Validation:** Strict Pydantic v2 validation on all API request models and query bounds.
- **Rate Limiting & Headers:** In-memory sliding-window rate limiter + `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`.
- **Safe Error Handling:** Global exception handler never returns raw stack traces to API callers.
- **Audit Trails:** Logins, incident ingestion, approvals/rejections, workflow resumes, ticket changes, and SLA updates are persisted in `audit_records`.

## Autonomy & Safety Boundaries
- Automatic: Signal intake, classification, diagnostics (strictly on supplied data), knowledge retrieval, correlation, priority scoring, and ownership lookup.
- Policy/Human-Gated: Ticket creation and assignment when ownership evidence is incomplete or classification confidence is below threshold (`AUTO_TICKET_CONFIDENCE_THRESHOLD`, `AUTO_ASSIGN_OWNERSHIP_THRESHOLD`).
- Prohibited Automatically: Production code edits, Terraform unlocks, or destructive infrastructure operations.
- **Never commit real credentials.** Use `.env` (gitignored) or GCP Secret Manager in Cloud Run.
