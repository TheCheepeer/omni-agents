"""Unit tests for the omni-agents AppSec MCP server modules."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from appsec_server.cwe_catalog import get_cwe_guidance, normalize_cwe_id
from appsec_server.osv_client import (
    lookup_osv_batch,
    lookup_osv_vulnerabilities,
    normalize_ecosystem,
)
from appsec_server.scanners import (
    run_local_security_audit,
    validate_target_path,
)
from appsec_server.server import mcp as appsec_mcp


class TestOsvClient(unittest.TestCase):
    def test_normalize_ecosystem_aliases(self) -> None:
        self.assertEqual(normalize_ecosystem("pypi"), "PyPI")
        self.assertEqual(normalize_ecosystem("Python"), "PyPI")
        self.assertEqual(normalize_ecosystem("npm"), "npm")
        self.assertEqual(normalize_ecosystem("golang"), "Go")
        self.assertEqual(normalize_ecosystem("cargo"), "crates.io")
        with self.assertRaises(ValueError):
            normalize_ecosystem("unknown-eco")

    def test_lookup_osv_vulnerabilities_summarizes_response(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            self.assertEqual(body["package"], {"name": "fastapi", "ecosystem": "PyPI"})
            self.assertEqual(body["version"], "0.100.0")
            return httpx.Response(
                200,
                json={
                    "vulns": [
                        {
                            "id": "GHSA-test-1234",
                            "aliases": ["CVE-2024-99999"],
                            "summary": "Example ReDoS vulnerability",
                            "database_specific": {"severity": "HIGH"},
                            "affected": [
                                {
                                    "ranges": [
                                        {
                                            "events": [
                                                {"introduced": "0"},
                                                {"fixed": "0.109.1"},
                                            ]
                                        }
                                    ]
                                }
                            ],
                            "references": [
                                {"type": "ADVISORY", "url": "https://osv.dev/GHSA-test-1234"}
                            ],
                            "modified": "2024-02-01T00:00:00Z",
                        }
                    ]
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = lookup_osv_vulnerabilities(
                "fastapi", "python", "0.100.0", client=client
            )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["total_vulnerabilities"], 1)
        vuln = result["vulnerabilities"][0]
        self.assertEqual(vuln["id"], "GHSA-test-1234")
        self.assertEqual(vuln["cve_ids"], ["CVE-2024-99999"])
        self.assertEqual(vuln["severity"], "HIGH")
        self.assertEqual(vuln["fixed_versions"], ["0.109.1"])
        self.assertEqual(vuln["reference_url"], "https://osv.dev/GHSA-test-1234")

    def test_lookup_osv_batch_returns_counts(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            self.assertEqual(len(body["queries"]), 2)
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"vulns": [{"id": "GHSA-aaaa"}]},
                        {},
                    ]
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = lookup_osv_batch(
                [
                    {"package_name": "lodash", "ecosystem": "npm", "version": "4.17.15"},
                    {"name": "httpx", "ecosystem": "PyPI", "version": "0.27.0"},
                ],
                client=client,
            )

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["queried_packages"], 2)
        self.assertEqual(result["vulnerable_packages"], 1)
        self.assertEqual(result["results"][0]["vulnerability_ids"], ["GHSA-aaaa"])
        self.assertEqual(result["results"][1]["vulnerability_count"], 0)


class TestCweCatalog(unittest.TestCase):
    def test_normalize_cwe_id(self) -> None:
        self.assertEqual(normalize_cwe_id("89"), ("CWE-89", 89))
        self.assertEqual(normalize_cwe_id("cwe-079"), ("CWE-79", 79))
        self.assertEqual(normalize_cwe_id("CWE-639"), ("CWE-639", 639))
        with self.assertRaises(ValueError):
            normalize_cwe_id("CWE-INVALID")

    def test_local_catalog_hit_is_offline(self) -> None:
        result = get_cwe_guidance("cwe-89", allow_remote=False)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["source"], "local_catalog")
        self.assertEqual(result["cwe_id"], "CWE-89")
        self.assertIn("SQL", result["name"])
        self.assertTrue(result["remediation"])

    def test_mitre_api_fallback_for_uncataloged_cwe(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertIn("/weakness/611", str(request.url))
            return httpx.Response(
                200,
                json={
                    "Weaknesses": [
                        {
                            "ID": "611",
                            "Name": "Improper Restriction of XML External Entity Reference",
                            "Description": "Processes XML with external entities enabled.",
                            "CommonConsequences": [
                                {"Impact": ["Read Files or Directories", "DoS"]}
                            ],
                            "PotentialMitigations": [
                                {"Description": "Disable DTD and external entities in XML parsers."}
                            ],
                        }
                    ]
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = get_cwe_guidance("CWE-611", allow_remote=True, client=client)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["source"], "mitre_api")
        self.assertEqual(result["cwe_id"], "CWE-611")
        self.assertIn("XML", result["name"])


class TestScanners(unittest.TestCase):
    def test_validate_target_path_enforces_directory_and_allowed_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            workspace = root / "project"
            workspace.mkdir()
            outside = root / "outside"
            outside.mkdir()
            sample_file = workspace / "file.txt"
            sample_file.write_text("hello", encoding="utf-8")

            with self.assertRaises(ValueError):
                validate_target_path(str(sample_file))

            with patch.dict(os.environ, {"APPSEC_ALLOWED_ROOTS": str(workspace)}):
                self.assertEqual(validate_target_path(str(workspace)), workspace)
                with self.assertRaises(PermissionError):
                    validate_target_path(str(outside))

    def test_run_local_security_audit_uses_shell_false_and_normalizes_findings(self) -> None:
        trivy_payload = json.dumps(
            {
                "Results": [
                    {
                        "Target": "requirements.txt",
                        "Vulnerabilities": [
                            {
                                "VulnerabilityID": "CVE-2024-0001",
                                "PkgName": "requests",
                                "InstalledVersion": "2.25.0",
                                "FixedVersion": "2.32.2",
                                "Severity": "CRITICAL",
                                "Title": "Critical vulnerability in requests",
                            }
                        ],
                    }
                ]
            }
        )
        semgrep_payload = json.dumps(
            {
                "results": [
                    {
                        "check_id": "python.lang.security.audit.subprocess-shell-true",
                        "path": "app/runner.py",
                        "start": {"line": 42},
                        "extra": {
                            "severity": "ERROR",
                            "message": "Avoid shell=True in subprocess calls.",
                        },
                    }
                ]
            }
        )

        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)

            def fake_which(binary: str) -> str | None:
                if binary in ("trivy", "semgrep"):
                    return f"/usr/bin/{binary}"
                return None

            def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                self.assertIs(kwargs.get("shell"), False)
                if "trivy" in cmd[0]:
                    return subprocess.CompletedProcess(cmd, 0, trivy_payload, "")
                return subprocess.CompletedProcess(cmd, 0, semgrep_payload, "")

            with (
                patch("appsec_server.scanners.shutil.which", side_effect=fake_which),
                patch("appsec_server.scanners.subprocess.run", side_effect=fake_run),
            ):
                result = run_local_security_audit(str(workspace))

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["scanners_executed"], ["trivy", "semgrep"])
        self.assertIn("pip-audit", result["scanners_missing"])
        self.assertIn("npm-audit", result["scanners_missing"])
        self.assertEqual(result["total_findings"], 2)
        self.assertEqual(result["severity_counts"]["CRITICAL"], 1)
        self.assertEqual(result["severity_counts"]["HIGH"], 1)
        self.assertEqual(result["findings"][0]["severity"], "CRITICAL")
        self.assertEqual(result["findings"][1]["location"], "app/runner.py:42")

    def test_run_local_security_audit_rejects_unknown_scanner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run_local_security_audit(tmp, scanners=["rm -rf /"])
        self.assertEqual(result["status"], "error")
        self.assertIn("Unsupported scanner", result["error"])


class TestMcpServerRegistration(unittest.TestCase):
    def test_expected_tools_are_registered(self) -> None:
        tools = appsec_mcp._tool_manager.list_tools()
        tool_names = {tool.name for tool in tools}
        self.assertEqual(
            tool_names,
            {
                "lookup_osv_vulnerabilities",
                "lookup_osv_batch",
                "get_cwe_guidance",
                "run_local_security_audit",
            },
        )
        for tool in tools:
            self.assertTrue(tool.description)


if __name__ == "__main__":
    unittest.main()
