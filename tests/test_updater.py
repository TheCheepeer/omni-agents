"""Unit tests for omni_agents.updater and interactive startup upgrade/relaunch flow."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from omni_agents import cli, updater


class TestUpdaterCommands(unittest.TestCase):
    def test_build_upgrade_command_detects_uv_tool_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / "uv-receipt.toml").write_text("[tool]\n", encoding="utf-8")
            with (
                patch.object(updater.sys, "prefix", str(prefix)),
                patch("omni_agents.updater.shutil.which", return_value="/usr/bin/uv"),
            ):
                with patch.object(updater.sys, "platform", "win32"):
                    win_cmd, _ = updater._build_upgrade_command("pypi")
                    self.assertEqual(win_cmd[:4], ["uv", "pip", "install", "--python"])

                with patch.object(updater.sys, "platform", "linux"):
                    posix_cmd, _ = updater._build_upgrade_command("pypi")
                    self.assertEqual(
                        posix_cmd[:4], ["uv", "tool", "upgrade", "omni-agents-cli"]
                    )

    def test_build_upgrade_command_detects_pipx_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / "pipx_metadata.json").write_text("{}", encoding="utf-8")
            with (
                patch.object(updater.sys, "prefix", str(prefix)),
                patch(
                    "omni_agents.updater.shutil.which",
                    side_effect=lambda name: "/usr/bin/pipx" if name == "pipx" else None,
                ),
            ):
                cmd, _ = updater._build_upgrade_command("pypi")
                self.assertEqual(cmd, ["pipx", "upgrade", "omni-agents-cli"])

    def test_build_upgrade_command_git_uses_ff_only(self) -> None:
        cmd, _ = updater._build_upgrade_command("git")
        self.assertEqual(cmd, ["git", "pull", "--ff-only"])


class TestGitUpdateDetection(unittest.TestCase):
    def test_unpushed_local_commits_do_not_trigger_update(self) -> None:
        responses = [
            subprocess.CompletedProcess(["git"], 0, "main\n", ""),
            subprocess.CompletedProcess(["git"], 0, "bbbbbbb1111111\n", ""),
            subprocess.CompletedProcess(
                ["git"], 0, "aaaaaaa0000000\trefs/heads/main\n", ""
            ),
            subprocess.CompletedProcess(["git"], 0, "", ""),  # remote is ancestor of HEAD
        ]
        with patch("omni_agents.updater.subprocess.run", side_effect=responses):
            res = updater.check_for_updates(is_dev=True, repo_root=REPO_ROOT)
        self.assertIsNone(res)

    def test_behind_remote_triggers_git_update(self) -> None:
        responses = [
            subprocess.CompletedProcess(["git"], 0, "main\n", ""),
            subprocess.CompletedProcess(["git"], 0, "aaaaaaa0000000\n", ""),
            subprocess.CompletedProcess(
                ["git"], 0, "bbbbbbb1111111\trefs/heads/main\n", ""
            ),
            subprocess.CompletedProcess(["git"], 1, "", ""),  # remote is NOT ancestor
        ]
        with patch("omni_agents.updater.subprocess.run", side_effect=responses):
            res = updater.check_for_updates(is_dev=True, repo_root=REPO_ROOT)
        self.assertIsNotNone(res)
        self.assertEqual(res["type"], "git")
        self.assertEqual(res["current_version"], "aaaaaaa")
        self.assertEqual(res["new_version"], "bbbbbbb")


class TestRelaunchAndCliFlow(unittest.TestCase):
    def test_relaunch_cli_preserves_args_and_prevents_loop_windows(self) -> None:
        captured: list[list[str]] = []

        def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            captured.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)

        with (
            patch.object(updater.sys, "platform", "win32"),
            patch("omni_agents.updater.subprocess.run", side_effect=fake_run),
        ):
            rc = updater.relaunch_cli(["/path/to/proj", "--lang", "pt", "--update"])

        self.assertEqual(rc, 0)
        self.assertEqual(len(captured), 1)
        self.assertEqual(
            captured[0][1:],
            ["-m", "omni_agents", "/path/to/proj", "--lang", "pt", "--no-update-check"],
        )

    def test_relaunch_cli_preserves_args_and_prevents_loop_posix(self) -> None:
        captured: list[tuple[str, list[str]]] = []

        def fake_execv(executable: str, args: list[str]) -> None:
            captured.append((executable, args))

        with (
            patch.object(updater.sys, "platform", "linux"),
            patch("omni_agents.updater.os.execv", side_effect=fake_execv),
        ):
            rc = updater.relaunch_cli(["/path/to/proj", "--no-update-check"])

        self.assertEqual(rc, 0)
        self.assertEqual(len(captured), 1)
        self.assertEqual(
            captured[0][1][1:],
            ["-m", "omni_agents", "/path/to/proj", "--no-update-check"],
        )

    def test_cli_accepting_upgrade_relaunches_without_entering_old_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            docs_dir.mkdir()
            with (
                patch("omni_agents.cli.ensure_omni_documents_structure", return_value=(docs_dir, False)),
                patch("omni_agents.cli.load_app_config", return_value={"language": "en", "check_updates_on_launch": True}),
                patch("omni_agents.cli.cleanup_legacy_global_environment"),
                patch("omni_agents.cli.check_for_updates", return_value={"type": "pypi", "current_version": "1.0.7", "new_version": "1.0.8"}),
                patch("omni_agents.updater.execute_upgrade", return_value=True) as mock_upgrade,
                patch("omni_agents.cli.relaunch_cli", return_value=0) as mock_relaunch,
                patch("omni_agents.cli.run_interactive_loop") as mock_loop,
                patch("builtins.input", return_value="y"),
            ):
                rc = cli.main([])

        self.assertEqual(rc, 0)
        mock_upgrade.assert_called_once()
        mock_relaunch.assert_called_once_with([])
        mock_loop.assert_not_called()

    def test_cli_declining_upgrade_opens_interactive_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            docs_dir.mkdir()
            with (
                patch("omni_agents.cli.ensure_omni_documents_structure", return_value=(docs_dir, False)),
                patch("omni_agents.cli.load_app_config", return_value={"language": "en", "check_updates_on_launch": True}),
                patch("omni_agents.cli.cleanup_legacy_global_environment"),
                patch("omni_agents.cli.check_for_updates", return_value={"type": "pypi", "current_version": "1.0.7", "new_version": "1.0.8"}),
                patch("omni_agents.updater.execute_upgrade") as mock_upgrade,
                patch("omni_agents.cli.relaunch_cli") as mock_relaunch,
                patch("omni_agents.cli.run_interactive_loop") as mock_loop,
                patch("builtins.input", return_value="n"),
            ):
                rc = cli.main([])

        self.assertEqual(rc, 0)
        mock_upgrade.assert_not_called()
        mock_relaunch.assert_not_called()
        mock_loop.assert_called_once()

    def test_cli_honors_check_updates_on_launch_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp) / "docs"
            docs_dir.mkdir()
            with (
                patch("omni_agents.cli.ensure_omni_documents_structure", return_value=(docs_dir, False)),
                patch("omni_agents.cli.load_app_config", return_value={"language": "en", "check_updates_on_launch": False}),
                patch("omni_agents.cli.cleanup_legacy_global_environment"),
                patch("omni_agents.cli.check_for_updates") as mock_check,
                patch("omni_agents.cli.run_interactive_loop") as mock_loop,
            ):
                rc = cli.main([])

        self.assertEqual(rc, 0)
        mock_check.assert_not_called()
        mock_loop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
