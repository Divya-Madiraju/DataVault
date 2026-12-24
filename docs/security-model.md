# Security Model

DataVault enforces defense-in-depth across identity, authorization, storage, processing, and observability.

## Authentication & Sessions
- **Password Hashing:** Argon2id (`time_cost=2`, `memory_cost=65536`, `parallelism=2`) with baseline complexity validation (≥ 12 chars, upper, lower, digit, symbol).
- **Access Tokens:** Short-lived HS256 JWTs (`ACCESS_TOKEN_EXPIRE_MINUTES=15`) with explicit `type` claim enforcement (`access`, `mfa_challenge`, `download`).
- **Refresh Tokens:** 48-byte CSPRNG opaque tokens stored strictly as SHA-256 hashes, rotated on every use. Reuse of a previously consumed token immediately revokes the entire token family and device session.
- **MFA:** TOTP (RFC 6238) via `pyotp`, Fernet-encrypted secrets at rest, and 8 single-use hashed recovery codes.
- **Lockout & Rate Limiting:** Account lockout after repeated failed logins plus Redis-backed fixed-window rate limits (stricter on `/api/v1/auth/*`).

## Authorization & Tenant Isolation
- Every tenant-owned ORM table references `organization_id`.
- `AuthContext` validates active membership on every request and rejects spoofed `X-Organization-ID` headers with HTTP `403`.
- Dataset-level permission overrides support `view`, `edit`, `manage`, and explicit `deny`.

## Upload, Processing & Audit Security
- Untrusted uploads pass filename sanitization, extension allow-listing, magic-byte checks, ZIP bomb/path-traversal checks, streaming size caps, and org storage quota checks.
- Validation custom expressions use strict Python AST allow-listing (never `eval`/`exec`).
- ETL pipelines and NL analytics execute only parameterized, allow-listed dataframe operations (never arbitrary SQL or uploaded code).
- Structured logs and `audit_events` recursively redact passwords, tokens, API keys, cookies, credentials, and TOTP codes.
