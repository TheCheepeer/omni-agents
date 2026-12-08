"""Client for querying vulnerability advisories from the Google OSV REST API."""

from __future__ import annotations

from typing import Any

import httpx

OSV_QUERY_URL = "https://api.osv.dev/v1/query"
OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_PACKAGE_NAME_LEN = 200
MAX_VULNS_RETURNED = 25
MAX_BATCH_SIZE = 100

ECOSYSTEM_ALIASES: dict[str, str] = {
    "pypi": "PyPI",
    "python": "PyPI",
    "pip": "PyPI",
    "npm": "npm",
    "node": "npm",
    "javascript": "npm",
    "typescript": "npm",
    "go": "Go",
    "golang": "Go",
    "crates.io": "crates.io",
    "crates": "crates.io",
    "cargo": "crates.io",
    "rust": "crates.io",
    "maven": "Maven",
    "java": "Maven",
    "nuget": "NuGet",
    "dotnet": "NuGet",
    "packagist": "Packagist",
    "composer": "Packagist",
    "php": "Packagist",
    "rubygems": "RubyGems",
    "ruby": "RubyGems",
}

SUPPORTED_ECOSYSTEMS = sorted(set(ECOSYSTEM_ALIASES.values()))


def normalize_ecosystem(ecosystem: str) -> str:
    """Normalize an ecosystem name to the canonical value expected by Google OSV."""
    cleaned = ecosystem.strip().lower()
    if cleaned not in ECOSYSTEM_ALIASES:
        supported = ", ".join(SUPPORTED_ECOSYSTEMS)
        raise ValueError(
            f"Unsupported ecosystem '{ecosystem}'. Supported values: {supported}."
        )
    return ECOSYSTEM_ALIASES[cleaned]


def _extract_fixed_versions(vuln: dict[str, Any]) -> list[str]:
    """Collect sorted unique fixed versions from OSV affected range events."""
    fixed: set[str] = set()
    for affected in vuln.get("affected", []):
        if not isinstance(affected, dict):
            continue
        for rng in affected.get("ranges", []):
            if not isinstance(rng, dict):
                continue
            for event in rng.get("events", []):
                if isinstance(event, dict) and isinstance(event.get("fixed"), str):
                    fixed.add(event["fixed"])
    return sorted(fixed)


def _extract_severity(vuln: dict[str, Any]) -> str:
    """Extract a readable severity rating or CVSS vector from an OSV record."""
    db_specific = vuln.get("database_specific")
    if isinstance(db_specific, dict):
        sev = db_specific.get("severity")
        if isinstance(sev, str) and sev.strip():
            return sev.strip().upper()
    severities = vuln.get("severity", [])
    if isinstance(severities, list):
        for entry in severities:
            if isinstance(entry, dict) and entry.get("score"):
                sev_type = entry.get("type", "CVSS")
                return f"{sev_type}: {entry['score']}"
    return "UNKNOWN"


def _extract_reference_url(vuln: dict[str, Any]) -> str | None:
    """Return the most relevant advisory reference URL if present."""
    refs = vuln.get("references", [])
    if not isinstance(refs, list):
        return None
    for ref_type in ("ADVISORY", "WEB", "FIX"):
        for ref in refs:
            if isinstance(ref, dict) and ref.get("type") == ref_type and ref.get("url"):
                return str(ref["url"])
    for ref in refs:
        if isinstance(ref, dict) and ref.get("url"):
            return str(ref["url"])
    return None


def summarize_osv_vulnerability(vuln: dict[str, Any]) -> dict[str, Any]:
    """Reduce a raw OSV vulnerability payload into a compact, agent-friendly summary."""
    summary_text = vuln.get("summary") or vuln.get("details") or ""
    if isinstance(summary_text, str) and len(summary_text) > 240:
        summary_text = summary_text[:237].rstrip() + "..."
    aliases = vuln.get("aliases", [])
    cve_ids = [a for a in aliases if isinstance(a, str) and a.startswith("CVE-")]
    return {
        "id": vuln.get("id", "UNKNOWN"),
        "cve_ids": cve_ids,
        "aliases": [a for a in aliases if isinstance(a, str)],
        "severity": _extract_severity(vuln),
        "summary": summary_text,
        "fixed_versions": _extract_fixed_versions(vuln),
        "reference_url": _extract_reference_url(vuln),
        "modified": vuln.get("modified"),
    }


