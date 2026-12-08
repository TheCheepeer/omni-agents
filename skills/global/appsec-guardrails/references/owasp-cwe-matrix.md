# OWASP Top 10 and CWE Practical Matrix

Reference manual mapping high-impact OWASP Top 10 categories and CWEs to concrete vulnerable and secure code patterns across Python/FastAPI, TypeScript/Next.js, and Docker/Infrastructure.

## Quick Reference Summary

| OWASP Category | Primary CWEs | Core Prevention Control |
| --- | --- | --- |
| A01 Broken Access Control | CWE-639 (IDOR), CWE-862 (Missing AuthZ), CWE-22 (Path Traversal) | Enforce server-side ownership checks; resolve and confine filesystem paths. |
| A02 Cryptographic Failures | CWE-798 (Hardcoded Secrets), CWE-327 (Weak Crypto), CWE-916 (Weak Password Hash) | Use secret managers/env vars, Argon2id/bcrypt, TLS, and CSPRNGs. |
| A03 Injection | CWE-89 (SQLi), CWE-78 (OS Command Injection), CWE-79 (XSS) | Parameterize queries, use `shell=False` argument arrays, escape/sanitize HTML. |
| A04 Insecure Design | CWE-20 (Improper Input Validation), CWE-915 (Mass Assignment) | Parse at boundaries with strict allowlist schemas and rate limits. |
| A05 Security Misconfiguration | CWE-209 (Info Exposure in Errors), CWE-250 (Excessive Privileges) | Disable debug in prod, return generic errors, run non-root containers. |
| A06 Vulnerable Components | CWE-1395 (Vulnerable Third-Party Dependency) | Pin lockfiles, run SCA (`trivy`, `pip-audit`, `npm audit`), query OSV. |
| A07 Auth Failures | CWE-287 (Improper Auth), CWE-384 (Session Fixation) | Verify tokens/signatures strictly, rotate sessions, enforce MFA/rate limits. |
| A08 Data Integrity Failures | CWE-502 (Insecure Deserialization), CWE-829 (Untrusted Inclusion) | Reject `pickle`/`yaml.load`, pin image digests, verify CI artifacts. |
| A09 Logging and Monitoring | CWE-532 (Sensitive Info in Logs), CWE-778 (Insufficient Logging) | Log auth/authz events structurally; strip secrets, tokens, and PII. |
| A10 SSRF | CWE-918 (Server-Side Request Forgery), CWE-601 (Open Redirect) | Allowlist schemes/hosts and block private/link-local IP ranges post-DNS. |

---

## Stack 1: Python and FastAPI

### 1. SQL Injection (OWASP A03 / CWE-89)

**Vulnerable:**

```python
async def get_user_by_email(db, email: str):
    query = f"SELECT id, email FROM users WHERE email = '{email}'"
    return await db.fetch_one(query)
```

**Secure:**

```python
from sqlalchemy import text

async def get_user_by_email(db, email: str):
    stmt = text("SELECT id, email FROM users WHERE email = :email")
    result = await db.execute(stmt, {"email": email})
    return result.mappings().first()
```

### 2. OS Command Injection (OWASP A03 / CWE-78)

**Vulnerable:**

```python
import subprocess

def scan_repo(repo_path: str) -> str:
    return subprocess.check_output(f"trivy fs {repo_path}", shell=True, text=True)
```

**Secure:**

```python
import subprocess
from pathlib import Path

def scan_repo(repo_path: Path) -> str:
    resolved = repo_path.resolve(strict=True)
    if not resolved.is_dir():
        raise ValueError("Target must be an existing directory")
    proc = subprocess.run(
        ["trivy", "fs", "--format", "json", str(resolved)],
        shell=False,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    return proc.stdout
```

### 3. IDOR / Broken Object Level Authorization (OWASP A01 / CWE-639)

**Vulnerable:**

```python
@router.get("/invoices/{invoice_id}")
async def get_invoice(invoice_id: str, db=Depends(get_db)):
    return await db.get_invoice_by_id(invoice_id)
```

**Secure:**

```python
@router.get("/invoices/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db),
):
    invoice = await db.get_invoice_for_tenant(
        invoice_id=invoice_id,
        tenant_id=current_user.tenant_id,
    )
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice
```

### 4. Path Traversal (OWASP A01 / CWE-22)

**Vulnerable:**

```python
from pathlib import Path

UPLOAD_ROOT = Path("/var/app/uploads")

def read_upload(filename: str) -> bytes:
    return (UPLOAD_ROOT / filename).read_bytes()
```

**Secure:**

```python
from pathlib import Path

UPLOAD_ROOT = Path("/var/app/uploads").resolve()

def read_upload(filename: str) -> bytes:
    candidate = (UPLOAD_ROOT / filename).resolve()
    if not candidate.is_relative_to(UPLOAD_ROOT) or not candidate.is_file():
        raise PermissionError("Invalid file path")
    return candidate.read_bytes()
```

### 5. SSRF on Outbound HTTP Requests (OWASP A10 / CWE-918)

**Vulnerable:**

```python
import httpx

async def fetch_webhook_preview(url: str) -> str:
    async with httpx.AsyncClient() as client:
        resp = await client.get(url)
        return resp.text
```

**Secure:**

