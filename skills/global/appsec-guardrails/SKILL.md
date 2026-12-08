---
name: appsec-guardrails
description: >-
    Use when writing, reviewing, hardening, or auditing application code, APIs, authentication, database queries, dependencies, Dockerfiles, or CI/CD pipelines.
    Enforces active AppSec guardrails across OWASP Top 10, critical CWEs, CVE dependency checks, and OWASP SAMM controls.
    Handles Python, FastAPI, TypeScript, Next.js, SQL, subprocesses, secrets, package manifests, and security audit workflows.
---

# AppSec Guardrails

Prevent exploitable vulnerabilities while generating, modifying, or auditing code. Apply these controls proactively at code boundaries and verify dependencies and findings with deterministic tools rather than memory.

## Non-Negotiable Prevention Rules (MUST FOLLOW)

1. **Enforce server-side authorization on every resource (OWASP A01 / CWE-639, CWE-862):**
   Verify both authentication and caller ownership or tenant scope on every route, server action, and query. Never trust client-supplied user IDs, roles, or flags.
2. **Parameterize all interpreters (OWASP A03 / CWE-89, CWE-78, CWE-79):**
   - Use parameterized queries or ORM bindings for SQL; never interpolate input into query strings.
   - Pass argument lists with `shell=False` to subprocesses; never concatenate untrusted strings into shell commands.
   - Escape or sanitize untrusted HTML; avoid `innerHTML`, `dangerouslySetInnerHTML`, and `v-html` unless sanitized with a strict allowlist.
3. **Never hardcode secrets or leak them to clients (OWASP A02 / CWE-798, CWE-200):**
   Load API keys, tokens, signing secrets, and passwords exclusively from secret managers or server-side environment variables. Never expose server secrets in client bundles (such as `NEXT_PUBLIC_*` variables), logs, or git history.
4. **Use modern cryptography and password hashing (OWASP A02 / CWE-327, CWE-916):**
   Hash passwords with Argon2id, bcrypt, or scrypt. Reject MD5, SHA-1, ECB mode, and unsalted hashes for credentials or tokens. Generate security tokens with a CSPRNG (`secrets`, `crypto.randomBytes`).
5. **Validate and parse all external inputs at boundaries (OWASP A04 / CWE-20, CWE-915):**
   Enforce strict schemas (Pydantic, Zod, JSON Schema) with explicit field allowlists, type bounds, and payload size limits. Reject mass assignment of privileged fields.
6. **Prevent path traversal and unsafe file operations (OWASP A01 / CWE-22):**
   Resolve paths with `Path.resolve()` (or `path.resolve()`) and assert that the resolved path stays inside an explicit base directory before reading or writing.
7. **Block SSRF on outbound requests (OWASP A10 / CWE-918):**
   Validate URL schemes (`https` only unless justified), restrict target hosts with an allowlist, and reject loopback, link-local (`169.254.169.254`), and private IP ranges after DNS resolution.
8. **Avoid unsafe deserialization and dynamic code execution (OWASP A08 / CWE-502, CWE-94):**
   Never call `pickle.loads`, `yaml.load` (use `yaml.safe_load`), `eval`, or `exec` on untrusted data.
9. **Fail closed with safe error responses (OWASP A05, A09 / CWE-209, CWE-532):**
   Return generic client error messages without stack traces, SQL errors, or internal paths. Log security events structurally while redacting credentials, tokens, and PII.
10. **Verify third-party packages before recommending or shipping (OWASP A06 / CWE-1395):**
    Pin dependencies cleanly, inspect lockfiles, and check known CVEs through deterministic tooling rather than guessing vulnerability status.

## Active Audit and Review Protocol

When auditing existing code or reviewing a sensitive change:

1. **Map attack surface:** Identify entry points (HTTP endpoints, server actions, CLI args, webhooks, file uploads, background workers, LLM prompt boundaries) and trust boundaries.
2. **Trace untrusted data:** Follow external inputs from boundary to sink (database, filesystem, shell, network, template/DOM, LLM prompt).
3. **Classify every finding precisely:** Cite exact file path, line range, OWASP category, CWE ID, exploit path, and smallest viable remediation.
4. **Verify deterministically:** Run MCP checks for dependency CVEs, CWE guidance, and local security scanners when available.

## MCP Tool Triggers (`appsec-server`)

When the `appsec-server` MCP tools are connected, invoke them on these triggers:

| Trigger Condition | Tool to Call | Expected Action |
| --- | --- | --- |
| Adding, upgrading, or reviewing a single dependency | `lookup_osv_vulnerabilities` | Verify real CVEs/GHSAs and fixed versions from Google OSV before approving. |
| Auditing a manifest (`requirements.txt`, `pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`) | `lookup_osv_batch` | Batch-check pinned packages for known advisories without guessing. |
| Reporting or fixing an unfamiliar or non-trivial CWE | `get_cwe_guidance` | Retrieve structured weakness definition, impact, and remediation guidance. |
| Performing a repository or workspace security audit | `run_local_security_audit` | Execute installed local scanners (`trivy`, `pip-audit`, `npm audit`, `semgrep`) safely and inspect structured findings. |

**Graceful Degradation (No MCP Connected):** If `appsec-server` tools are unavailable in the active client, proceed with static code analysis using this skill and its references. Explicitly state in the report that live OSV CVE lookups and local scanner execution were not performed; never fabricate CVE IDs, CVSS scores, or scanner results.

## Deep-Dive Reference Map

Load supporting references strictly on demand:

| Topic | Supporting Document |
| --- | --- |
| OWASP Top 10 + CWE vulnerable vs. secure examples (Python/FastAPI, TypeScript/Next.js, Docker/Infra) | [references/owasp-cwe-matrix.md](references/owasp-cwe-matrix.md) |
| OWASP SAMM governance controls, CI/CD security gates, abuse-case testing, dependency lifecycle | [references/samm-governance.md](references/samm-governance.md) |
