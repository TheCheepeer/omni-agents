#!/usr/bin/env python3
"""
Base module with filesystem utilities and abstract base class for targets.
Cross-platform (Windows, Linux, macOS) using only Python standard library.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from omni_agents.i18n import get_target_description, t_target
except ImportError:
    from ..i18n import get_target_description, t_target


def is_link(path: Path) -> bool:
    """Checks if the path is a symbolic link or junction on Windows/Unix."""
    if not os.path.lexists(path):
        return False
    if path.is_symlink():
        return True
    if hasattr(path, "is_junction") and path.is_junction():
        return True
    if sys.platform.startswith("win"):
        try:
            st = os.lstat(path)
            # FILE_ATTRIBUTE_REPARSE_POINT = 0x400
            return bool(st.st_file_attributes & 0x400)
        except OSError:
            return False
    return False


def get_link_target(path: Path) -> Path | None:
    """Returns the target Path of a symlink or junction, or None if not a link."""
    if not os.path.lexists(path) or not is_link(path):
        return None
    try:
        raw = os.readlink(path)
        clean = str(raw).removeprefix("\\\\?\\")
        target_path = Path(clean)
        if not target_path.is_absolute():
            target_path = path.parent / target_path
        return target_path
    except (OSError, ValueError, TypeError):
        try:
            return path.resolve()
        except OSError:
            return None


def is_link_broken(path: Path) -> bool:
    """Checks if a symlink or junction exists but points to a nonexistent target."""
    if not os.path.lexists(path) or not is_link(path):
        return False
    if not path.exists():
        return True
    target = get_link_target(path)
    return bool(target is not None and not target.exists())


def remove_dir_link(path: Path):
    """Safely removes a directory link or junction without deleting real target files."""
    if not os.path.lexists(path):
        return
    if sys.platform.startswith("win"):
        try:
            os.rmdir(path)
        except OSError:
            try:
                path.unlink()
            except OSError:
                subprocess.run(
                    ["cmd", "/c", "rmdir", str(path)], check=True, shell=True
                )
    else:
        if path.is_symlink():
            path.unlink()
        else:
            path.rmdir()


def create_dir_link(
    src: Path,
    dst: Path,
    lang: str = "en",
    prompt_overwrite: bool = True,
    assume_yes: bool = False,
) -> bool:
    """
    Creates a cross-platform directory link (Junction on Windows, Symlink on Unix).

    If the link already points to src, returns True without changes.
    If the link is broken or points to a different target, prompts before replacing.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_resolved = src.resolve()

    if os.path.lexists(dst):
        if is_link(dst):
            if is_link_broken(dst):
                broken_target = get_link_target(dst)
                target_str = str(broken_target) if broken_target else "unknown"
                print(
                    f"\n  [!] {t_target('link_broken_found', lang, name=dst.name, target=target_str)}"
                )

                replace = True
                if prompt_overwrite and not assume_yes and sys.stdin.isatty():
                    try:
                        ans = (
                            input(
                                f"  [?] {t_target('link_broken_prompt', lang, src=src)}"
                            )
                            .strip()
                            .lower()
                        )
                        replace = ans not in ("n", "no", "nao", "não")
                    except (EOFError, KeyboardInterrupt):
                        replace = False

                if not replace:
                    print(f"  [i] {t_target('link_preserved', lang, name=dst.name)}")
                    return False

                remove_dir_link(dst)
            else:
                current_target = get_link_target(dst)
                is_same = False
                if current_target is not None:
                    try:
                        is_same = current_target.resolve() == src_resolved
                    except OSError:
                        is_same = (
                            str(current_target).lower() == str(src_resolved).lower()
                        )

                if is_same:
                    return True

                target_str = str(current_target) if current_target else "unknown"
                print(
                    f"\n  [!] {t_target('link_different_target', lang, name=dst.name, target=target_str)}"
                )

                replace = bool(assume_yes)
                if prompt_overwrite and not assume_yes and sys.stdin.isatty():
                    try:
                        ans = (
                            input(
                                f"  [?] {t_target('link_replace_prompt', lang, src=src)}"
                            )
                            .strip()
                            .lower()
                        )
                        replace = ans in ("s", "sim", "y", "yes", "si", "sí")
                    except (EOFError, KeyboardInterrupt):
                        replace = False

                if not replace:
                    print(f"  [i] {t_target('link_preserved', lang, name=dst.name)}")
                    return False

                remove_dir_link(dst)
        else:
            backup_dst = dst.with_name(f"{dst.name}.backup")
            print(f"  [!] {t_target('dir_not_link', lang, dst=dst)}")
            print(f"      {t_target('moving_backup', lang, name=backup_dst.name)}")
            dst.rename(backup_dst)

    if sys.platform.startswith("win"):
        try:
            import _winapi

            _winapi.CreateJunction(str(src), str(dst))
        except (AttributeError, OSError):
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
                check=True,
                shell=True,
            )
    else:
        dst.symlink_to(src, target_is_directory=True)

    return True


