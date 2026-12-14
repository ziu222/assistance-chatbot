# Security Policy

## Supported Versions

Security fixes are maintained on the `main` branch and the latest tagged release.

| Version | Supported |
| --- | --- |
| `main` / latest `v*` | Yes |
| Older tags | No |

## Security Boundaries

Atlas is a multi-tenant AI customer support platform. The following invariants are treated as security-critical:

- **Tenant isolation:** Every database query is scoped by `tenant_id` (enforced via `TenantContext` / `ActorContext`) and reinforced by composite foreign keys `(tenant_id, id)`. PostgreSQL Row-Level Security (RLS) is planned as an additional defense-in-depth layer per ADR-0014. Cross-tenant reads or writes are high-severity vulnerabilities.
- **Channel credentials:** Messenger and Zalo OA secrets are encrypted at rest with Fernet (`CHANNEL_CREDENTIALS_KEY`) and never returned in API responses or logs.
- **Webhook authenticity:** Inbound webhooks require verified cryptographic signatures (HMAC-SHA256 / MAC) before processing.
- **Embeddable widget isolation:** Visitor tokens never cross `postMessage`. Embed framing is enforced via dynamic CSP `frame-ancestors` (fail-closed when empty; single-level `https://*.domain.tld` requires explicit opt-in). Standalone chat pages (`/c/{public_key}`) enforce `frame-ancestors 'none'` and `X-Frame-Options: DENY`.
- **Prompt injection & data truthfulness:** Untrusted user input and third-party page metadata cannot override catalog pricing, inventory, or tenant policy checks.

## Reporting a Vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

Please report security issues privately using **GitHub Security Advisories**:
1. Go to the **Security** tab of this repository.
2. Click **Report a vulnerability** to open a private advisory.

Include:
- Affected component (`backend`, `frontend`, `widget`, or `deploy`).
- Clear reproduction steps or proof-of-concept.
- Estimated impact (e.g., cross-tenant leak, secret exposure, CSP bypass, SSRF).

### Response Targets

- **Acknowledgement:** within 72 hours.
- **Triage & severity assessment:** within 7 days.
- **Fix & coordinated disclosure:** target within 30 days for High/Critical issues.
