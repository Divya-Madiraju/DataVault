# Threat Model (STRIDE Summary)

| Threat | Category | Attack Vector | Mitigation in DataVault |
| --- | --- | --- | --- |
| Credential stuffing | Spoofing | Automated login attempts | Account lockout (`MAX_FAILED_LOGIN_ATTEMPTS`), auth rate limiting, Argon2id hashing, optional TOTP MFA. |
| Token replay / theft | Spoofing | Stolen refresh token | Short-lived JWTs, opaque refresh rotation with SHA-256 storage, reuse-detection family revocation. |
| Cross-tenant data leak (BOLA) | Information Disclosure | Spoofing `X-Organization-ID` or guessing UUIDs | Membership check in `get_auth_context()`, `organization_id` filter on all repository queries (returns 404). |
| Privilege escalation | Elevation of Privilege | Assigning `super_admin` or bypassing UI | Backend `require_permissions()` guards; non-superadmins blocked from granting `super_admin`. |
| Malicious upload / ZIP bomb | Tampering / DoS | Executable spoofed as CSV, `../` ZIP entries, high ratio | Magic-byte inspection, member extension allow-list, traversal rejection, uncompressed cap & 100:1 ratio limit, UUID storage keys. |
| Code / SQL injection | Tampering / RCE | Custom validation rules, ETL steps, NL analytics | AST-restricted binary comparisons, allow-listed dataframe transforms, no raw SQL execution. |
| Secret leakage in logs | Information Disclosure | Logging request payloads/errors | Recursive `redact_sensitive()` in JSON logger and `record_audit_event()`; generic 500 error responses. |
| Unauthorized file download | Information Disclosure | Guessing download URLs | Short-lived signed JWT (`type=download`) scoped to `(dataset_id, version_id, org_id)`. |