def safe_write_text(path: Path, content: str):
    """Writes text content to a file, ensuring parent directory exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def safe_remove_file(path: Path):
    """Removes file if it exists."""
    if path.exists():
        path.unlink()


def safe_remove_dir_if_empty(path: Path):
    """Removes directory only if empty."""
    if path.exists() and path.is_dir():
        try:
            if not any(path.iterdir()):
                path.rmdir()
        except OSError:
            pass


def safe_remove_tree(path: Path):
    """Recursively removes directory and all its contents."""
    if not os.path.lexists(path):
        return
    if is_link(path):
        remove_dir_link(path)
    elif path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.is_file():
        path.unlink()


def update_gitignore(target_path: Path, entries: list[str], lang: str = "en"):
    """Appends entries to target project's .gitignore if not already present."""
    if not entries:
        return
    gitignore_path = target_path / ".gitignore"
    existing_lines: set[str] = set()
    raw_content = ""

    if gitignore_path.exists():
        try:
            raw_content = gitignore_path.read_text(encoding="utf-8")
            existing_lines = {line.strip() for line in raw_content.splitlines()}
        except OSError:
            existing_lines = set()

    to_add = [e for e in entries if e.strip() not in existing_lines]
    if not to_add:
        return

    with gitignore_path.open("a", encoding="utf-8") as f:
        if raw_content and not raw_content.endswith("\n"):
            f.write("\n")
        for item in to_add:
            f.write(f"{item}\n")
    print(f"  [+] {t_target('updated_gitignore', lang, entries=', '.join(to_add))}")


def remove_from_gitignore(target_path: Path, entries: list[str], lang: str = "en"):
    """Removes entries from target project's .gitignore."""
    gitignore_path = target_path / ".gitignore"
    if not gitignore_path.exists():
        return

    try:
        content = gitignore_path.read_text(encoding="utf-8")
        lines = content.splitlines()
        entries_set = set(entries)
        new_lines = [line for line in lines if line.strip() not in entries_set]
        if len(new_lines) != len(lines):
            new_content = "\n".join(new_lines)
            if new_content:
                new_content += "\n"
            gitignore_path.write_text(new_content, encoding="utf-8")
            print(
                f"  [-] {t_target('removed_gitignore', lang, entries=', '.join(entries))}"
            )
    except OSError:
        pass


def parse_frontmatter(file_path: Path) -> tuple[str, str]:
    """Extracts basic fields from simple YAML frontmatter without external dependencies."""
    default_name = file_path.stem
    try:
        content = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return default_name, ""

    name, description = default_name, ""
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            yaml_lines = parts[1].splitlines()
            in_multiline_desc = False
            desc_buffer = []

            for line in yaml_lines:
                stripped = line.strip()
                if stripped.startswith("name:"):
                    in_multiline_desc = False
                    name = stripped.split("name:", 1)[1].strip().strip('"').strip("'")
                elif stripped.startswith("description:"):
                    val = (
                        stripped.split("description:", 1)[1]
                        .strip()
                        .strip('"')
                        .strip("'")
                    )
                    if val in (">-", ">", "|", "|-", ""):
                        in_multiline_desc = True
                    else:
                        description = val
                elif in_multiline_desc:
                    if line.startswith(("  ", "\t")):
                        desc_buffer.append(stripped)
                    else:
                        in_multiline_desc = False

            if desc_buffer and not description:
                description = " ".join(desc_buffer)

    return name, description


