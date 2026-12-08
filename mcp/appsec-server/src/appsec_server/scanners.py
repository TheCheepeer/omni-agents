"""Safe, shell-free wrapper for running locally installed AppSec scanners."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

DEFAULT_SCANNER_TIMEOUT_SECONDS = 120
ALLOWED_SCANNERS = ("trivy", "pip-audit", "npm-audit", "semgrep")

SCANNER_INSTALL_HINTS: dict[str, str] = {
    "trivy": "Install Trivy: https://trivy.dev/docs/latest/getting-started/installation/",
    "pip-audit": "Install pip-audit: uv tool install pip-audit (or pip install pip-audit)",
    "npm-audit": "Requires Node.js/npm in PATH and a package-lock.json or npm-shrinkwrap.json",
    "semgrep": "Install Semgrep: uv tool install semgrep (or pip install semgrep)",
}

SEVERITY_ORDER: dict[str, int] = {
    "CRITICAL": 0,
    "HIGH": 1,
    "MEDIUM": 2,
    "LOW": 3,
    "INFO": 4,
    "UNKNOWN": 5,
}


def normalize_severity(raw: str | None) -> str:
    """Normalize scanner-specific severity labels into a consistent scale."""
    if not raw:
        return "UNKNOWN"
    upper = str(raw).strip().upper()
    mapping = {
        "CRITICAL": "CRITICAL",
        "ERROR": "HIGH",
        "HIGH": "HIGH",
        "MODERATE": "MEDIUM",
        "WARNING": "MEDIUM",
        "MEDIUM": "MEDIUM",
        "LOW": "LOW",
        "INFO": "INFO",
        "INFORMATIONAL": "INFO",
    }
    return mapping.get(upper, "UNKNOWN")


def validate_target_path(target_path: str) -> Path:
    """Resolve and validate the target directory before invoking any local scanner."""
    raw = target_path.strip()
    if not raw:
        raise ValueError("target_path must not be empty.")

    try:
        resolved = Path(raw).expanduser().resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"target_path does not exist or cannot be resolved: {exc}") from exc

    if not resolved.is_dir():
        raise ValueError(f"target_path must be an existing directory: {resolved}")

    if resolved == resolved.parent:
        raise ValueError(f"Refusing to scan filesystem root directory: {resolved}")

    allowed_roots_env = os.environ.get("APPSEC_ALLOWED_ROOTS", "").strip()
    if allowed_roots_env:
        allowed_roots: list[Path] = []
        for raw_root in allowed_roots_env.split(os.pathsep):
            entry = raw_root.strip()
            if entry:
                try:
                    allowed_roots.append(Path(entry).expanduser().resolve(strict=True))
                except OSError:
                    continue
        if allowed_roots and not any(
            resolved.is_relative_to(root) for root in allowed_roots
        ):
            raise PermissionError(
                f"target_path '{resolved}' is outside APPSEC_ALLOWED_ROOTS."
            )

    return resolved


def _safe_parse_json(raw_output: str) -> Any | None:
    """Parse JSON safely from scanner stdout, returning None on decode errors."""
    text = raw_output.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _parse_trivy_output(raw_output: str) -> list[dict[str, Any]]:
    data = _safe_parse_json(raw_output)
    if not isinstance(data, dict):
        return []
    findings: list[dict[str, Any]] = []
    for result in data.get("Results", []):
        if not isinstance(result, dict):
            continue
        target_name = str(result.get("Target", ""))
        for vuln in result.get("Vulnerabilities") or []:
            if not isinstance(vuln, dict):
                continue
            pkg = vuln.get("PkgName", "")
            installed = vuln.get("InstalledVersion", "")
            findings.append(
                {
                    "scanner": "trivy",
                    "category": "vulnerability",
                    "id": str(vuln.get("VulnerabilityID", "UNKNOWN")),
                    "severity": normalize_severity(vuln.get("Severity")),
                    "title": str(vuln.get("Title") or vuln.get("Description") or "")[:180],
                    "location": f"{target_name} ({pkg}@{installed})".strip(),
                    "fixed_version": vuln.get("FixedVersion") or None,
                }
            )
        for misconf in result.get("Misconfigurations") or []:
            if not isinstance(misconf, dict):
                continue
            findings.append(
                {
                    "scanner": "trivy",
                    "category": "misconfiguration",
                    "id": str(misconf.get("ID", "UNKNOWN")),
                    "severity": normalize_severity(misconf.get("Severity")),
                    "title": str(misconf.get("Title") or misconf.get("Message") or "")[:180],
                    "location": target_name,
                    "fixed_version": None,
                }
            )
        for secret in result.get("Secrets") or []:
            if not isinstance(secret, dict):
                continue
            line_num = secret.get("StartLine")
            loc = f"{target_name}:{line_num}" if line_num else target_name
            findings.append(
                {
                    "scanner": "trivy",
                    "category": "secret",
                    "id": str(secret.get("RuleID", "SECRET")),
                    "severity": normalize_severity(secret.get("Severity") or "HIGH"),
                    "title": str(secret.get("Title") or "Exposed secret detected")[:180],
                    "location": loc,
                    "fixed_version": None,
                }
            )
    return findings


def _parse_pip_audit_output(raw_output: str) -> list[dict[str, Any]]:
    data = _safe_parse_json(raw_output)
    deps = data.get("dependencies", []) if isinstance(data, dict) else data
    if not isinstance(deps, list):
        return []
    findings: list[dict[str, Any]] = []
    for dep in deps:
        if not isinstance(dep, dict):
            continue
        pkg = str(dep.get("name", ""))
        version = str(dep.get("version", ""))
        for vuln in dep.get("vulns") or []:
            if not isinstance(vuln, dict):
                continue
            fix_versions = vuln.get("fix_versions") or []
            fixed = ", ".join(str(v) for v in fix_versions) if isinstance(fix_versions, list) and fix_versions else None
            findings.append(
                {
                    "scanner": "pip-audit",
                    "category": "vulnerability",
                    "id": str(vuln.get("id", "UNKNOWN")),
                    "severity": "HIGH",
                    "title": str(vuln.get("description") or f"Vulnerable Python dependency {pkg}")[:180],
                    "location": f"{pkg}@{version}",
                    "fixed_version": fixed,
                }
            )
    return findings


def _parse_npm_audit_output(raw_output: str) -> list[dict[str, Any]]:
    data = _safe_parse_json(raw_output)
    if not isinstance(data, dict):
        return []
    findings: list[dict[str, Any]] = []
    vulns = data.get("vulnerabilities")
    if isinstance(vulns, dict):
        for pkg_name, entry in vulns.items():
            if not isinstance(entry, dict):
                continue
            severity = normalize_severity(entry.get("severity"))
            via_items = entry.get("via") or []
            title = f"Vulnerable npm package {pkg_name}"
            advisory_id = f"NPM-{pkg_name}"
            if isinstance(via_items, list):
                for via in via_items:
                    if isinstance(via, dict):
                        title = str(via.get("title") or title)[:180]
                        advisory_id = str(via.get("source") or via.get("url") or advisory_id)
                        break
            fix_avail = entry.get("fixAvailable")
            fixed: str | None = None
            if isinstance(fix_avail, dict) and fix_avail.get("version"):
                fixed = str(fix_avail["version"])
            elif fix_avail is True:
                fixed = "available"
            findings.append(
                {
                    "scanner": "npm-audit",
                    "category": "vulnerability",
                    "id": advisory_id,
                    "severity": severity,
                    "title": title,
                    "location": f"{pkg_name}@{entry.get('range', '*')}",
                    "fixed_version": fixed,
                }
            )
    return findings


def _parse_semgrep_output(raw_output: str) -> list[dict[str, Any]]:
    data = _safe_parse_json(raw_output)
    if not isinstance(data, dict):
        return []
    findings: list[dict[str, Any]] = []
    for item in data.get("results") or []:
        if not isinstance(item, dict):
            continue
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        start = item.get("start") if isinstance(item.get("start"), dict) else {}
        path_str = str(item.get("path", ""))
        line = start.get("line")
        loc = f"{path_str}:{line}" if line else path_str
        findings.append(
            {
                "scanner": "semgrep",
                "category": "sast",
                "id": str(item.get("check_id", "UNKNOWN")),
                "severity": normalize_severity(extra.get("severity")),
                "title": str(extra.get("message") or "Semgrep security finding")[:180],
                "location": loc,
                "fixed_version": None,
            }
        )
    return findings


def _build_scanner_command(
    scanner_name: str, binary_path: str, target: Path
) -> tuple[list[str] | None, Path | None, str | None]:
    """Build a static, shell-free argument vector for a supported scanner."""
    if scanner_name == "trivy":
        return (
            [
                binary_path,
                "fs",
                "--format",
                "json",
                "--scanners",
                "vuln,secret,misconfig",
                "--quiet",
                str(target),
            ],
            target,
            None,
        )
    if scanner_name == "pip-audit":
        req_file = target / "requirements.txt"
        pyproject_file = target / "pyproject.toml"
        if req_file.is_file():
            return (
                [binary_path, "--format", "json", "-r", str(req_file)],
                target,
                None,
            )
        if pyproject_file.is_file():
            return (
                [binary_path, "--format", "json", str(target)],
                target,
                None,
            )
        return None, None, "skipped_no_python_manifest"
    if scanner_name == "npm-audit":
        has_lockfile = (target / "package-lock.json").is_file() or (
            target / "npm-shrinkwrap.json"
        ).is_file()
        if not has_lockfile:
            return None, None, "skipped_no_npm_lockfile"
        return ([binary_path, "audit", "--json"], target, None)
    if scanner_name == "semgrep":
        return (
            [binary_path, "scan", "--config", "auto", "--json", "--quiet", str(target)],
            target,
            None,
        )
    return None, None, "unsupported_scanner"


def _parse_scanner_output(scanner_name: str, stdout: str) -> list[dict[str, Any]]:
    parsers = {
        "trivy": _parse_trivy_output,
        "pip-audit": _parse_pip_audit_output,
        "npm-audit": _parse_npm_audit_output,
        "semgrep": _parse_semgrep_output,
    }
    parser = parsers.get(scanner_name)
    return parser(stdout) if parser else []


def run_local_security_audit(
    target_path: str,
    scanners: list[str] | None = None,
    *,
    max_findings: int = 50,
    timeout_seconds: int = DEFAULT_SCANNER_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Detect and run local security scanners safely with shell=False and summarize findings."""
    try:
        resolved_target = validate_target_path(target_path)
    except (ValueError, PermissionError) as exc:
        return {"status": "error", "error": str(exc)}

    if scanners is not None:
        requested = [s.strip().lower() for s in scanners if isinstance(s, str) and s.strip()]
        invalid = [s for s in requested if s not in ALLOWED_SCANNERS]
        if invalid:
            return {
                "status": "error",
                "error": (
                    f"Unsupported scanner(s): {', '.join(invalid)}. "
                    f"Allowed values: {', '.join(ALLOWED_SCANNERS)}."
                ),
            }
        selected_scanners = list(dict.fromkeys(requested))
    else:
        selected_scanners = list(ALLOWED_SCANNERS)

    binary_lookup = {
        "trivy": "trivy",
        "pip-audit": "pip-audit",
        "npm-audit": "npm",
        "semgrep": "semgrep",
    }

    cap = max(1, min(max_findings, 200))
    timeout = max(5, min(timeout_seconds, 300))

    scanners_executed: list[str] = []
    scanners_missing: dict[str, str] = {}
    scanners_skipped: dict[str, str] = {}
    errors: dict[str, str] = {}
    all_findings: list[dict[str, Any]] = []

    for scanner_name in selected_scanners:
        binary = shutil.which(binary_lookup[scanner_name])
        if not binary:
            scanners_missing[scanner_name] = SCANNER_INSTALL_HINTS[scanner_name]
            continue

        cmd, cwd, skip_reason = _build_scanner_command(
            scanner_name, binary, resolved_target
        )
        if skip_reason or cmd is None:
            scanners_skipped[scanner_name] = skip_reason or "skipped"
            continue

        try:
            proc = subprocess.run(
                cmd,
                shell=False,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(cwd) if cwd else None,
                check=False,
            )
        except subprocess.TimeoutExpired:
            errors[scanner_name] = f"Timed out after {timeout}s."
            continue
        except OSError as exc:
            errors[scanner_name] = f"Failed to execute scanner: {exc}"
            continue

        scanners_executed.append(scanner_name)
        parsed = _parse_scanner_output(scanner_name, proc.stdout)
        all_findings.extend(parsed)

        if proc.returncode not in (0, 1) and not parsed:
            stderr_preview = (proc.stderr or "").strip()[:300]
            errors[scanner_name] = (
                f"Exited with code {proc.returncode}"
                + (f": {stderr_preview}" if stderr_preview else ".")
            )

    all_findings.sort(
        key=lambda f: (
            SEVERITY_ORDER.get(str(f.get("severity", "UNKNOWN")), 5),
            str(f.get("scanner", "")),
            str(f.get("id", "")),
        )
    )

    severity_counts: dict[str, int] = {
        "CRITICAL": 0,
        "HIGH": 0,
        "MEDIUM": 0,
        "LOW": 0,
        "INFO": 0,
        "UNKNOWN": 0,
    }
    for finding in all_findings:
        sev = str(finding.get("severity", "UNKNOWN"))
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    status = "ok"
    if not scanners_executed and not scanners_skipped:
        status = "no_scanners_installed"

    return {
        "status": status,
        "target_path": str(resolved_target),
        "scanners_executed": scanners_executed,
        "scanners_skipped": scanners_skipped,
        "scanners_missing": scanners_missing,
        "errors": errors,
        "total_findings": len(all_findings),
        "severity_counts": severity_counts,
        "truncated": len(all_findings) > cap,
        "findings": all_findings[:cap],
    }
