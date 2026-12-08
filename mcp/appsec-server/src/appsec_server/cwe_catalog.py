"""Offline-first CWE guidance catalog with optional MITRE CWE REST API fallback."""

from __future__ import annotations

import re
from typing import Any

import httpx

MITRE_CWE_API_URL = "https://cwe-api.mitre.org/api/v1/cwe/weakness/{cwe_num}"
CWE_WEB_URL = "https://cwe.mitre.org/data/definitions/{cwe_num}.html"
CWE_PATTERN = re.compile(r"^(?:CWE-)?0*([1-9]\d{0,4})$", re.IGNORECASE)
DEFAULT_TIMEOUT_SECONDS = 10.0

CWE_CATALOG: dict[str, dict[str, Any]] = {
    "CWE-20": {
        "name": "Improper Input Validation",
        "owasp_mapping": "A04:2021 Insecure Design / A03:2021 Injection",
        "description": "The application receives external input without validating structure, type, range, or encoding against an explicit allowlist before processing.",
        "impact": "Enables injection, business-logic bypass, memory or CPU exhaustion, and unexpected crashes across downstream components.",
        "remediation": [
            "Parse and validate external data at trust boundaries using strict schemas (Pydantic, Zod, JSON Schema).",
            "Use allowlists for formats, enums, and lengths rather than ad-hoc denylist regexes.",
            "Enforce maximum payload sizes and reject unknown fields where appropriate.",
        ],
        "verification": "Add boundary unit tests with malformed types, empty values, oversized strings, and unexpected fields.",
    },
    "CWE-22": {
        "name": "Improper Limitation of a Pathname to a Restricted Directory (Path Traversal)",
        "owasp_mapping": "A01:2021 Broken Access Control",
        "description": "User-controlled input constructs a filesystem path containing traversal sequences (such as '../') that escape the intended base directory.",
        "impact": "Arbitrary file read (credentials, configs, keys) or arbitrary file overwrite leading to remote code execution.",
        "remediation": [
            "Resolve both the base directory and candidate path with Path.resolve() and verify candidate.is_relative_to(base_dir).",
            "Prefer opaque generated identifiers mapped to stored filenames rather than trusting user-supplied filenames.",
            "Reject absolute paths, null bytes, and symlink escapes outside the allowed root.",
        ],
        "verification": "Test with '../', '..\\\\', URL-encoded traversal sequences, and absolute path inputs.",
    },
    "CWE-78": {
        "name": "Improper Neutralization of Special Elements used in an OS Command (OS Command Injection)",
        "owasp_mapping": "A03:2021 Injection",
        "description": "Untrusted input is concatenated into a shell command string executed by an operating system command interpreter.",
        "impact": "Full arbitrary command execution with the privileges of the application process.",
        "remediation": [
            "Replace shell invocations with native language or library APIs whenever possible.",
            "When invoking subprocesses, pass an explicit argument list with shell=False.",
            "Allowlist command arguments and never pass untrusted flags or shell metacharacters.",
        ],
        "verification": "Audit all subprocess/exec calls for shell=True or string interpolation and add negative tests with ';', '|', and '$()'.",
    },
    "CWE-79": {
        "name": "Improper Neutralization of Input During Web Page Generation (Cross-Site Scripting)",
        "owasp_mapping": "A03:2021 Injection",
        "description": "Untrusted data is rendered into HTML, JavaScript, or DOM sinks without context-appropriate encoding or sanitization.",
        "impact": "Session hijacking, credential theft, unauthorized actions executed in the victim browser, and UI redressing.",
        "remediation": [
            "Rely on framework auto-escaping and avoid dangerouslySetInnerHTML, innerHTML, and v-html.",
            "When rich HTML is strictly required, sanitize with a vetted allowlist library (such as DOMPurify).",
            "Deploy a strict Content-Security-Policy (CSP) and mark session cookies HttpOnly.",
        ],
        "verification": "Test rendering of script tags, event handlers (onerror/onload), and javascript: URLs in inputs.",
    },
    "CWE-89": {
        "name": "Improper Neutralization of Special Elements used in an SQL Command (SQL Injection)",
        "owasp_mapping": "A03:2021 Injection",
        "description": "Untrusted input is interpolated or concatenated directly into SQL queries instead of bound parameters.",
        "impact": "Unauthorized data extraction, modification, deletion, authentication bypass, and database server compromise.",
        "remediation": [
            "Use parameterized queries / prepared statements or ORM query builders for all dynamic values.",
            "For dynamic identifiers (column names, sort directions), enforce strict static allowlists.",
            "Run application database accounts with least privilege.",
        ],
        "verification": "Inspect raw SQL calls and test query endpoints with quotes, boolean tautologies, and comment tokens.",
    },
    "CWE-94": {
        "name": "Improper Control of Generation of Code (Code Injection)",
        "owasp_mapping": "A03:2021 Injection",
        "description": "External input reaches dynamic code evaluation primitives such as eval, exec, Function constructors, or unsafe template expressions.",
        "impact": "Arbitrary code execution within the application runtime.",
        "remediation": [
            "Eliminate eval, exec, compile, and dynamic Function creation on external inputs.",
            "Use safe data parsers (json.loads, ast.literal_eval) or sandboxed expression evaluators.",
        ],
        "verification": "Search codebase for eval/exec/new Function and confirm zero untrusted data flows into them.",
    },
    "CWE-200": {
        "name": "Exposure of Sensitive Information to an Unauthorized Actor",
        "owasp_mapping": "A01:2021 Broken Access Control / A02:2021 Cryptographic Failures",
        "description": "Internal state, private user data, server secrets, or configuration values are exposed to unauthorized clients or bundles.",
        "impact": "Credential theft, privacy breaches, and reconnaissance enabling secondary attacks.",
        "remediation": [
            "Return explicit response DTOs rather than raw ORM or database records.",
            "Keep server-only secrets out of client environment prefixes (such as NEXT_PUBLIC_* or VITE_*).",
            "Restrict debug endpoints, source maps, and verbose telemetry in production.",
        ],
        "verification": "Inspect API responses and built frontend bundles for private fields, tokens, and internal metadata.",
    },
    "CWE-209": {
        "name": "Generation of Error Message Containing Sensitive Information",
        "owasp_mapping": "A05:2021 Security Misconfiguration",
        "description": "Detailed stack traces, SQL errors, file paths, or library versions are returned in client-facing error responses.",
        "impact": "Exposes internal architecture, query structures, and vulnerable components to attackers.",
        "remediation": [
            "Configure global exception handlers to return generic client error messages with a correlation ID.",
            "Keep full stack traces restricted to structured server-side logs.",
            "Disable framework debug modes in production environments.",
        ],
        "verification": "Trigger 4xx and 5xx errors in integration tests and assert responses omit stack traces and SQL text.",
    },
    "CWE-250": {
        "name": "Execution with Unnecessary Privileges",
        "owasp_mapping": "A05:2021 Security Misconfiguration",
        "description": "Processes, containers, or cloud roles run with root or overly broad permissions not required for their task.",
        "impact": "Turns minor application vulnerabilities into full host, container, or cloud environment compromise.",
        "remediation": [
            "Create and switch to a dedicated non-root USER in Dockerfiles.",
            "Drop Linux capabilities (cap_drop: [ALL]), set no-new-privileges, and use read-only root filesystems.",
            "Scope cloud IAM roles and database users to least privilege.",
        ],
        "verification": "Inspect Dockerfiles, compose manifests, and IAM policies for root execution or wildcard permissions.",
    },
    "CWE-269": {
        "name": "Improper Privilege Management",
        "owasp_mapping": "A01:2021 Broken Access Control / A05:2021 Security Misconfiguration",
        "description": "The system fails to restrict privilege assignment, elevation, or host-level mounts (such as privileged containers or docker.sock).",
        "impact": "Privilege escalation and full host or tenant takeover.",
        "remediation": [
            "Never mount /var/run/docker.sock or run privileged containers in application workloads.",
            "Enforce explicit role transition checks on the server side.",
        ],
        "verification": "Run IaC/container misconfiguration scans (Trivy) and review role assignment endpoints.",
    },
    "CWE-287": {
        "name": "Improper Authentication",
        "owasp_mapping": "A07:2021 Identification and Authentication Failures",
        "description": "The application fails to reliably verify caller identity, accepts forged or unsigned tokens, or skips auth checks on protected routes.",
        "impact": "Account takeover and unauthorized access to protected operations.",
        "remediation": [
            "Verify JWT signatures, issuer, audience, expiration, and explicit allowed algorithms (never allow 'none').",
            "Use constant-time comparison (hmac.compare_digest) for secret tokens and API keys.",
            "Apply authentication middleware globally by default and opt-in public routes explicitly.",
        ],
        "verification": "Test endpoints with missing, expired, unsigned, and tampered credentials.",
    },
    "CWE-306": {
        "name": "Missing Authentication for Critical Function",
        "owasp_mapping": "A07:2021 Identification and Authentication Failures",
        "description": "Sensitive endpoints, administrative actions, or internal webhooks execute without verifying caller authentication.",
        "impact": "Unauthenticated attackers can execute privileged or destructive operations.",
        "remediation": [
            "Require authentication on every state-changing and sensitive read endpoint by default.",
            "Authenticate incoming webhooks using HMAC signatures verified with constant-time comparison.",
        ],
        "verification": "Run unauthenticated requests against all non-public routes and assert HTTP 401.",
    },
    "CWE-307": {
        "name": "Improper Restriction of Excessive Authentication Attempts",
        "owasp_mapping": "A07:2021 Identification and Authentication Failures",
        "description": "Authentication, OTP, or password-reset endpoints lack rate limiting, backoff, or lockout protections.",
        "impact": "Enables brute-force and credential-stuffing attacks against user accounts.",
        "remediation": [
            "Apply per-IP and per-account rate limits with exponential backoff on login, MFA, and reset flows.",
            "Return uniform error responses to prevent account enumeration.",
        ],
        "verification": "Write automated burst tests against auth endpoints confirming HTTP 429 throttling.",
    },
    "CWE-327": {
        "name": "Use of a Broken or Risky Cryptographic Algorithm",
        "owasp_mapping": "A02:2021 Cryptographic Failures",
        "description": "The application relies on deprecated algorithms such as MD5, SHA-1, DES, RC4, or ECB block mode for security purposes.",
        "impact": "Ciphertext forgery, hash collisions, and offline recovery of protected data.",
        "remediation": [
            "Use authenticated encryption (AES-256-GCM or ChaCha20-Poly1305) via maintained crypto libraries.",
            "Use SHA-256/SHA-3 for integrity and HMAC-SHA256 for message authentication.",
            "Generate keys, nonces, and tokens with a CSPRNG (secrets module or crypto.randomBytes).",
        ],
        "verification": "Scan codebase for md5, sha1, DES, RC4, ECB, and non-cryptographic random usage.",
    },
    "CWE-352": {
        "name": "Cross-Site Request Forgery (CSRF)",
        "owasp_mapping": "A01:2021 Broken Access Control",
        "description": "Cookie-authenticated state-changing endpoints do not verify request origin or anti-CSRF tokens.",
        "impact": "Malicious websites can trigger authenticated state changes on behalf of logged-in users.",
        "remediation": [
            "Set SameSite=Lax or SameSite=Strict on session cookies.",
            "Enforce synchronizer CSRF tokens or Origin/Referer verification on cookie-based state-changing routes.",
            "Never perform state mutations via GET requests.",
        ],
        "verification": "Test cross-origin POST requests without valid CSRF tokens or Origin headers.",
    },
    "CWE-384": {
        "name": "Session Fixation",
        "owasp_mapping": "A07:2021 Identification and Authentication Failures",
        "description": "The application fails to invalidate and regenerate session identifiers upon authentication or privilege changes.",
        "impact": "An attacker who pre-sets a session ID hijacks the user session once they log in.",
        "remediation": [
            "Regenerate session identifiers after login, password change, and role elevation.",
            "Invalidate server-side session state completely upon logout.",
        ],
        "verification": "Assert that the session cookie value changes before and after authentication.",
    },
    "CWE-434": {
        "name": "Unrestricted Upload of File with Dangerous Type",
        "owasp_mapping": "A04:2021 Insecure Design",
        "description": "Uploaded files are accepted or served without verifying file type, content signature, size, or execution isolation.",
        "impact": "Remote code execution, stored XSS via SVG/HTML uploads, or storage denial of service.",
        "remediation": [
            "Enforce strict allowlists on file extensions, MIME types, and magic bytes plus hard size caps.",
            "Store uploads outside the webroot or in isolated object storage with randomized filenames.",
            "Serve downloads with Content-Disposition: attachment and X-Content-Type-Options: nosniff.",
        ],
        "verification": "Attempt uploading executable, SVG, HTML, and oversized files with spoofed Content-Type headers.",
    },
    "CWE-502": {
        "name": "Deserialization of Untrusted Data",
        "owasp_mapping": "A08:2021 Software and Data Integrity Failures",
        "description": "Untrusted input is passed to object deserializers (pickle, yaml.load, Java ObjectInputStream) that instantiate arbitrary classes.",
        "impact": "Remote code execution, authentication bypass, or denial of service.",
        "remediation": [
            "Use data-only formats like JSON and validate parsed payloads against strict schemas.",
            "Replace yaml.load with yaml.safe_load and ban pickle on untrusted inputs.",
        ],
        "verification": "Search codebase for pickle, shelve, marshal, and unsafe yaml loaders.",
    },
    "CWE-532": {
        "name": "Insertion of Sensitive Information into Log File",
        "owasp_mapping": "A09:2021 Security Logging and Monitoring Failures",
        "description": "Passwords, JWTs, API keys, authorization headers, or personal data are written into application logs.",
        "impact": "Anyone with log access or log-aggregator exposure gains credentials and sensitive user data.",
        "remediation": [
            "Redact Authorization headers, cookies, password fields, and API keys centrally in logging formatters.",
            "Avoid logging raw request bodies or environment dumps.",
        ],
        "verification": "Inspect log outputs during auth and error test runs to verify secret values never appear.",
    },
    "CWE-601": {
        "name": "URL Redirection to Untrusted Site (Open Redirect)",
        "owasp_mapping": "A01:2021 Broken Access Control",
        "description": "A user-supplied URL parameter directs the application to redirect users to arbitrary external domains.",
        "impact": "Facilitates phishing attacks and OAuth token theft via trusted domains.",
        "remediation": [
            "Permit only relative paths starting with a single '/' (rejecting '//' and protocol schemes).",
            "If external redirects are required, validate against an explicit host allowlist.",
        ],
        "verification": "Test redirect parameters with 'https://evil.example', '//evil.example', and '/\\evil.example'.",
    },
    "CWE-639": {
        "name": "Authorization Bypass Through User-Controlled Key (IDOR / BOLA)",
        "owasp_mapping": "A01:2021 Broken Access Control",
        "description": "Endpoints retrieve or mutate records by user-supplied object IDs without checking caller ownership or tenant scope.",
        "impact": "Horizontal or vertical unauthorized read, modification, or deletion of other users' data.",
        "remediation": [
            "Scope every database query by authenticated caller/tenant ID from the server session.",
            "Verify object-level authorization inside the service or repository layer before returning or mutating records.",
            "Return 404 or 403 consistently when ownership verification fails.",
        ],
        "verification": "Add cross-user/cross-tenant abuse-case tests asserting User A cannot read or mutate User B's objects.",
    },
    "CWE-798": {
        "name": "Use of Hard-coded Credentials",
        "owasp_mapping": "A02:2021 Cryptographic Failures / A07:2021 Identification and Authentication Failures",
        "description": "API keys, passwords, private keys, or signing secrets are embedded directly in source code, Dockerfiles, or config templates.",
        "impact": "Immediate credential compromise whenever source code, build layers, or artifacts are accessed.",
        "remediation": [
            "Load all secrets from environment variables or a dedicated secret manager at runtime.",
            "Rotate any exposed credential immediately and run secret scanners (gitleaks, trivy) in CI.",
        ],
        "verification": "Run secret scanning across the repository and git history before merging.",
    },
    "CWE-829": {
        "name": "Inclusion of Functionality from Untrusted Control Sphere",
        "owasp_mapping": "A08:2021 Software and Data Integrity Failures",
        "description": "Applications or builds pull mutable external scripts, packages, CI actions, or container base images without integrity pinning.",
        "impact": "Supply-chain compromise resulting in arbitrary code execution in CI, containers, or browsers.",
        "remediation": [
            "Pin container base images by sha256 digest and CI actions by full commit SHA.",
            "Commit lockfiles with hashes and enforce Subresource Integrity (SRI) for external browser scripts.",
        ],
        "verification": "Audit Dockerfiles, GitHub workflows, and HTML templates for floating tags like ':latest' or unpinned URLs.",
    },
    "CWE-862": {
        "name": "Missing Authorization",
        "owasp_mapping": "A01:2021 Broken Access Control",
        "description": "An endpoint or server action checks authentication (or nothing) but omits role, permission, or capability authorization checks.",
        "impact": "Standard users can invoke administrative or restricted business operations.",
        "remediation": [
            "Enforce explicit RBAC/ABAC permission checks on every route, RPC handler, and server action.",
            "Deny access by default whenever no policy explicitly grants the requested action.",
        ],
        "verification": "Test every privileged route using a low-privilege authenticated account and assert HTTP 403.",
    },
    "CWE-863": {
        "name": "Incorrect Authorization",
        "owasp_mapping": "A01:2021 Broken Access Control",
        "description": "Authorization logic exists but evaluates the wrong principal, role, HTTP method, or resource attribute.",
        "impact": "Allows attackers to bypass access checks via alternate methods, edge cases, or mismatched scopes.",
        "remediation": [
            "Centralize policy evaluation into tested authorization helpers rather than duplicating ad-hoc conditionals.",
            "Verify authorization on every HTTP method and state transition.",
        ],
        "verification": "Write matrix tests covering roles, actions, and negative edge cases.",
    },
    "CWE-915": {
        "name": "Improperly Controlled Modification of Dynamically-Determined Object Attributes (Mass Assignment)",
        "owasp_mapping": "A04:2021 Insecure Design / A01:2021 Broken Access Control",
        "description": "Raw request payloads are bound directly to database models or objects without an explicit field allowlist.",
        "impact": "Attackers overwrite privileged fields such as role, is_admin, tenant_id, or account_balance.",
        "remediation": [
            "Bind incoming payloads to explicit schema DTOs listing only user-editable fields.",
            "Map validated DTO fields explicitly onto persistence models.",
        ],
        "verification": "Send extra privileged fields in update requests and assert they are rejected or ignored.",
    },
    "CWE-916": {
        "name": "Use of Password Hash With Insufficient Computational Effort",
        "owasp_mapping": "A02:2021 Cryptographic Failures",
        "description": "Passwords are stored in plaintext or hashed with fast general-purpose hashes (MD5, SHA-1, SHA-256) without memory-hard KDFs.",
        "impact": "Leaked password databases can be cracked rapidly using GPUs.",
        "remediation": [
            "Hash passwords with Argon2id (preferred), bcrypt, or scrypt with modern cost parameters and unique per-user salts.",
            "Verify passwords using the library's constant-time verification function.",
        ],
        "verification": "Inspect authentication code and stored password hashes to confirm Argon2id/bcrypt usage.",
    },
    "CWE-918": {
        "name": "Server-Side Request Forgery (SSRF)",
        "owasp_mapping": "A10:2021 Server-Side Request Forgery",
        "description": "The server makes outbound HTTP or network requests to a user-controlled URL without validating scheme, host, or resolved IP.",
        "impact": "Access to cloud metadata services (169.254.169.254), internal admin interfaces, and private network scanning.",
        "remediation": [
            "Allowlist permitted schemes (https) and hostnames explicitly.",
            "Resolve DNS and reject loopback, private, link-local, and multicast IP ranges before connecting.",
            "Disable automatic HTTP redirects or re-validate every redirect target.",
        ],
        "verification": "Test outbound-fetching endpoints with 127.0.0.1, [::1], 169.254.169.254, and redirect chains.",
    },
    "CWE-1321": {
        "name": "Improperly Controlled Modification of Object Prototype Attributes (Prototype Pollution)",
        "owasp_mapping": "A03:2021 Injection / A04:2021 Insecure Design",
        "description": "Recursive object merge or dynamic property assignment in JavaScript/TypeScript permits '__proto__', 'constructor', or 'prototype' keys.",
        "impact": "Application-wide logic bypass, denial of service, or gadget-driven remote code execution.",
        "remediation": [
            "Reject '__proto__', 'constructor', and 'prototype' keys during deep merges and validation.",
            "Use Map or Object.create(null) for untrusted key-value dictionaries.",
        ],
        "verification": "Send JSON payloads containing '__proto__' keys to merge/update endpoints and assert Object.prototype is unaffected.",
    },
    "CWE-1395": {
        "name": "Dependency on Vulnerable Third-Party Component",
        "owasp_mapping": "A06:2021 Vulnerable and Outdated Components",
        "description": "The application includes direct or transitive third-party packages with known publicly disclosed vulnerabilities (CVEs).",
        "impact": "Inherited remote code execution, auth bypass, or data exposure depending on reachability of the vulnerable library.",
        "remediation": [
            "Audit manifests and lockfiles continuously via Google OSV, trivy, pip-audit, or npm audit.",
            "Upgrade affected packages to verified fixed versions and pin lockfiles cleanly.",
            "Remove unused dependencies to shrink attack surface.",
        ],
        "verification": "Run SCA scans and OSV queries against lockfiles after every dependency update.",
    },
}


