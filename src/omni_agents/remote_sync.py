#!/usr/bin/env python3
"""
Remote communication and extension synchronization module for omni-agents.
Fetches remote catalogs from GitHub, downloads selected skills, rules, and agents
into Documents/omni-agents/ext/, supports direct installation of external Git repositories
(such as community skills from skills.sh/GitHub), and checks for component updates
with built-in fault tolerance and automatic graceful offline mode.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from omni_agents import __version__
except ImportError:
    from . import __version__

from omni_agents.targets.base import parse_frontmatter

USER_AGENT = f"omni-agents/{__version__} (Python urllib)"


def _make_request(url: str, timeout: float = 2.0) -> bytes | None:
    """Executes safe HTTP GET request with strict timeout and custom User-Agent."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        return None


def fetch_remote_tree(
    config: dict[str, Any], timeout: float = 2.0
) -> dict[str, Any] | None:
    """
    Fetches the repository file tree from GitHub API.
    Returns categorized dictionary with available agents, rules, and skills,
    or None if the connection fails (offline mode).
    """
    repo_cfg = config.get("repository", {})
    api_base = repo_cfg.get(
        "api_base_url", "https://api.github.com/repos/TheCheepeer/omni-agents"
    )
    branch = repo_cfg.get("branch", "main")

    tree_url = f"{api_base}/git/trees/{branch}?recursive=1"
    raw_data = _make_request(tree_url, timeout=timeout)
    if not raw_data:
        return None

    try:
        data = json.loads(raw_data.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None

    tree = data.get("tree", [])
    result: dict[str, Any] = {
        "agents": [],
        "rules": [],
        "skills_by_category": {},
        "mcps": [],
        "raw_entries": {},
    }

    for item in tree:
        path_str = item.get("path", "")
        sha = item.get("sha", "")
        item_type = item.get("type", "")

        if item_type != "blob":
            continue

        result["raw_entries"][path_str] = sha

        # Subagents
        if path_str.startswith("agents/") and path_str.endswith(".md"):
            filename = Path(path_str).name
            result["agents"].append({"id": filename, "path": path_str, "sha": sha})

        # Rules (Supports rules/<profile>/AGENTS.md and legacy rules/*.md)
        elif path_str.startswith("rules/") and path_str.endswith(".md"):
            parts = path_str.split("/")
            if len(parts) >= 3 and parts[-1].upper() == "AGENTS.MD":
                profile_id = parts[1]
                result["rules"].append({"id": profile_id, "path": path_str, "sha": sha})
            else:
                filename = Path(path_str).name
                result["rules"].append({"id": filename, "path": path_str, "sha": sha})

        # Modular Skills (skills/<category>/<skill_id>/SKILL.md)
        elif path_str.startswith("skills/") and path_str.endswith("SKILL.md"):
            parts = path_str.split("/")
            if len(parts) >= 4:
                cat = parts[1]
                skill_id = parts[2]
                if cat not in result["skills_by_category"]:
                    result["skills_by_category"][cat] = []
                result["skills_by_category"][cat].append(
                    {
                        "id": skill_id,
                        "category": cat,
                        "path": path_str,
                        "sha": sha,
                    }
                )

        # MCP Servers (mcp/<server_id>/omni-mcp.json or mcp/<server_id>/mcp.json)
        elif path_str.startswith("mcp/") and path_str.endswith(
            ("/omni-mcp.json", "/mcp.json")
        ):
            parts = path_str.split("/")
            if len(parts) == 3:
                mcp_id = parts[1]
                if not any(m["id"] == mcp_id for m in result["mcps"]):
                    result["mcps"].append(
                        {"id": mcp_id, "path": path_str, "sha": sha}
                    )

    return result


def _compute_mcp_tree_sha(raw_entries: dict[str, str], mcp_id: str) -> str:
    """Computes a deterministic SHA digest across all downloadable files in mcp/<mcp_id>/."""
    prefix = f"mcp/{mcp_id}/"
    relevant = sorted(
        (p, sha)
        for p, sha in raw_entries.items()
        if p.startswith(prefix) and not _is_ignored_mcp_relpath(p[len(prefix) :])
    )
    if not relevant:
        return ""
    hasher = hashlib.sha256()
    for path_key, blob_sha in relevant:
        hasher.update(f"{path_key}:{blob_sha}\n".encode("utf-8"))
    return hasher.hexdigest()


def _is_ignored_mcp_relpath(rel_path: str) -> bool:
    """Filters out test, cache, and virtualenv files when syncing remote MCP packages."""
    parts = rel_path.replace("\\", "/").split("/")
    ignored_dirs = {"tests", "__pycache__", ".venv", "venv", ".pytest_cache"}
    return any(part in ignored_dirs for part in parts[:-1]) or rel_path.endswith(
        (".pyc", ".pyo")
    )


def download_remote_file(raw_url: str, dest_path: Path, timeout: float = 3.0) -> bool:
    """Downloads a remote file from raw URL to destination path."""
    content = _make_request(raw_url, timeout=timeout)
    if content is None:
        return False

    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(content)
        return True
    except OSError:
        return False


def load_manifest(ext_dir: Path) -> dict[str, Any]:
    """Loads extension manifest for installed components."""
    manifest_file = ext_dir / "manifest.json"
    if manifest_file.exists():
        try:
            return json.loads(manifest_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"installed": {}, "last_check": None}


def save_manifest(ext_dir: Path, manifest: dict[str, Any]) -> bool:
    """Saves extension manifest for installed components."""
    manifest_file = ext_dir / "manifest.json"
    try:
        manifest_file.parent.mkdir(parents=True, exist_ok=True)
        manifest_file.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def slugify_id(text: str) -> str:
    """Converts a skill/agent name into a clean lowercase identifier."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower())
    cleaned = re.sub(r"-+", "-", cleaned)
    return cleaned.strip("-") or "custom-skill"


def normalize_git_url(source: str) -> tuple[str, str | None, str | None]:
    """
    Normalizes a Git repository source into (clone_url, branch, subpath).
    Supports:
      - https://github.com/owner/repo
      - https://github.com/owner/repo.git
      - owner/repo
      - github.com/owner/repo
      - https://github.com/owner/repo/tree/branch/subpath
    """
    source = source.strip()

    # Tree link: https://github.com/owner/repo/tree/branch/subpath
    m_tree = re.match(
        r"^(https?://github\.com/[^/]+/[^/]+)/tree/([^/]+)(?:/(.+))?$", source
    )
    if m_tree:
        base_url = m_tree.group(1)
        branch = m_tree.group(2)
        subpath = m_tree.group(3)
        clone_url = f"{base_url}.git" if not base_url.endswith(".git") else base_url
        return clone_url, branch, subpath

    # Shorthand: owner/repo
    if re.match(r"^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$", source):
        return f"https://github.com/{source}.git", None, None

    # github.com/owner/repo
    if source.startswith("github.com/"):
        return (
            f"https://{source}.git"
            if not source.endswith(".git")
            else f"https://{source}"
        ), None, None

    # Standard URL
    if not source.endswith(".git") and "github.com" in source:
        return f"{source.rstrip('/')}.git", None, None

    return source, None, None


def get_remote_git_commit(
    clone_url: str, branch: str | None = None, timeout: float = 4.0
) -> str | None:
    """
    Fetches the remote commit SHA of a Git repository without downloading the whole repository.
    Uses 'git ls-remote' with fallback to GitHub REST API if applicable.
    """
    ref = f"refs/heads/{branch}" if branch else "HEAD"
    try:
        res = subprocess.run(
            ["git", "ls-remote", clone_url, ref],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            first_line = res.stdout.strip().splitlines()[0]
            sha = first_line.split()[0].strip()
            if len(sha) >= 7:
                return sha
    except (subprocess.SubprocessError, OSError, IndexError):
        pass

    # Fallback: GitHub REST API if it's a GitHub URL
    m = re.search(
        r"github\.com[/:]([a-zA-Z0-9_.-]+)/([a-zA-Z0-9_.-]+?)(?:\.git)?$", clone_url
    )
    if m:
        owner, repo = m.group(1), m.group(2)
        target_ref = branch or "HEAD"
        api_url = f"https://api.github.com/repos/{owner}/{repo}/commits/{target_ref}"
        raw = _make_request(api_url, timeout=timeout)
        if raw:
            try:
                data = json.loads(raw.decode("utf-8"))
                sha = data.get("sha")
                if sha and isinstance(sha, str):
                    return sha
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass

    return None


def install_external_git_component(
    source: str,
    ext_dir: Path,
    skill_id: str | None = None,
    category: str = "community",
    timeout: float = 60.0,
) -> dict[str, Any] | None:
    """
    Downloads an external skill or agent repository via Git (shallow clone)
    and installs it into ext/skills/<category>/<skill_id>/ (or ext/agents/).
    Records complete origin metadata (URL, branch, commit SHA, timestamp, command)
    in ext/manifest.json for future update checks and reproducibility.
    """
    clone_url, url_branch, url_subpath = normalize_git_url(source)

    with tempfile.TemporaryDirectory(prefix="omni_ext_") as tmp_dir:
        tmp_path = Path(tmp_dir)

        clone_cmd = ["git", "clone", "--depth", "1"]
        if url_branch:
            clone_cmd.extend(["--branch", url_branch])
        clone_cmd.extend([clone_url, str(tmp_path)])

        try:
            res = subprocess.run(
                clone_cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if res.returncode != 0:
                if url_branch:
                    res = subprocess.run(
                        ["git", "clone", "--depth", "1", clone_url, str(tmp_path)],
                        capture_output=True,
                        text=True,
                        timeout=timeout,
                        check=False,
                    )
                if res.returncode != 0:
                    return None
        except (subprocess.SubprocessError, OSError):
            return None

        commit_sha = ""
        try:
            sha_res = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(tmp_path),
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False,
            )
            if sha_res.returncode == 0:
                commit_sha = sha_res.stdout.strip()
        except (subprocess.SubprocessError, OSError):
            pass

        detected_branch = url_branch
        if not detected_branch:
            try:
                br_res = subprocess.run(
                    ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                    cwd=str(tmp_path),
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                    check=False,
                )
                if br_res.returncode == 0 and br_res.stdout.strip():
                    detected_branch = br_res.stdout.strip()
            except (subprocess.SubprocessError, OSError):
                pass
        detected_branch = detected_branch or "main"

        search_root = tmp_path
        if url_subpath:
            cand_sub = tmp_path / url_subpath
            if cand_sub.exists() and cand_sub.is_dir():
                search_root = cand_sub

        repo_stem = Path(clone_url.rstrip("/")).stem.removesuffix(".git")
        final_id = skill_id

        # 1. Discover all skills in repository
        ignored_parts = {
            ".git",
            "node_modules",
            ".venv",
            "venv",
            "__pycache__",
            ".tox",
            ".idea",
            ".pytest_cache",
        }
        raw_skill_dirs = []
        for path in search_root.glob("**/SKILL.md"):
            if any(part in path.parts for part in ignored_parts):
                continue
            raw_skill_dirs.append(path.parent)

        # If subdirectories have SKILL.md, avoid treating search_root as a redundant duplicate overarching skill
        if len(raw_skill_dirs) > 1 and search_root in raw_skill_dirs:
            skill_dirs = [sd for sd in raw_skill_dirs if sd != search_root]
        else:
            skill_dirs = raw_skill_dirs

        # 2. Discover all agents in repository
        agent_files = []
        for a_dir in [search_root / "agents", search_root / ".agents" / "agents"]:
            if a_dir.exists() and a_dir.is_dir():
                for f in a_dir.glob("*.md"):
                    if (
                        f.is_file()
                        and not f.name.startswith(".")
                        and f.name.upper() != "README.MD"
                    ):
                        agent_files.append(f)

        manifest = load_manifest(ext_dir)
        installed = manifest.setdefault("installed", {})

        # --- SCENARIO A: Specific component ID was explicitly requested ---
        if final_id:
            target_skill_dir = None
            for sd in skill_dirs:
                name, _ = parse_frontmatter(sd / "SKILL.md")
                clean_name = slugify_id(name) if name else ""
                clean_dir = slugify_id(sd.name)
                req_slug = slugify_id(final_id)
                if (
                    sd.name.lower() == final_id.lower()
                    or (name and name.lower() == final_id.lower())
                    or clean_dir == req_slug
                    or clean_name == req_slug
                ):
                    target_skill_dir = sd
                    break

            if not target_skill_dir and skill_dirs:
                req_slug = slugify_id(final_id)
                cand_skills = [
                    sd
                    for sd in skill_dirs
                    if req_slug in slugify_id(sd.name)
                    or (
                        parse_frontmatter(sd / "SKILL.md")[0]
                        and req_slug in slugify_id(parse_frontmatter(sd / "SKILL.md")[0])
                    )
                ]
                if len(cand_skills) == 1:
                    target_skill_dir = cand_skills[0]
                elif len(skill_dirs) == 1 and not agent_files:
                    target_skill_dir = skill_dirs[0]

            if target_skill_dir:
                name, desc = parse_frontmatter(target_skill_dir / "SKILL.md")
                resolved_id = (
                    slugify_id(name) if name else slugify_id(target_skill_dir.name)
                )
                dest_dir = ext_dir / "skills" / category / resolved_id
                if dest_dir.exists():
                    shutil.rmtree(dest_dir, ignore_errors=True)
                dest_dir.mkdir(parents=True, exist_ok=True)

                for item in target_skill_dir.iterdir():
                    if item.name in (".git", "node_modules", ".venv", "__pycache__"):
                        continue
                    dst_item = dest_dir / item.name
                    if item.is_dir():
                        shutil.copytree(item, dst_item, dirs_exist_ok=True)
                    else:
                        shutil.copy2(item, dst_item)

                manifest_key = f"skills/{category}/{resolved_id}"
                installed[manifest_key] = {
                    "type": "skills",
                    "category": category,
                    "id": resolved_id,
                    "name": name or resolved_id,
                    "description": desc,
                    "sha": commit_sha,
                    "source_type": "git",
                    "source_url": clone_url,
                    "branch": detected_branch,
                    "installed_at": datetime.now(timezone.utc).isoformat(),
                    "command": f"omni add {source} --skill {resolved_id}",
                }
                save_manifest(ext_dir, manifest)
                return {
                    "key": manifest_key,
                    "type": "skills",
                    "category": category,
                    "id": resolved_id,
                    "name": name or resolved_id,
                    "sha": commit_sha,
                    "path": dest_dir,
                }

            # Check matching agent
            target_agent = None
            cand_name = final_id if final_id.endswith(".md") else f"{final_id}.md"
            for af in agent_files:
                if (
                    af.name.lower() == cand_name.lower()
                    or af.stem.lower() == final_id.lower()
                ):
                    target_agent = af
                    break

            if not target_agent and agent_files:
                req_slug = slugify_id(final_id)
                cand_agents = [
                    af
                    for af in agent_files
                    if req_slug in slugify_id(af.stem)
                    or (
                        parse_frontmatter(af)[0]
                        and req_slug in slugify_id(parse_frontmatter(af)[0])
                    )
                ]
                if len(cand_agents) == 1 and not skill_dirs:
                    target_agent = cand_agents[0]
                elif len(agent_files) == 1 and not skill_dirs:
                    target_agent = agent_files[0]

            if target_agent:
                dest_agents_dir = ext_dir / "agents"
                dest_agents_dir.mkdir(parents=True, exist_ok=True)
                dest_file = dest_agents_dir / target_agent.name
                shutil.copy2(target_agent, dest_file)
                name, desc = parse_frontmatter(target_agent)

                manifest_key = f"agents/{target_agent.name}"
                installed[manifest_key] = {
                    "type": "agents",
                    "id": target_agent.name,
                    "name": name or target_agent.name,
                    "description": desc,
                    "sha": commit_sha,
                    "source_type": "git",
                    "source_url": clone_url,
                    "branch": detected_branch,
                    "installed_at": datetime.now(timezone.utc).isoformat(),
                    "command": f"omni add {source}",
                }
                save_manifest(ext_dir, manifest)
                return {
                    "key": manifest_key,
                    "type": "agents",
                    "id": target_agent.name,
                    "name": name or target_agent.name,
                    "sha": commit_sha,
                    "path": dest_file,
                }

            # If no single component matched, but repository has components:
            # Check if requested ID represents the repository/package itself
            # (e.g. 'rea' for 'morluto/rea', or 'package', 'all', or a common prefix/match)
            if not (skill_dirs or agent_files):
                return None
            # Otherwise, fall through to Scenario B (Package Mode) so all discovered
            # components are installed instead of failing.

        # --- SCENARIO B: Auto-detect / Package mode (install all discovered components) ---
        installed_items: list[dict[str, Any]] = []

        # 1. Install all skills
        for sd in skill_dirs:
            name, desc = parse_frontmatter(sd / "SKILL.md")
            s_id = slugify_id(name) if name else slugify_id(sd.name)
            if s_id in ("skills", "custom-skill") and sd == search_root:
                s_id = slugify_id(repo_stem)

            dest_dir = ext_dir / "skills" / category / s_id
            if dest_dir.exists():
                shutil.rmtree(dest_dir, ignore_errors=True)
            dest_dir.mkdir(parents=True, exist_ok=True)

            for item in sd.iterdir():
                if item.name in (".git", "node_modules", ".venv", "__pycache__"):
                    continue
                dst_item = dest_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, dst_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, dst_item)

            manifest_key = f"skills/{category}/{s_id}"
            installed[manifest_key] = {
                "type": "skills",
                "category": category,
                "id": s_id,
                "name": name or s_id,
                "description": desc,
                "sha": commit_sha,
                "source_type": "git",
                "source_url": clone_url,
                "branch": detected_branch,
                "installed_at": datetime.now(timezone.utc).isoformat(),
                "command": f"omni add {source} --skill {s_id}",
            }
            installed_items.append({
                "key": manifest_key,
                "type": "skills",
                "category": category,
                "id": s_id,
                "name": name or s_id,
                "path": dest_dir,
            })

        # 2. Install all agents
        for af in agent_files:
            dest_agents_dir = ext_dir / "agents"
            dest_agents_dir.mkdir(parents=True, exist_ok=True)
            dest_file = dest_agents_dir / af.name
            shutil.copy2(af, dest_file)
            name, desc = parse_frontmatter(af)

            manifest_key = f"agents/{af.name}"
            installed[manifest_key] = {
                "type": "agents",
                "id": af.name,
                "name": name or af.name,
                "description": desc,
                "sha": commit_sha,
                "source_type": "git",
                "source_url": clone_url,
                "branch": detected_branch,
                "installed_at": datetime.now(timezone.utc).isoformat(),
                "command": f"omni add {source}",
            }
            installed_items.append({
                "key": manifest_key,
                "type": "agents",
                "id": af.name,
                "name": name or af.name,
                "path": dest_file,
            })

        if not installed_items:
            return None

        save_manifest(ext_dir, manifest)

        # Single item return
        if len(installed_items) == 1:
            single = installed_items[0]
            return {
                "key": single["key"],
                "type": single["type"],
                "category": single.get("category", category),
                "id": single["id"],
                "name": single["name"],
                "sha": commit_sha,
                "path": single["path"],
                "installed_items": installed_items,
            }

        # Multi-item bundle/package return
        item_names = [it["id"] for it in installed_items]
        return {
            "key": f"package/{repo_stem}",
            "type": "package",
            "category": category,
            "id": repo_stem,
            "name": f"{repo_stem} ({len(installed_items)} items: {', '.join(item_names)})",
            "sha": commit_sha,
            "path": ext_dir,
            "installed_items": installed_items,
        }


def install_remote_component(
    comp_type: str,  # 'agents', 'rules', or 'skills'
    item_id: str,
    config: dict[str, Any],
    ext_dir: Path,
    category: str | None = None,
    tree_data: dict[str, Any] | None = None,
    timeout: float = 3.0,
) -> bool:
    """
    Downloads a remote component to the ext/ directory.
    Records installation details and SHA hash in the local manifest.
    """
    repo_cfg = config.get("repository", {})
    raw_base = repo_cfg.get(
        "raw_base_url",
        "https://raw.githubusercontent.com/TheCheepeer/omni-agents/main",
    )

    manifest = load_manifest(ext_dir)
    installed = manifest.setdefault("installed", {})

    if comp_type == "agents":
        file_path = f"agents/{item_id}"
        url = f"{raw_base}/{file_path}"
        dest = ext_dir / "agents" / item_id
        if download_remote_file(url, dest, timeout=timeout):
            sha = (
                tree_data.get("raw_entries", {}).get(file_path, "")
                if tree_data
                else ""
            )
            installed[file_path] = {
                "type": "agents",
                "id": item_id,
                "sha": sha,
                "source_type": "catalog",
            }
            save_manifest(ext_dir, manifest)
            return True
        return False

    elif comp_type == "rules":
        if item_id.endswith(".md"):
            file_path = f"rules/{item_id}"
            dest = ext_dir / "rules" / item_id
        else:
            file_path = f"rules/{item_id}/AGENTS.md"
            dest = ext_dir / "rules" / item_id / "AGENTS.md"

        url = f"{raw_base}/{file_path}"
        if download_remote_file(url, dest, timeout=timeout):
            sha = (
                tree_data.get("raw_entries", {}).get(file_path, "")
                if tree_data
                else ""
            )
            installed[file_path] = {
                "type": "rules",
                "id": item_id,
                "sha": sha,
                "source_type": "catalog",
            }
            save_manifest(ext_dir, manifest)
            return True
        return False

    elif comp_type == "skills" and category:
        skill_prefix = f"skills/{category}/{item_id}/"
        skill_md_path = f"{skill_prefix}SKILL.md"
        url = f"{raw_base}/{skill_md_path}"
        dest = ext_dir / "skills" / category / item_id / "SKILL.md"
        if download_remote_file(url, dest, timeout=timeout):
            sha = (
                tree_data.get("raw_entries", {}).get(skill_md_path, "")
                if tree_data
                else ""
            )
            key = f"skills/{category}/{item_id}"
            installed[key] = {
                "type": "skills",
                "category": category,
                "id": item_id,
                "sha": sha,
                "source_type": "catalog",
            }
            save_manifest(ext_dir, manifest)
            return True
        return False

    elif comp_type == "mcp":
        resolved_tree = tree_data or fetch_remote_tree(config, timeout=max(timeout, 4.0))
        raw_entries = resolved_tree.get("raw_entries", {}) if resolved_tree else {}
        mcp_prefix = f"mcp/{item_id}/"
        files_to_download = sorted(
            p
            for p in raw_entries
            if p.startswith(mcp_prefix)
            and not _is_ignored_mcp_relpath(p[len(mcp_prefix) :])
        )
        if not files_to_download:
            return False

        dest_root = ext_dir / "mcp" / item_id
        downloaded_any = False
        for rel_repo_path in files_to_download:
            rel_inside = rel_repo_path[len(mcp_prefix) :]
            dest_file = dest_root / rel_inside
            url = f"{raw_base}/{rel_repo_path}"
            if not download_remote_file(url, dest_file, timeout=max(timeout, 5.0)):
                return False
            downloaded_any = True

        if not downloaded_any:
            return False

        key = f"mcp/{item_id}"
        installed[key] = {
            "type": "mcp",
            "id": item_id,
            "sha": _compute_mcp_tree_sha(raw_entries, item_id),
            "source_type": "catalog",
        }
        save_manifest(ext_dir, manifest)
        return True

    return False


def check_all_extensions_updates(
    ext_dir: Path,
    config: dict[str, Any],
    timeout: float = 4.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Checks for updates across all installed extensions in ext/ (both official catalog and external git).
    Returns a tuple of:
      (all_statuses, updates_available)
    where all_statuses contains information for all installed extensions,
    and updates_available contains only those with an update available.
    """
    manifest = load_manifest(ext_dir)
    installed = manifest.get("installed", {})
    if not installed:
        return [], []

    has_catalog_items = any(
        info.get("source_type") != "git" for info in installed.values()
    )
    tree = fetch_remote_tree(config, timeout=timeout) if has_catalog_items else None
    raw_entries = tree.get("raw_entries", {}) if tree else {}

    all_statuses: list[dict[str, Any]] = []
    updates_available: list[dict[str, Any]] = []

    for key, info in installed.items():
        comp_type = info.get("type", "skills")
        current_sha = info.get("sha", "")
        item_id = info.get("id", key.split("/")[-1])
        category = info.get("category")
        source_type = info.get("source_type", "catalog")
        source_url = info.get("source_url") or config.get("repository", {}).get(
            "url", "https://github.com/TheCheepeer/omni-agents"
        )
        item_name = info.get("name") or item_id
        new_sha = None

        if source_type == "git":
            branch = info.get("branch")
            new_sha = get_remote_git_commit(source_url, branch=branch, timeout=timeout)
        elif comp_type == "mcp":
            new_sha = _compute_mcp_tree_sha(raw_entries, item_id) or None
        else:
            remote_path = key
            if comp_type == "skills" and not remote_path.endswith("SKILL.md"):
                remote_path = f"{key}/SKILL.md"
            new_sha = raw_entries.get(remote_path)

        has_update = bool(
            new_sha and current_sha and new_sha[:12] != current_sha[:12]
        )

        status_entry = {
            "key": key,
            "type": comp_type,
            "id": item_id,
            "category": category,
            "name": item_name,
            "source_type": source_type,
            "source_url": source_url,
            "current_sha": current_sha,
            "new_sha": new_sha or current_sha,
            "has_update": has_update,
        }
        all_statuses.append(status_entry)
        if has_update:
            updates_available.append(status_entry)

    return all_statuses, updates_available


def check_ext_updates(
    ext_dir: Path, config: dict[str, Any], timeout: float = 2.0
) -> list[dict[str, Any]]:
    """Legacy compatibility wrapper returning list of available updates."""
    _, updates = check_all_extensions_updates(ext_dir, config, timeout=timeout)
    return updates