def lookup_osv_vulnerabilities(
    package_name: str,
    ecosystem: str,
    version: str | None = None,
    *,
    max_results: int = MAX_VULNS_RETURNED,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Query Google OSV for vulnerabilities affecting a package and optional version."""
    cleaned_name = package_name.strip()
    if not cleaned_name or len(cleaned_name) > MAX_PACKAGE_NAME_LEN:
        return {
            "status": "error",
            "error": "package_name must be a non-empty string up to 200 characters.",
        }

    try:
        canonical_ecosystem = normalize_ecosystem(ecosystem)
    except ValueError as exc:
        return {"status": "error", "error": str(exc)}

    payload: dict[str, Any] = {
        "package": {"name": cleaned_name, "ecosystem": canonical_ecosystem}
    }
    cleaned_version = version.strip() if isinstance(version, str) and version.strip() else None
    if cleaned_version:
        payload["version"] = cleaned_version

    cap = max(1, min(max_results, 100))

    try:
        if client is not None:
            response = client.post(OSV_QUERY_URL, json=payload, timeout=timeout)
        else:
            with httpx.Client(timeout=timeout) as session:
                response = session.post(OSV_QUERY_URL, json=payload)
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError as exc:
        return {
            "status": "error",
            "package": cleaned_name,
            "ecosystem": canonical_ecosystem,
            "version": cleaned_version,
            "error": f"Failed to query Google OSV API: {exc}",
        }
    except ValueError as exc:
        return {
            "status": "error",
            "package": cleaned_name,
            "ecosystem": canonical_ecosystem,
            "version": cleaned_version,
            "error": f"Invalid JSON response from Google OSV API: {exc}",
        }

    raw_vulns = data.get("vulns", []) if isinstance(data, dict) else []
    if not isinstance(raw_vulns, list):
        raw_vulns = []

    summaries = [
        summarize_osv_vulnerability(v) for v in raw_vulns[:cap] if isinstance(v, dict)
    ]

    return {
        "status": "ok",
        "package": cleaned_name,
        "ecosystem": canonical_ecosystem,
        "version": cleaned_version,
        "total_vulnerabilities": len(raw_vulns),
        "truncated": len(raw_vulns) > cap,
        "vulnerabilities": summaries,
    }


def lookup_osv_batch(
    packages: list[dict[str, str]],
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Batch-query Google OSV for up to 100 packages in a single HTTP request."""
    if not packages:
        return {"status": "error", "error": "packages list must not be empty."}
    if len(packages) > MAX_BATCH_SIZE:
        return {
            "status": "error",
            "error": f"Batch size exceeds limit of {MAX_BATCH_SIZE} packages.",
        }

    queries: list[dict[str, Any]] = []
    normalized_inputs: list[dict[str, str | None]] = []

    for index, item in enumerate(packages):
        if not isinstance(item, dict):
            return {
                "status": "error",
                "error": f"Item at index {index} must be a mapping with name and ecosystem.",
            }
        raw_name = str(item.get("package_name") or item.get("name") or "").strip()
        raw_eco = str(item.get("ecosystem") or "").strip()
        raw_ver = item.get("version")
        cleaned_ver = str(raw_ver).strip() if raw_ver is not None and str(raw_ver).strip() else None

        if not raw_name or len(raw_name) > MAX_PACKAGE_NAME_LEN:
            return {
                "status": "error",
                "error": f"Invalid package name at index {index}.",
            }
        try:
            canonical_eco = normalize_ecosystem(raw_eco)
        except ValueError as exc:
            return {"status": "error", "error": f"Item {index}: {exc}"}

        query: dict[str, Any] = {"package": {"name": raw_name, "ecosystem": canonical_eco}}
        if cleaned_ver:
            query["version"] = cleaned_ver
        queries.append(query)
        normalized_inputs.append(
            {"package": raw_name, "ecosystem": canonical_eco, "version": cleaned_ver}
        )

    try:
        if client is not None:
            response = client.post(
                OSV_BATCH_URL, json={"queries": queries}, timeout=timeout
            )
        else:
            with httpx.Client(timeout=timeout) as session:
                response = session.post(OSV_BATCH_URL, json={"queries": queries})
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPError as exc:
        return {
            "status": "error",
            "error": f"Failed to batch-query Google OSV API: {exc}",
        }
    except ValueError as exc:
        return {
            "status": "error",
            "error": f"Invalid JSON response from Google OSV batch API: {exc}",
        }

    raw_results = data.get("results", []) if isinstance(data, dict) else []
    results: list[dict[str, Any]] = []
    vulnerable_packages = 0

    for pkg_meta, raw_entry in zip(normalized_inputs, raw_results):
        vulns = raw_entry.get("vulns", []) if isinstance(raw_entry, dict) else []
        vuln_ids = [
            str(v.get("id")) for v in vulns if isinstance(v, dict) and v.get("id")
        ]
        if vuln_ids:
            vulnerable_packages += 1
        results.append(
            {
                **pkg_meta,
                "vulnerability_count": len(vuln_ids),
                "vulnerability_ids": vuln_ids[:MAX_VULNS_RETURNED],
                "truncated": len(vuln_ids) > MAX_VULNS_RETURNED,
            }
        )

    return {
        "status": "ok",
        "queried_packages": len(normalized_inputs),
        "vulnerable_packages": vulnerable_packages,
        "results": results,
    }