def normalize_cwe_id(cwe_id: str) -> tuple[str, int]:
    """Normalize inputs like '79', 'cwe-79', or 'CWE-079' into ('CWE-79', 79)."""
    match = CWE_PATTERN.match(cwe_id.strip())
    if not match:
        raise ValueError(
            f"Invalid CWE identifier '{cwe_id}'. Expected format such as 'CWE-79' or '79'."
        )
    num = int(match.group(1))
    return f"CWE-{num}", num


def _fetch_mitre_cwe(
    cwe_num: int,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: httpx.Client | None = None,
) -> dict[str, Any] | None:
    """Query the official MITRE CWE REST API as an online fallback for uncataloged CWEs."""
    url = MITRE_CWE_API_URL.format(cwe_num=cwe_num)
    try:
        if client is not None:
            response = client.get(url, timeout=timeout)
        else:
            with httpx.Client(timeout=timeout) as session:
                response = session.get(url)
        if response.status_code != 200:
            return None
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None

    weaknesses = payload.get("Weaknesses") if isinstance(payload, dict) else None
    if not isinstance(weaknesses, list) or not weaknesses:
        return None
    entry = weaknesses[0]
    if not isinstance(entry, dict):
        return None

    consequences = entry.get("CommonConsequences", [])
    impacts: list[str] = []
    if isinstance(consequences, list):
        for item in consequences[:3]:
            if isinstance(item, dict):
                impact_list = item.get("Impact", [])
                if isinstance(impact_list, list):
                    impacts.extend(str(i) for i in impact_list if i)

    mitigations = entry.get("PotentialMitigations", [])
    remediation: list[str] = []
    if isinstance(mitigations, list):
        for item in mitigations[:4]:
            if isinstance(item, dict) and item.get("Description"):
                desc = str(item["Description"]).strip()
                if len(desc) > 260:
                    desc = desc[:257].rstrip() + "..."
                remediation.append(desc)

    return {
        "status": "ok",
        "source": "mitre_api",
        "cwe_id": f"CWE-{cwe_num}",
        "name": str(entry.get("Name", f"CWE-{cwe_num}")),
        "owasp_mapping": "Consult OWASP Top 10 mapping for context",
        "description": str(entry.get("Description", "")).strip(),
        "impact": "; ".join(dict.fromkeys(impacts)) or "Refer to MITRE CWE definition for technical impact.",
        "remediation": remediation or ["Consult official MITRE CWE mitigation guidance."],
        "verification": "Add targeted negative tests and SAST checks covering this weakness pattern.",
        "reference_url": CWE_WEB_URL.format(cwe_num=cwe_num),
    }


def get_cwe_guidance(
    cwe_id: str,
    *,
    allow_remote: bool = True,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Return structured guidance, impact, and remediation for a CWE identifier."""
    try:
        canonical_id, cwe_num = normalize_cwe_id(cwe_id)
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}

    local_entry = CWE_CATALOG.get(canonical_id)
    if local_entry is not None:
        return {
            "status": "ok",
            "source": "local_catalog",
            "cwe_id": canonical_id,
            **local_entry,
            "reference_url": CWE_WEB_URL.format(cwe_num=cwe_num),
        }

    if allow_remote:
        remote_entry = _fetch_mitre_cwe(cwe_num, timeout=timeout, client=client)
        if remote_entry is not None:
            return remote_entry

    return {
        "status": "not_found_locally",
        "source": "fallback",
        "cwe_id": canonical_id,
        "message": (
            f"{canonical_id} is not in the offline core catalog and could not be fetched "
            "from the MITRE CWE API."
        ),
        "reference_url": CWE_WEB_URL.format(cwe_num=cwe_num),
    }
