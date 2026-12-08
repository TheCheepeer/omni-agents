"""FastMCP server exposing deterministic AppSec tools for AI coding agents."""

from __future__ import annotations

from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # pragma: no cover - compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP

from appsec_server.cwe_catalog import get_cwe_guidance as _get_cwe_guidance
from appsec_server.osv_client import (
    lookup_osv_batch as _lookup_osv_batch,
    lookup_osv_vulnerabilities as _lookup_osv_vulnerabilities,
)
from appsec_server.scanners import (
    run_local_security_audit as _run_local_security_audit,
)

mcp = FastMCP("appsec-server")


@mcp.tool()
def lookup_osv_vulnerabilities(
    package_name: str,
    ecosystem: str,
    version: str | None = None,
) -> dict[str, Any]:
    """Query the Google OSV REST API for known CVEs and security advisories.

    Args:
        package_name: Package identifier (for example, 'fastapi', 'lodash', 'serde').
        ecosystem: Package ecosystem ('PyPI', 'npm', 'Go', 'crates.io', 'Maven', 'NuGet', 'Packagist', 'RubyGems').
        version: Optional exact package version to filter matching vulnerabilities.
    """
    return _lookup_osv_vulnerabilities(
        package_name=package_name,
        ecosystem=ecosystem,
        version=version,
    )


@mcp.tool()
def lookup_osv_batch(packages: list[dict[str, str]]) -> dict[str, Any]:
    """Batch-query Google OSV for up to 100 dependencies in a single request.

    Args:
        packages: List of objects containing 'package_name' (or 'name'), 'ecosystem', and optional 'version'.
    """
    return _lookup_osv_batch(packages=packages)


@mcp.tool()
def get_cwe_guidance(cwe_id: str) -> dict[str, Any]:
    """Return structured weakness description, impact, OWASP mapping, and remediation for a CWE.

    Uses an offline-first core catalog for critical CWEs and falls back to the official MITRE CWE API.

    Args:
        cwe_id: CWE identifier such as 'CWE-89', 'cwe-639', or '79'.
    """
    return _get_cwe_guidance(cwe_id=cwe_id)


@mcp.tool()
def run_local_security_audit(
    target_path: str,
    scanners: list[str] | None = None,
    max_findings: int = 50,
) -> dict[str, Any]:
    """Detect and execute installed local security scanners safely (shell=False) on a workspace.

    Supported scanners: 'trivy', 'pip-audit', 'npm-audit', 'semgrep'.

    Args:
        target_path: Path to the project directory to audit.
        scanners: Optional allowlisted subset of scanners to run. Runs all installed scanners if omitted.
        max_findings: Maximum number of normalized findings returned (1 to 200, default 50).
    """
    return _run_local_security_audit(
        target_path=target_path,
        scanners=scanners,
        max_findings=max_findings,
    )


def main() -> None:
    """Start the FastMCP AppSec server over stdio transport."""
    mcp.run()


if __name__ == "__main__":
    main()
