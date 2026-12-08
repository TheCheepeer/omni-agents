"""Unit tests for native MCP server discovery, multi-target sync, cleanup, and remote install."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from omni_agents.cli import build_parser
from omni_agents.commands.sync_cmd import sync_workspace_cli
from omni_agents.core.linker import apply_workspace_to_targets
from omni_agents.core.mcp_sync import clean_target_mcps, sync_target_mcps
from omni_agents.core.scanner import scan_component_sources
from omni_agents.remote_sync import fetch_remote_tree, install_remote_component
from omni_agents.targets import get_target, load_workspace_state


class TestMcpDiscoveryAndSync(unittest.TestCase):
    def test_scanner_discovers_appsec_server_and_custom_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            custom_mcp = docs_dir / "custom" / "mcp" / "appsec-server"
            custom_mcp.mkdir(parents=True)
            (custom_mcp / "omni-mcp.json").write_text(
                json.dumps(
                    {
                        "id": "appsec-server",
                        "name": "Custom AppSec",
                        "description": "Custom override",
                        "command": "python",
                        "args": ["-m", "appsec_server"],
                    }
                ),
                encoding="utf-8",
            )

            sources = scan_component_sources(REPO_ROOT, documents_dir=docs_dir)
            repo_ids = [m["id"] for m in sources["repo"]["mcps"]]
            self.assertIn("appsec-server", repo_ids)

            merged = {m["id"]: m for m in sources["merged"]["mcps"]}
            self.assertEqual(merged["appsec-server"]["description"], "Custom override")

    def test_sync_all_target_schemas_and_preserve_user_entries(self) -> None:
        sources = scan_component_sources(REPO_ROOT)
        scanned = sources["merged"]
        appsec = next(m for m in scanned["mcps"] if m["id"] == "appsec-server")

        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "my-project"
            workspace.mkdir()

            # Pre-seed user MCP entries in Kiro and OpenCode
            kiro_mcp = workspace / ".kiro" / "settings" / "mcp.json"
            kiro_mcp.parent.mkdir(parents=True)
            kiro_mcp.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "user-db": {"command": "npx", "args": ["-y", "db-mcp"]}
                        }
                    }
                ),
                encoding="utf-8",
            )
            opencode_cfg = workspace / "opencode.json"
            opencode_cfg.write_text(
                json.dumps(
                    {
                        "theme": "dark",
                        "mcp": {
                            "user-remote": {"type": "remote", "url": "https://mcp.example"}
                        },
                    }
                ),
                encoding="utf-8",
            )

            for tid in ("kiro", "cursor", "claude", "opencode", "copilot", "antigravity"):
                ok = sync_target_mcps(
                    target_id=tid,
                    target_path=workspace,
                    active_mcps=[appsec],
                    previously_managed_ids=[],
                )
                self.assertTrue(ok)

            # 1. Kiro preserves user-db and resolves placeholders
            kiro_data = json.loads(kiro_mcp.read_text(encoding="utf-8"))
            self.assertIn("user-db", kiro_data["mcpServers"])
            kiro_appsec = kiro_data["mcpServers"]["appsec-server"]
            self.assertEqual(kiro_appsec["command"], "uv")
            self.assertEqual(
                kiro_appsec["env"]["APPSEC_ALLOWED_ROOTS"],
                workspace.resolve().as_posix(),
            )
            self.assertNotIn("{server_dir}", " ".join(kiro_appsec["args"]))

            # 2. Cursor, Claude, Antigravity
            cursor_data = json.loads((workspace / ".cursor" / "mcp.json").read_text(encoding="utf-8"))
            self.assertIn("appsec-server", cursor_data["mcpServers"])
            claude_data = json.loads((workspace / ".mcp.json").read_text(encoding="utf-8"))
            self.assertIn("appsec-server", claude_data["mcpServers"])
            ag_data = json.loads((workspace / ".agents" / "mcp.json").read_text(encoding="utf-8"))
            self.assertIn("appsec-server", ag_data["mcpServers"])

            # 3. OpenCode native schema + preserved theme & user-remote
            oc_data = json.loads(opencode_cfg.read_text(encoding="utf-8"))
            self.assertEqual(oc_data["theme"], "dark")
            self.assertIn("user-remote", oc_data["mcp"])
            oc_appsec = oc_data["mcp"]["appsec-server"]
            self.assertEqual(oc_appsec["type"], "local")
            self.assertEqual(oc_appsec["command"][0], "uv")
            self.assertTrue(oc_appsec["enabled"])
            self.assertEqual(
                oc_appsec["environment"]["APPSEC_ALLOWED_ROOTS"],
                workspace.resolve().as_posix(),
            )

            # 4. Copilot (VS Code) native schema
            vscode_data = json.loads((workspace / ".vscode" / "mcp.json").read_text(encoding="utf-8"))
            vs_appsec = vscode_data["servers"]["appsec-server"]
            self.assertEqual(vs_appsec["type"], "stdio")
            self.assertEqual(vs_appsec["command"], "uv")

            # 5. Clean removes only omni-managed MCPs and preserves user entries
            clean_target_mcps("kiro", workspace, ["appsec-server"])
            kiro_after = json.loads(kiro_mcp.read_text(encoding="utf-8"))
            self.assertNotIn("appsec-server", kiro_after["mcpServers"])
            self.assertIn("user-db", kiro_after["mcpServers"])

            clean_target_mcps("claude", workspace, ["appsec-server"])
            self.assertFalse((workspace / ".mcp.json").exists())

    def test_cli_sync_and_clean_for_kiro_with_mcps(self) -> None:
        parser = build_parser()
        args = parser.parse_args([".", "--tools", "kiro", "--mcps", "appsec-server", "--sync"])
        self.assertEqual(args.mcps, "appsec-server")
        args_list = parser.parse_args(["--list-mcps"])
        self.assertTrue(args_list.list_mcps)

        sources = scan_component_sources(REPO_ROOT)
        scanned = sources["merged"]

        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "kiro-proj"
            workspace.mkdir()

            sync_workspace_cli(
                target_path=workspace,
                target_tool="kiro",
                agents_arg="security-auditor",
                rule_profile_arg="none",
                skills_arg="global/appsec-guardrails",
                assume_yes=True,
                scanned=scanned,
                repo_root=REPO_ROOT,
                current_lang="en",
                mcps_arg="appsec-server",
            )

            kiro_mcp = workspace / ".kiro" / "settings" / "mcp.json"
            self.assertTrue(kiro_mcp.is_file())
            state = load_workspace_state(workspace)
            self.assertEqual(state["selected_mcps"], ["appsec-server"])
            self.assertEqual(state["managed_mcps"], ["appsec-server"])

            # Re-applying without selected_mcp_ids preserves existing selected_mcps
            apply_workspace_to_targets(
                target_path=workspace,
                repo_root=REPO_ROOT,
                scanned=scanned,
                active_target_ids=["kiro"],
                selected_agent_ids=["security-auditor.md"],
                selected_rule_ids=[],
                selected_skills_dict={"global": ["appsec-guardrails"]},
                lang="en",
            )
            self.assertTrue(kiro_mcp.is_file())

            # Cleaning Kiro removes .kiro/settings/mcp.json when no user MCPs exist
            kiro = get_target("kiro")
            assert kiro is not None
            kiro.clean_workspace(workspace, lang="en")
            self.assertFalse(kiro_mcp.exists())

    def test_remote_tree_and_install_mcp_package(self) -> None:
        fake_tree_payload = json.dumps(
            {
                "tree": [
                    {
                        "path": "mcp/appsec-server/omni-mcp.json",
                        "sha": "sha1",
                        "type": "blob",
                    },
                    {
                        "path": "mcp/appsec-server/pyproject.toml",
                        "sha": "sha2",
                        "type": "blob",
                    },
                    {
                        "path": "mcp/appsec-server/src/appsec_server/server.py",
                        "sha": "sha3",
                        "type": "blob",
                    },
                    {
                        "path": "mcp/appsec-server/tests/test_appsec_server.py",
                        "sha": "sha4",
                        "type": "blob",
                    },
                ]
            }
        ).encode("utf-8")

        def fake_request(url: str, timeout: float = 2.0) -> bytes | None:
            if "/git/trees/" in url:
                return fake_tree_payload
            if url.endswith("omni-mcp.json"):
                return b'{"id": "appsec-server", "command": "uv", "args": ["run"]}'
            return b"# content\n"

        with tempfile.TemporaryDirectory() as tmp:
            ext_dir = Path(tmp) / "ext"
            with patch("omni_agents.remote_sync._make_request", side_effect=fake_request):
                tree = fetch_remote_tree({})
                assert tree is not None
                self.assertEqual([m["id"] for m in tree["mcps"]], ["appsec-server"])

                ok = install_remote_component("mcp", "appsec-server", {}, ext_dir, tree_data=tree)
                self.assertTrue(ok)

            self.assertTrue((ext_dir / "mcp" / "appsec-server" / "omni-mcp.json").is_file())
            self.assertTrue((ext_dir / "mcp" / "appsec-server" / "pyproject.toml").is_file())
            self.assertTrue(
                (ext_dir / "mcp" / "appsec-server" / "src" / "appsec_server" / "server.py").is_file()
            )
            # Test files should be skipped during runtime download
            self.assertFalse(
                (ext_dir / "mcp" / "appsec-server" / "tests" / "test_appsec_server.py").exists()
            )


if __name__ == "__main__":
    unittest.main()
