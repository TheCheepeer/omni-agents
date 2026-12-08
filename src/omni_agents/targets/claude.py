#!/usr/bin/env python3
"""
Adapter for Claude Code / Anthropic.
Generates consolidated CLAUDE.md in project root with rules,
subagents, and modular skills catalog, plus ~/.claude/ global support.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from .base import (
    BaseTarget,
    parse_frontmatter,
    safe_remove_dir_if_empty,
    safe_remove_file,
    safe_remove_tree,
    safe_write_text,
    sync_skills_directory,
    t_target,
)


class ClaudeTarget(BaseTarget):
    target_id = "claude"
    display_name = "Claude Code (Anthropic)"
    description = (
        "Generates CLAUDE.md and modular skills in workspace root"
    )
    supports_global = False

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
        claude_md = target_path / "CLAUDE.md"

        sections = [
            "# Project Instructions (Claude Code)",
            "",
            "> Engineering guidelines, subagents, and operating procedures synchronized automatically from omni-agents.",
            "",
        ]

        # 1. Rules
        if rules:
            sections.append("## Global Engineering Guidelines & Rules")
            sections.append("")
            for r in rules:
                rule_path = Path(r["path"])
                try:
                    content = rule_path.read_text(encoding="utf-8")
                    if content.startswith("---"):
                        parts = content.split("---", 2)
                        if len(parts) >= 3:
                            content = parts[2].strip()
                    sections.append(content)
                    sections.append("")
                except OSError:
                    pass

        # 2. Subagents
        if agents:
            sections.append("## Specialized Subagents & Personas")
            sections.append("")
            sections.append(
                "When performing complex tasks, adopt the persona or delegate to the following specialized profiles:"
            )
            sections.append("")
            for a in agents:
                agent_path = Path(a["path"])
                name, desc = parse_frontmatter(agent_path)
                sections.append(f"### {name}")
                if desc:
                    sections.append(f"**Description:** {desc}")
                try:
                    body = agent_path.read_text(encoding="utf-8")
                    if body.startswith("---"):
                        parts = body.split("---", 2)
                        if len(parts) >= 3:
                            body = parts[2].strip()
                    sections.append("")
                    sections.append(body)
                    sections.append("")
                except OSError:
                    pass

        # 3. Skills (real workspace-local copies in .claude/skills/)
        claude_dir = target_path / ".claude"
        synced_skills = sync_skills_directory(
            claude_dir / "skills", repo_root, scanned, skills_by_cat
        )
        if not synced_skills:
            safe_remove_dir_if_empty(claude_dir)
        else:
            sections.append("## Operating Procedures & Skills")
            sections.append("")
            sections.append("Modular procedures to be followed when applicable:")
            sections.append("")
            by_cat: dict[str, list[dict[str, Any]]] = {}
            for entry in synced_skills:
                by_cat.setdefault(entry["cat_name"], []).append(entry)
            for cat_name in sorted(by_cat.keys()):
                sections.append(f"### Category: {cat_name.upper()}")
                for entry in by_cat[cat_name]:
                    _, s_desc = parse_frontmatter(entry["skill_file"])
                    desc_str = f" - {s_desc}" if s_desc else ""
                    sections.append(f"- **{entry['id']}**{desc_str}")
                    sections.append(
                        f"  *Location:* `.claude/skills/{entry['dir_name']}/SKILL.md`"
                    )
                sections.append("")

        output_text = "\n".join(sections).strip() + "\n"
        safe_write_text(claude_md, output_text)
        print(f"  [+] {t_target('claude_generated', lang, name=claude_md.name)}")
        return True

    def clean_workspace(self, target_path: Path, lang: str = "en") -> bool:
        from omni_agents.core.mcp_sync import clean_target_mcps
        from .base import load_workspace_state

        claude_md = target_path / "CLAUDE.md"
        claude_dir = target_path / ".claude"
        state = load_workspace_state(target_path)
        managed_mcps = set(state.get("managed_mcps", [])) | set(
            state.get("selected_mcps", [])
        )
        safe_remove_file(claude_md)
        safe_remove_tree(claude_dir)
        clean_target_mcps(self.target_id, target_path, managed_mcps, lang=lang)
        print(f"  [-] {t_target('claude_clean_done', lang)}")
        return True

    def configure_global(
        self,
        repo_root: Path,
        lang: str = "en",
        selected_rules: list[dict[str, Any]] | None = None,
        selected_rule: dict[str, Any] | None = None,
        assume_yes: bool = False,
    ) -> bool:
        claude_global = Path.home() / ".claude"
        global_rule = claude_global / "CLAUDE.md"

        active_rules = []
        if selected_rules is not None:
            active_rules = selected_rules
        elif selected_rule:
            active_rules = [selected_rule]

        if not active_rules:
            if selected_rules is not None and global_rule.exists():
                safe_remove_file(global_rule)
                print(f"  [-] {t_target('claude_global_removed', lang)}")
            return True

        claude_global.mkdir(parents=True, exist_ok=True)
        if global_rule.exists():
            should_overwrite = bool(assume_yes)
            if not assume_yes and sys.stdin.isatty():
                try:
                    ans = (
                        input(
                            f"\n  [?] {t_target('claude_rules_overwrite_prompt', lang)}"
                        )
                        .strip()
                        .lower()
                    )
                    should_overwrite = ans in ("s", "sim", "y", "yes", "si", "sí")
                except (EOFError, KeyboardInterrupt):
                    should_overwrite = False
            if not should_overwrite:
                print(f"  [i] {t_target('claude_global_rules_kept', lang)}")
                return True

        content_parts = ["# Global User Instructions (Claude Code)\n"]
        for r in active_rules:
            if Path(r["path"]).exists():
                try:
                    content_parts.append(Path(r["path"]).read_text(encoding="utf-8"))
                    content_parts.append("\n---\n")
                except OSError:
                    pass

        safe_write_text(global_rule, "\n".join(content_parts))
        print(f"  [+] {t_target('claude_global_done', lang, path=global_rule)}")
        return True

    def clean_global(self, lang: str = "en") -> bool:
        global_rule = Path.home() / ".claude" / "CLAUDE.md"
        safe_remove_file(global_rule)
        print(f"  [-] {t_target('claude_global_removed', lang)}")
        return True
