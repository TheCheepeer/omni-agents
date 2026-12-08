# OWASP SAMM Engineering Governance Controls

Actionable OWASP Software Assurance Maturity Model (SAMM) controls mapped to day-to-day engineering workflows, CI/CD pipelines, abuse-case testing, and dependency lifecycle management.

## Business Function Matrix

| SAMM Function | Security Practice | Minimum Baseline (Level 1) | Mature Engineering Standard (Level 2-3) |
| --- | --- | --- | --- |
| **Design** | Threat Assessment | Identify high-risk entry points and trust boundaries before implementing auth, payments, or file/network I/O. | Maintain lightweight per-feature threat models (STRIDE) linked to PRs for sensitive surfaces. |
| **Design** | Security Requirements | State explicit authz, input schema, rate-limit, and data-classification requirements in tickets. | Encode reusable security acceptance criteria and abuse cases into feature templates. |
| **Design** | Security Architecture | Standardize on vetted frameworks for auth, ORM/SQL, validation, and secret storage. | Enforce centralized authz middleware, egress allowlists, and shared hardened base images. |
| **Implementation** | Secure Build | Lock dependency versions (`uv.lock`, `package-lock.json`, `Cargo.lock`) and run SCA in CI. | Generate CycloneDX/SPDX SBOMs, pin base image digests, and fail builds on High/Critical CVEs. |
| **Implementation** | Secure Deployment | Inject secrets strictly at runtime via vault or CI secret store; never commit `.env` files. | Sign build artifacts, enforce immutable deployments, and gate production deploys with environment approvals. |
| **Implementation** | Defect Management | Track security findings with severity labels and CWE/CVE references in the issue tracker. | Enforce remediation SLAs (Critical: 24-72h, High: 7-14d, Medium: 30d) with regression tests for every fix. |
| **Verification** | Architecture Assessment | Review trust boundaries, privilege scopes, and third-party integrations during design review. | Re-verify architecture invariants whenever auth, tenancy, or external integrations change. |
| **Verification** | Requirements-Driven Testing | Write automated negative tests for authn/authz, input bounds, and error handling. | Maintain a suite of abuse-case tests (IDOR, privilege escalation, malformed payloads, replay) in CI. |
| **Verification** | Security Testing | Run SAST (`semgrep`) and SCA (`trivy`, `pip-audit`, `npm audit`) on every PR. | Pair SAST/SCA with container scanning, secret scanning (`gitleaks`), and periodic DAST on staging. |
| **Operations** | Incident Management | Document how to revoke credentials, rotate signing keys, and disable compromised endpoints. | Run periodic key-rotation drills and log structured security telemetry with correlation IDs. |
| **Operations** | Environment Management | Separate dev/staging/prod credentials, disable debug flags, and restrict inbound/outbound network rules. | Continuously scan runtime images and IaC templates for drift and newly disclosed CVEs. |
| **Operations** | Operational Management | Define retention limits for logs/backups and redact secrets and PII before persistence. | Automate dependency update PRs and monitor upstream advisories daily via OSV/NVD feeds. |

---

## CI/CD Pipeline Security Gates

Apply security checks across three cadences so fast developer feedback is never sacrificed for deep assurance.

### 1. Pull Request Gate (Fast, Blocking)

- **Secret Scanning:** Block commits introducing tokens, private keys, or connection strings (`gitleaks` or `trufflehog`).
- **SAST:** Run `semgrep` with security rulesets scoped to changed files; block on High/Critical true positives.
- **SCA / Lockfile Audit:** Run `pip-audit`, `npm audit --audit-level=high`, or `trivy fs --scanners vuln,secret` against lockfiles.
- **Abuse-Case Tests:** Execute unit and integration security tests covering authorization boundaries and input validation.

### 2. Release / Main Branch Gate (Comprehensive, Blocking)

- **Container and IaC Scan:** Run `trivy image` / `trivy config` on built Docker images and Kubernetes/Terraform manifests.
- **SBOM Generation:** Emit a CycloneDX or SPDX SBOM artifact attached to the release (`trivy fs --format cyclonedx`).
- **Artifact Integrity:** Pin GitHub Actions to full commit SHAs and base container images to immutable `sha256` digests.

### 3. Scheduled Continuous Monitoring (Daily, Non-Blocking Alerting)

- **Zero-Day / New CVE Detection:** Re-query OSV (`lookup_osv_batch`) or run `trivy` daily against production lockfiles and images to catch vulnerabilities disclosed after deployment.
- **SLA Triage:** Open tracked remediation issues automatically with CVE ID, affected package, fixed version, and due date.

---

## Abuse-Case Testing Patterns

Functional tests verify that valid users succeed; abuse-case tests verify that attackers fail closed. For every sensitive endpoint or workflow, include at least:

1. **Cross-Tenant / IDOR Test (CWE-639):** Authenticate as User A and request, update, or delete a resource owned by User B. Assert `403` or `404` and confirm the record remains unchanged.
2. **Privilege Escalation Test (CWE-862, CWE-915):** Authenticate as a standard user and submit admin-only routes or extra payload fields (`role: "admin"`, `is_staff: true`, `tenant_id: "other"`). Assert rejection or ignored fields.
3. **Boundary and Injection Test (CWE-20, CWE-89, CWE-22):** Supply oversized payloads, path traversal segments (`../../etc/passwd`), and SQL/shell metacharacters. Assert clean `400`/`422` validation failure without stack traces.
4. **Auth Failure and Rate-Limit Test (CWE-287, CWE-307):** Submit expired, tampered, or missing tokens and burst invalid login attempts. Assert uniform error messages (no user enumeration) and throttling.
5. **Outbound Egress / SSRF Test (CWE-918):** Submit `http://127.0.0.1`, `http://169.254.169.254/latest/meta-data/`, and `file:///etc/passwd` to any URL-accepting endpoint. Assert immediate rejection before any network connection.

---

## Dependency Management Lifecycle

1. **Vet before adding:** Check maintenance activity, license compatibility, and live OSV advisories (`lookup_osv_vulnerabilities`) before introducing a new package.
2. **Pin reproducibly:** Commit lockfiles (`uv.lock`, `poetry.lock`, `package-lock.json`, `pnpm-lock.yaml`, `go.sum`, `Cargo.lock`) and use frozen install commands in CI (`uv sync --frozen`, `npm ci`).
3. **Minimize blast radius:** Prefer standard library capabilities over micro-packages; prune unused dependencies regularly.
4. **Triage advisories with reachability:** When a CVE appears, inspect whether the vulnerable code path is reachable, upgrade to the `fixed` version first, and only apply temporary documented waivers with an expiration date if no patch exists.
5. **Re-verify after patching:** Re-run lockfile audit (`run_local_security_audit` or `lookup_osv_batch`) and the automated test suite after every security upgrade.