def load_workspace_state(target_path: Path) -> dict[str, Any]:
    """Loads saved state and preferences from target workspace."""
    if not target_path or not target_path.exists():
        return {
            "language": None,
            "active_targets": [],
            "selected_agents": [],
            "selected_rules": [],
            "selected_skills": {},
            "selected_mcps": [],
            "managed_mcps": [],
            "tools_configured": False,
        }

    state_file = target_path / ".agents" / "workspace_state.json"
    if not state_file.exists():
        # Fallback to legacy skills.json if present
        skills_file = target_path / ".agents" / "skills.json"
        selected_skills: dict[str, set[str]] = {}
        if skills_file.exists():
            try:
                data = json.loads(skills_file.read_text(encoding="utf-8"))
                entries = data.get("entries", []) if isinstance(data, dict) else []
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    cat_name = Path(str(entry.get("path", ""))).name
                    include_only = entry.get("include_only", [])
                    if cat_name and isinstance(include_only, list) and include_only:
                        selected_skills[cat_name] = {str(s) for s in include_only if s}
            except (json.JSONDecodeError, OSError, TypeError, ValueError):
                pass

        return {
            "language": None,
            "active_targets": [],
            "selected_agents": [],
            "selected_rules": [],
            "selected_skills": {k: sorted(v) for k, v in selected_skills.items()},
            "selected_mcps": [],
            "managed_mcps": [],
            "tools_configured": False,
        }

    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        active = data.get("active_targets", [])
        selected_mcps = data.get("selected_mcps", [])
        managed_mcps = data.get("managed_mcps", selected_mcps)
        return {
            "language": data.get("language"),
            "active_targets": active,
            "selected_agents": data.get("selected_agents", []),
            "selected_rules": data.get("selected_rules", []),
            "selected_skills": data.get("selected_skills", {}),
            "selected_mcps": selected_mcps if isinstance(selected_mcps, list) else [],
            "managed_mcps": managed_mcps if isinstance(managed_mcps, list) else [],
            "tools_configured": bool(data.get("tools_configured", bool(active))),
        }
    except (json.JSONDecodeError, OSError):
        return {
            "language": None,
            "active_targets": [],
            "selected_agents": [],
            "selected_rules": [],
            "selected_skills": {},
            "selected_mcps": [],
            "managed_mcps": [],
            "tools_configured": False,
        }


def save_workspace_state(
    target_path: Path, state: dict[str, Any], omni_docs_dir: Path | None = None
):
    """Persists workspace state to support synchronization and targeted uninstallation."""
    state_file = target_path / ".agents" / "workspace_state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    update_gitignore(target_path, [".agents/"])

    with contextlib.suppress(OSError, ImportError, ValueError, KeyError):
        from omni_agents.core.workspace import (
            add_tracked_workspace,
            remove_tracked_workspace,
        )

        active_tools = state.get("active_targets", [])
        if active_tools:
            add_tracked_workspace(
                target_path, active_tools, omni_docs_dir=omni_docs_dir
            )
        else:
            remove_tracked_workspace(target_path, omni_docs_dir=omni_docs_dir)


def find_skill_file(
    repo_root: Path, scanned: dict[str, Any], cat_name: str, skill_id: str
) -> Path:
    """Resolves the SKILL.md file of a skill considering scanned layers (builtin, repo, custom, ext)."""
    skills_in_cat = scanned.get("skills_by_category", {}).get(cat_name, [])
    for s in skills_in_cat:
        if s.get("id") == skill_id:
            p = Path(s.get("path"))
            skill_md = p / "SKILL.md" if p.is_dir() else p
            if skill_md.exists():
                return skill_md

    # Check built-in packaged skills
    builtin_candidate = (
        Path(__file__).resolve().parent.parent
        / "builtin"
        / "skills"
        / cat_name
        / skill_id
        / "SKILL.md"
    )
    if builtin_candidate.exists():
        return builtin_candidate

    # Check repository root if in dev mode
    repo_candidate = repo_root / "skills" / cat_name / skill_id / "SKILL.md"
    if repo_candidate.exists():
        return repo_candidate

    return builtin_candidate