```python
import ipaddress
import socket
from urllib.parse import urlparse
import httpx

ALLOWED_HOSTS = {"hooks.example.com", "api.partner.example"}

def validate_outbound_url(raw_url: str) -> str:
    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("Host or scheme not permitted")
    for info in socket.getaddrinfo(parsed.hostname, parsed.port or 443):
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError("Resolved IP is non-global")
    return raw_url

async def fetch_webhook_preview(url: str) -> str:
    safe_url = validate_outbound_url(url)
    async with httpx.AsyncClient(follow_redirects=False, timeout=10.0) as client:
        resp = await client.get(safe_url)
        resp.raise_for_status()
        return resp.text
```

### 6. Insecure Deserialization and Password Hashing (OWASP A08, A02 / CWE-502, CWE-916)

**Vulnerable:**

```python
import hashlib
import pickle
import yaml

def load_state(blob: bytes):
    return pickle.loads(blob)

def load_config(raw: str):
    return yaml.load(raw, Loader=yaml.Loader)

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()
```

**Secure:**

```python
import json
import yaml
from argon2 import PasswordHasher

_hasher = PasswordHasher()

def load_state(blob: bytes) -> dict:
    return json.loads(blob.decode("utf-8"))

def load_config(raw: str) -> dict:
    return yaml.safe_load(raw) or {}

def hash_password(password: str) -> str:
    return _hasher.hash(password)
```

---

## Stack 2: TypeScript and Next.js

### 1. Cross-Site Scripting (OWASP A03 / CWE-79)

**Vulnerable:**

```tsx
export function CommentBody({ html }: { html: string }) {
    return <div dangerouslySetInnerHTML={{ __html: html }} />;
}
```

**Secure:**

```tsx
import DOMPurify from "isomorphic-dompurify";

export function CommentBody({ html }: { html: string }) {
    const clean = DOMPurify.sanitize(html, {
        ALLOWED_TAGS: ["b", "i", "em", "strong", "p", "code", "pre", "a"],
        ALLOWED_ATTR: ["href"],
    });
    return <div dangerouslySetInnerHTML={{ __html: clean }} />;
}
```

### 2. Missing Authorization and Mass Assignment in Server Actions (OWASP A01, A04 / CWE-862, CWE-915)

**Vulnerable:**

```ts
"use server";

export async function updateProfile(userId: string, formData: Record<string, unknown>) {
    await db.user.update({
        where: { id: userId },
        data: formData, // Attacker can pass { role: "ADMIN" }
    });
}
```

**Secure:**

```ts
"use server";

import { z } from "zod";
import { getSession } from "@/lib/auth";

const UpdateProfileSchema = z.object({
    displayName: z.string().trim().min(1).max(80),
    bio: z.string().max(300).optional(),
});

export async function updateProfile(rawInput: unknown) {
    const session = await getSession();
    if (!session?.userId) {
        throw new Error("Unauthorized");
    }
    const parsed = UpdateProfileSchema.parse(rawInput);
    await db.user.update({
        where: { id: session.userId },
        data: { displayName: parsed.displayName, bio: parsed.bio },
    });
}
```

### 3. Client Secret Exposure via `NEXT_PUBLIC_` (OWASP A02 / CWE-200, CWE-798)

**Vulnerable:**

```ts
// Embedded into browser JavaScript bundle
const stripeKey = process.env.NEXT_PUBLIC_STRIPE_SECRET_KEY;
```

**Secure:**

```ts
// Keep server-only secrets out of NEXT_PUBLIC_* and enforce server-only imports
import "server-only";

const stripeKey = process.env.STRIPE_SECRET_KEY;
if (!stripeKey) {
    throw new Error("Missing server configuration");
}
```

### 4. Open Redirect (OWASP A01 / CWE-601)

**Vulnerable:**

```ts
import { NextRequest, NextResponse } from "next/server";

export function GET(req: NextRequest) {
    const nextUrl = req.nextUrl.searchParams.get("next") ?? "/";
    return NextResponse.redirect(new URL(nextUrl, req.url));
}
```

**Secure:**

```ts
import { NextRequest, NextResponse } from "next/server";

export function GET(req: NextRequest) {
    const raw = req.nextUrl.searchParams.get("next") ?? "/";
    const isSafeRelative = raw.startsWith("/") && !raw.startsWith("//");
    const safePath = isSafeRelative ? raw : "/";
    return NextResponse.redirect(new URL(safePath, req.nextUrl.origin));
}
```

---

## Stack 3: Docker and Infrastructure

### 1. Root Container, Unpinned Tag, and Baked Secrets (OWASP A05, A08 / CWE-250, CWE-798, CWE-829)

**Vulnerable:**

```dockerfile
FROM python:latest
ARG DATABASE_PASSWORD
ENV DATABASE_PASSWORD=${DATABASE_PASSWORD}
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0"]
```

**Secure:**

```dockerfile
FROM python:3.12-slim@sha256:REPLACE_WITH_VERIFIED_DIGEST

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system app && useradd --system --gid app --create-home app
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

COPY --chown=app:app src/ ./src/

USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 2. Docker Compose Hardening (OWASP A05 / CWE-250, CWE-269)

**Vulnerable:**

```yaml
services:
  api:
    image: my-api:latest
    privileged: true
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
```

**Secure:**

```yaml
services:
  api:
    image: ghcr.io/org/my-api@sha256:REPLACE_WITH_VERIFIED_DIGEST
    read_only: true
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    tmpfs:
      - /tmp:noexec,nosuid,size=64m
    env_file:
      - ./secrets/api.env
```
