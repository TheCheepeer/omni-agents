# AppSec MCP Server (`appsec-server`)

Standalone Python Model Context Protocol (MCP) server built with the official Python MCP SDK (`MCPServer` / `FastMCP` compatible across `mcp` 1.x and 2.x) for the `omni-agents` ecosystem. It gives AI coding agents deterministic application security capabilities so they verify CVEs, CWE guidance, and local scanner findings instead of guessing.

## Available Tools

| Tool | Purpose | Network Required |
| --- | --- | --- |
| `lookup_osv_vulnerabilities(package_name, ecosystem, version=None)` | Queries the free Google OSV REST API (`https://api.osv.dev/v1/query`) for real CVEs, GHSAs, severities, and fixed versions across `PyPI`, `npm`, `Go`, `crates.io`, `Maven`, `NuGet`, `Packagist`, and `RubyGems`. | Yes |
| `lookup_osv_batch(packages)` | Batch-queries up to 100 dependencies in a single call to `https://api.osv.dev/v1/querybatch`. | Yes |
| `get_cwe_guidance(cwe_id)` | Returns structured description, OWASP mapping, impact, remediation, and verification steps for a CWE. Offline-first for critical CWEs with automatic fallback to the MITRE CWE REST API. | Optional (fallback only) |
| `run_local_security_audit(target_path, scanners=None, max_findings=50)` | Safely detects and executes installed local scanners (`trivy`, `pip-audit`, `npm-audit`, `semgrep`) using `subprocess.run(..., shell=False)` and returns a normalized, severity-sorted summary. | Depends on scanner |

## Security Controls Built Into This Server

- **Isolated dependencies:** Declared in `mcp/appsec-server/pyproject.toml` so the core `omni-agents` CLI stays minimal.
- **No shell execution:** Every scanner runs via static argument lists with `shell=False` and an explicit timeout (120s default).
- **Path validation:** `target_path` is canonicalized via `Path.resolve(strict=True)`, must be an existing directory, and refuses filesystem roots (`/` or `C:\`).
- **Workspace scoping (`APPSEC_ALLOWED_ROOTS`):** Set `APPSEC_ALLOWED_ROOTS` to a `PATH`-separated list of allowed parent directories (`;` on Windows, `:` on Linux/macOS) to confine local audits to approved workspaces.
- **Honest missing-scanner reporting:** Missing or skipped scanners are returned explicitly in `scanners_missing` and `scanners_skipped` so agents never misreport an unscanned repository as clean.

## Running Locally

Using `uv` (recommended, zero global pollution):

```bash
uv run --directory mcp/appsec-server appsec-mcp
```

Or install into a dedicated virtual environment:

```bash
cd mcp/appsec-server
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -e .
appsec-mcp
```

## Client Registration

> **Note on `omni-agents` CLI configuration:** The root `config.example.json` configures only the `omni-agents` CLI itself (language, repository URL, update checks) and does not register MCP servers. Register `appsec-server` directly in your AI coding assistant's native MCP configuration file.

Replace `/absolute/path/to/omni-agents/mcp/appsec-server` with the actual absolute path on your machine.

### Google Antigravity

Add to your Antigravity MCP configuration (`mcp_config.json`):

```json
{
  "mcpServers": {
    "appsec-server": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/absolute/path/to/omni-agents/mcp/appsec-server",
        "appsec-mcp"
      ],
      "env": {
        "APPSEC_ALLOWED_ROOTS": "/absolute/path/to/your/workspaces"
      }
    }
  }
}
```

### OpenCode

Add to `opencode.json` in your workspace or user configuration:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "appsec-server": {
      "type": "local",
      "command": [
        "uv",
        "run",
        "--directory",
        "/absolute/path/to/omni-agents/mcp/appsec-server",
        "appsec-mcp"
      ],
      "environment": {
        "APPSEC_ALLOWED_ROOTS": "/absolute/path/to/your/workspaces"
      },
      "enabled": true
    }
  }
}
```

### Claude Code

Register via the Claude Code CLI or `.mcp.json`:

```json
{
  "mcpServers": {
    "appsec-server": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/absolute/path/to/omni-agents/mcp/appsec-server",
        "appsec-mcp"
      ],
      "env": {
        "APPSEC_ALLOWED_ROOTS": "/absolute/path/to/your/workspaces"
      }
    }
  }
}
```

### Cursor IDE

Add to `.cursor/mcp.json` (workspace) or `~/.cursor/mcp.json` (global):

```json
{
  "mcpServers": {
    "appsec-server": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "/absolute/path/to/omni-agents/mcp/appsec-server",
        "appsec-mcp"
      ],
      "env": {
        "APPSEC_ALLOWED_ROOTS": "/absolute/path/to/your/workspaces"
      }
    }
  }
}
```

## Optional Local Scanners

`run_local_security_audit` automatically detects whichever of these scanners are installed in `PATH`:

- **Trivy** (SCA, secrets, Dockerfile/IaC misconfigurations): https://trivy.dev/
- **pip-audit** (Python dependency vulnerabilities): `uv tool install pip-audit`
- **npm audit** (Node.js lockfile vulnerabilities): bundled with Node.js/npm
- **Semgrep** (multi-language SAST): `uv tool install semgrep`