SKILL_COPY_IGNORE = shutil.ignore_patterns(
    ".git",
    "__pycache__",
    "*.pyc",
    "*.pyo",
    ".venv",
    "venv",
    "node_modules",
    ".pytest_cache",
    ".idea",
    ".tox",
    ".DS_Store",
)


def _resolve_unique_skill_dir_name(
    cat_name: str, skill_id: str, used_names: set[str]
) -> str:
    """Returns a collision-free directory name for a skill inside a workspace skills folder."""
    if skill_id not in used_names:
        return skill_id
    safe_cat = cat_name.replace("/", "-").replace("\\", "-").strip("-")
    base_name = f"{safe_cat}-{skill_id}" if safe_cat else skill_id
    candidate = base_name
    counter = 2
    while candidate in used_names:
        candidate = f"{base_name}-{counter}"
        counter += 1
    return candidate


def sync_skills_directory(
    skills_dest: Path,
    repo_root: Path,
    scanned: dict[str, Any],
    skills_by_cat: dict[str, set[str] | list[str]],
) -> list[dict[str, Any]]:
    """
    Copies full directories of selected skills into a workspace-local skills folder
    using real files (no symlinks) and prunes any unselected skills.
    """
    planned: list[dict[str, Any]] = []
    seen_sources: dict[Path, dict[str, Any]] = {}
    active_dir_names: set[str] = set()

    for cat_name in sorted(skills_by_cat.keys()):
        skill_ids = skills_by_cat[cat_name]
        if not skill_ids:
            continue
        for s_id in sorted(skill_ids):
            s_file = find_skill_file(repo_root, scanned, cat_name, s_id)
            if not s_file.exists() or not s_file.parent.is_dir():
                continue
            src_dir = s_file.parent.resolve()
            if src_dir in seen_sources:
                continue
            dir_name = _resolve_unique_skill_dir_name(cat_name, s_id, active_dir_names)
            active_dir_names.add(dir_name)
            entry = {
                "cat_name": cat_name,
                "id": s_id,
                "dir_name": dir_name,
                "src_dir": src_dir,
                "skill_file": s_file,
                "dest_dir": skills_dest / dir_name,
            }
            seen_sources[src_dir] = entry
            planned.append(entry)

    if not planned:
        safe_remove_tree(skills_dest)
        return []

    if is_link(skills_dest):
        remove_dir_link(skills_dest)
    skills_dest.mkdir(parents=True, exist_ok=True)

    for existing in list(skills_dest.iterdir()):
        if existing.name not in active_dir_names:
            safe_remove_tree(existing)

    for entry in planned:
        dest_dir = entry["dest_dir"]
        safe_remove_tree(dest_dir)
        shutil.copytree(
            entry["src_dir"],
            dest_dir,
            symlinks=False,
            ignore=SKILL_COPY_IGNORE,
            ignore_dangling_symlinks=True,
        )

    return planned


class BaseTarget:
    """Base class defining the contract for a tool adapter."""

    target_id: str = ""
    display_name: str = ""
    description: str = ""
    supports_global: bool = False

    def get_description(self, lang: str = "en") -> str:
        """Returns localized description according to active language."""
        return get_target_description(
            self.target_id, locale=lang, fallback=self.description
        )

    def configure_workspace(
        self,
        target_path: Path,
        repo_root: Path,
        scanned: dict[str, Any],
        agents: list[dict[str, Any]],
        rules: list[dict[str, Any]],
        skills_by_cat: dict[str, set[str]],
        lang: str = "en",
    ) -> bool:
        """Applies tool-specific configuration to the target workspace."""
        raise NotImplementedError

    def clean_workspace(self, target_path: Path, lang: str = "en") -> bool:
        """Removes configuration files created for this tool in the target workspace."""
        raise NotImplementedError

    def configure_global(
        self,
        repo_root: Path,
        lang: str = "en",
        selected_rules: list[dict[str, Any]] | None = None,
        selected_rule: dict[str, Any] | None = None,
        assume_yes: bool = False,
    ) -> bool:
        """Applies global machine configuration for this tool."""
        return False

    def clean_global(self, lang: str = "en") -> bool:
        """Removes global machine configuration for this tool."""
        return False
