#!/usr/bin/env python3
"""
Update checking module for omni-agents.
Checks for new versions on PyPI (for global installations) or Git (for local dev mode),
with a short timeout to ensure quick CLI launch, offers optional interactive upgrade,
and supports seamless relaunch into the newly upgraded version.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

try:
    from omni_agents import __version__
    from omni_agents.i18n import t
except ImportError:
    from . import __version__
    from .i18n import t

USER_AGENT = f"omni-agents/{__version__} (Python urllib)"
PACKAGE_NAME = "omni-agents-cli"


def _parse_version_tuple(ver_str: str) -> tuple[int, ...]:
    """Parses version string (e.g. '1.2.3') into integer tuple for reliable comparison."""
    parts = []
    for chunk in ver_str.split("."):
        clean = "".join(c for c in chunk if c.isdigit())
        if clean:
            parts.append(int(clean))
    return tuple(parts) if parts else (0,)


def _check_git_updates(
    timeout: float, repo_root: Path | None = None
) -> dict[str, Any] | None:
    """Checks whether the active Git branch is behind its remote tracking branch."""
    git_cwd = str(repo_root) if repo_root else None
    try:
        branch_proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=git_cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        branch = branch_proc.stdout.strip()
        if not branch or branch == "HEAD":
            return None

        local_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=git_cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        local_sha = local_proc.stdout.strip()
        if not local_sha:
            return None

        remote_proc = subprocess.run(
            ["git", "ls-remote", "origin", f"refs/heads/{branch}"],
            cwd=git_cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        remote_line = remote_proc.stdout.strip()
        if not remote_line:
            return None

        remote_sha = remote_line.split()[0]
        if not remote_sha or remote_sha == local_sha:
            return None

        # Do not prompt for update when local HEAD simply has unpushed commits ahead of remote
        ancestor_proc = subprocess.run(
            ["git", "merge-base", "--is-ancestor", remote_sha, "HEAD"],
            cwd=git_cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if ancestor_proc.returncode == 0:
            return None

        return {
            "type": "git",
            "branch": branch,
            "current_version": local_sha[:7],
            "new_version": remote_sha[:7],
        }
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return None


def check_for_updates(
    current_version: str = __version__,
    is_dev: bool = False,
    timeout: float = 1.5,
    repo_root: Path | None = None,
) -> dict[str, Any] | None:
    """
    Checks if updates are available for omni-agents.
    In dev mode, queries the current Git branch against origin.
    In global mode, queries PyPI public API for omni-agents-cli package.
    Returns dictionary with update details or None if up-to-date or offline.
    """
    if is_dev:
        return _check_git_updates(timeout=timeout, repo_root=repo_root)

    pypi_url = f"https://pypi.org/pypi/{PACKAGE_NAME}/json"
    req = urllib.request.Request(
        pypi_url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            latest_version = data.get("info", {}).get("version")
            if latest_version and _parse_version_tuple(
                latest_version
            ) > _parse_version_tuple(current_version):
                return {
                    "type": "pypi",
                    "current_version": current_version,
                    "new_version": latest_version,
                }
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        json.JSONDecodeError,
        OSError,
    ):
        return None

    return None


def _build_upgrade_command(up_type: str | None) -> tuple[list[str], str]:
    """Selects the upgrade command matching the currently running installation."""
    if up_type == "git":
        return (["git", "pull", "--ff-only"], "git pull --ff-only")

    prefix_path = Path(sys.prefix)
    is_uv_tool = (prefix_path / "uv-receipt.toml").is_file() or (
        "uv" in prefix_path.parts
    )
    is_pipx = (prefix_path / "pipx_metadata.json").is_file() or (
        "pipx" in prefix_path.parts
    )

    if is_uv_tool and shutil.which("uv"):
        # On Windows, running `uv tool upgrade` while `omni.exe` is active fails with
        # os error 32 when overwriting the running trampoline. Upgrading via `uv pip`
        # into the active Python environment updates site-packages cleanly in-place.
        if sys.platform.startswith("win"):
            return (
                [
                    "uv",
                    "pip",
                    "install",
                    "--python",
                    sys.executable,
                    "--upgrade",
                    "--refresh-package",
                    PACKAGE_NAME,
                    PACKAGE_NAME,
                ],
                f"uv pip install --python <env> --upgrade {PACKAGE_NAME}",
            )
        return (
            [
                "uv",
                "tool",
                "upgrade",
                PACKAGE_NAME,
                "--refresh-package",
                PACKAGE_NAME,
            ],
            f"uv tool upgrade {PACKAGE_NAME}",
        )

    if is_pipx and shutil.which("pipx"):
        return (["pipx", "upgrade", PACKAGE_NAME], f"pipx upgrade {PACKAGE_NAME}")

    if importlib.util.find_spec("pip") is None and shutil.which("uv"):
        return (
            [
                "uv",
                "pip",
                "install",
                "--python",
                sys.executable,
                "--upgrade",
                "--refresh-package",
                PACKAGE_NAME,
                PACKAGE_NAME,
            ],
            f"uv pip install --python <env> --upgrade {PACKAGE_NAME}",
        )

    return (
        [sys.executable, "-m", "pip", "install", "--upgrade", PACKAGE_NAME],
        f"pip install --upgrade {PACKAGE_NAME}",
    )


def execute_upgrade(
    update_info: dict[str, Any],
    lang: str = "en",
    repo_root: Path | None = None,
) -> bool:
    """Executes upgrade command corresponding to installation type."""
    up_type = update_info.get("type")
    cmd, display_cmd = _build_upgrade_command(up_type)
    cwd = str(repo_root) if up_type == "git" and repo_root else None

    print(f"\n-> {t('update_executing', lang, cmd=display_cmd)}")
    try:
        res = subprocess.run(cmd, cwd=cwd, check=False)
        return res.returncode == 0
    except OSError:
        return False


def prompt_and_upgrade(
    update_info: dict[str, Any],
    lang: str = "en",
    repo_root: Path | None = None,
    relaunch: bool = False,
) -> bool:
    """
    Displays update notification in terminal and requests user confirmation.
    If accepted, runs upgrade command and returns True on success.
    """
    new_ver = update_info.get("new_version")
    curr_ver = update_info.get("current_version")

    prompt_text = t("update_available_prompt", lang, new=new_ver, current=curr_ver)
    success_key = "update_relaunching" if relaunch else "update_success"
    success_msg = t(success_key, lang)
    failure_msg = t("update_failed", lang)

    try:
        choice = input(prompt_text).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False

    # Default to Yes on empty Enter
    if choice in ("", "s", "sim", "y", "yes"):
        success = execute_upgrade(update_info, lang=lang, repo_root=repo_root)
        if success:
            print(f"\n{success_msg}\n")
            return True
        print(f"\n{failure_msg}\n")
        return False

    return False


def relaunch_cli(raw_args: Sequence[str] = ()) -> int:
    """
    Re-launches omni-agents in a fresh interpreter process so the newly upgraded
    package version is loaded immediately without forcing the user to exit and re-run.
    """
    filtered_args = [
        arg for arg in raw_args if arg not in ("--no-update-check", "--update")
    ]
    relaunch_args = [*filtered_args, "--no-update-check"]

    sys.stdout.flush()
    sys.stderr.flush()

    python_exe = Path(sys.executable)
    if python_exe.exists():
        cmd = [str(python_exe), "-m", "omni_agents", *relaunch_args]
    else:
        fallback_bin = shutil.which("omni-agents") or shutil.which("omni")
        if not fallback_bin:
            return 1
        cmd = [fallback_bin, *relaunch_args]

    if sys.platform.startswith("win"):
        proc = subprocess.run(cmd, check=False)
        return proc.returncode

    os.execv(cmd[0], cmd)
    return 0
