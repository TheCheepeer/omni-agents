# omni-agents

> Translations: [Português](docs/translations/README.pt-BR.md) | [Español](docs/translations/README.es.md)

A centralized, tool-agnostic hub to version, manage, and distribute specialized subagents, development rules, and modular skill libraries across multiple AI coding assistants.

---

## Supported Tools

`omni-agents` unifies context management and compiles directly into the native format expected by each assistant:

| Tool                   | Target ID     | Scope              | Generated Files & Destinations                                          |
| :--------------------- | :------------ | :----------------- | :---------------------------------------------------------------------- |
| **Google Antigravity** | `antigravity` | Workspace          | `.agents/` (`skills/`, `rules/`, `agents/`)                             |
| **Claude Code**        | `claude`      | Workspace          | `CLAUDE.md` in project root and `.claude/skills/`                       |
| **Cursor IDE**         | `cursor`      | Workspace          | `.cursor/rules/*.mdc` and `.cursor/skills/`                             |
| **GitHub Copilot**     | `copilot`     | Workspace          | `.github/copilot-instructions.md` and `.github/skills/`                 |
| **Universal**          | `universal`   | Workspace          | `AGENTS.md` in project root and `.agents/skills/`                       |
| **Kiro**               | `kiro`        | Workspace          | Root `AGENTS.md` and `.kiro/` (`skills/`)                               |
| **OpenCode**           | `opencode`    | Workspace          | Root `AGENTS.md` and `.opencode/` (`skills/`)                           |
| **Codex (OpenAI)**     | `codex`       | Workspace          | Root `AGENTS.md` and `.agents/skills/` tailored for Codex               |

---

## Repository Structure

```text
omni-agents/
├── agents/                          # Specialized subagent personas
│   ├── accessibility-reviewer.md
│   ├── code-reviewer.md
│   └── security-auditor.md
├── rules/                           # Modular rule profiles (one AGENTS.md per folder)
│   ├── general/                     # General engineering guidelines (English)
│   │   └── AGENTS.md
│   └── pt-br-dev/                   # Brazilian Portuguese development guidelines
│       └── AGENTS.md
├── src/                                 # Application source package (Src Layout)
│   └── omni_agents/                     # Main CLI package
│       ├── cli.py                       # CLI entry point, argument parsing & dispatch
│       ├── core/                        # Core domain logic (scanner, linker, config)
│       ├── tui/                         # Interactive terminal UI menus
│       ├── commands/                    # Headless CLI command handlers
│       ├── i18n.py                      # Decoupled internationalization engine
│       ├── languages/                   # Localized translation catalogs (en.json, pt.json...)
│       └── targets/                     # Specialized target adapter modules
│           ├── __init__.py              # Central target registry
│           ├── base.py                  # Adapter contracts and filesystem utilities
│           ├── antigravity.py           # Google Antigravity adapter
│           ├── claude.py                # Claude Code adapter (CLAUDE.md)
│           ├── cursor.py                # Cursor IDE adapter (.cursor/rules/*.mdc)
│           ├── copilot.py               # GitHub Copilot adapter
│           └── universal.py             # Universal, Kiro, OpenCode, and Codex adapter
├── mcp/                                 # Optional standalone MCP servers
│   └── appsec-server/                   # AppSec MCP server (OSV CVEs, CWE guidance, local scanners)
├── tests/                               # Automated unit test suite
├── skills/
│   ├── global/                      # GLOBAL CORE - Essential for all projects
│   │   ├── appsec-guardrails/       # OWASP Top 10, SAMM, CWE/CVE guardrails and MCP triggers
│   │   ├── coding-standards/        # Technical excellence, Clean Code, and engineering patterns
│   │   ├── comunicacao-clara/       # Clear, unpacked communication and concise synthesis
│   │   ├── grug-brained-dev/        # Anti-overengineering and simplicity mindset
│   │   ├── reducing-entropy/        # Combating technical debt and deleting dead code
│   │   └── researching-codebases/   # Multi-agent codebase research and navigation
│   ├── planning/                    # LIBRARY: Planning, auditing, and roadmaps
│   ├── docs/                        # LIBRARY: Technical writing and documentation
│   ├── frontend/                    # LIBRARY: UI design, visual standards, and Tailwind CSS
│   ├── meta/                        # LIBRARY: Prompt engineering and customization authoring
│   └── stacks/                      # LIBRARY: Frameworks, languages, and infrastructure
├── docs/
│   └── translations/                # Translated documentation
│       ├── README.pt-BR.md
│       └── README.es.md
└── README.md                        # Primary documentation in English
```

---

## Contents

### 1. Subagents (`agents/`)

- `accessibility-reviewer.md`: Digital accessibility (a11y) specialist covering WCAG 2.1/2.2 (A, AA, AAA) and WAI-ARIA guidelines.
- `code-reviewer.md`: Static code analysis, Clean Code, readability, and solid architecture reviewer.
- `security-auditor.md`: Application security specialist covering OWASP Top 10, OWASP SAMM, CWE, and CVE verification with `appsec-guardrails` and `appsec-server` MCP integration.

### 2. Rule Profiles (`rules/`)

Organized into dedicated profile folders, each containing its own `AGENTS.md` contract:

- `pt-br-dev/AGENTS.md`: Engineering guidelines, security standards, Brazilian Portuguese communication rules, strict accentuation, emoji prohibition, and Tailwind CSS.
- `general/AGENTS.md`: Universal guidelines for international projects in English, clean architecture, security, and modern frontend practices.

### 3. Modular Skill Library (`skills/`)

To optimize token consumption and prevent model choice hesitation:

1. **Global Core (`skills/global/`):** 6 essential skills establishing foundational pair-programming behavior and AppSec guardrails across any project.
2. **On-Demand Library (`skills/{planning,docs,frontend,meta,stacks}/`):** Specialized skills selectively mounted only in relevant repositories.

### 4. Standalone MCP Servers (`mcp/`)

- [`mcp/appsec-server/`](mcp/appsec-server/README.md): Optional Python MCP server (`omni-appsec-mcp`) providing deterministic Google OSV CVE lookups (`lookup_osv_vulnerabilities`, `lookup_osv_batch`), offline-first CWE remediation guidance (`get_cwe_guidance`), and safe `shell=False` local scanner execution (`run_local_security_audit` for `trivy`, `pip-audit`, `npm audit`, and `semgrep`).

---

## Installation

The official and recommended way to install and manage `omni-agents` is via **`uv`**, the ultra-fast Python package and CLI tool manager written in Rust. Installing via `uv tool` ensures an isolated environment, instantaneous startup, and globally accessible `omni-agents` and `omni` commands without polluting your system Python.

---

### Method 1: Official — Isolated Install via `uv`

#### Step 1: Install `uv` on Your Operating System (if not installed)

- **Windows (PowerShell):**
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
  *(Or via winget: `winget install astral-sh.uv`)*

- **Linux & macOS:**
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
  *(Or on macOS via Homebrew: `brew install uv`)*

#### Step 2: Install `omni-agents`

```bash
uv tool install omni-agents-cli
```

To update to the latest version in the future:
```bash
uv tool upgrade omni-agents-cli
```

---

### Method 2: Standard Install via `pip`

If you prefer installing directly into your Python environment without `uv`:

```bash
pip install omni-agents-cli
```

To update to the latest version in the future:
```bash
pip install --upgrade omni-agents-cli
```

---

### Method 3: Alternative — Isolated Install via `pipx`

If your workflow uses `pipx`:

#### Step 1: Install `pipx` (if not installed)

- **Windows (PowerShell):**
  ```powershell
  python -m pip install --user pipx
  python -m pipx ensurepath
  ```
  *(Restart your PowerShell or terminal window after running `ensurepath`).*

- **Linux (Ubuntu / Debian):**
  ```bash
  sudo apt update && sudo apt install -y pipx
  pipx ensurepath
  ```
  *(Fedora: `sudo dnf install pipx` | Arch Linux: `sudo pacman -S python-pipx`)*

- **macOS:**
  ```bash
  brew install pipx
  pipx ensurepath
  ```

#### Step 2: Install `omni-agents`

```bash
pipx install omni-agents-cli
```

To update in the future:
```bash
pipx upgrade omni-agents-cli
```

---

### Method 4: One-Line Convenience Scripts

- **Windows (PowerShell):**
  ```powershell
  irm https://raw.githubusercontent.com/TheCheepeer/omni-agents/main/install.ps1 | iex
  ```
- **Linux / macOS:**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/TheCheepeer/omni-agents/main/install.sh | bash
  ```

---

## Cross-Platform Configuration & Automation

The tool can be executed globally via the **`omni-agents`** command (or shorthand alias `omni`).

When working in the cloned repository during development, install in editable mode:

```bash
pip install -e .
```

### 1. Interactive Mode (TUI / GUI)

```bash
# Launch interactive menu globally:
omni-agents
# or shorthand:
omni

# Or specify target project directory directly:
omni-agents /path/to/project
omni-agents .
```

#### Interactive Menu Layout:

```text
=================================================================
  MULTI-TOOL AGENT, RULES & SKILLS CONFIGURATOR
=================================================================
  Target Workspace:   [/path/to/project]
  Active Tools:       antigravity, cursor, claude
-----------------------------------------------------------------
  [t] Select Target Tools (Antigravity, Cursor, Claude...)
  [1] Subagents for Workspace
  [2] Rules for Workspace
  [3] Modular Skills for Workspace
  [4] MCP Servers (Automatic MCP config for active tools)
  [e] Remote Extensions (Catalog & Community Packages)
  [w] Set / Change Target Workspace (Recent Projects Switcher)
  [s] Synchronize All (Sync active tools in batch)
  [c] Clean / Uninstall by Tool
  [l] Language / Idioma: [EN | PT-BR | ES]
  [q] Exit
=================================================================
```

---

### 2. Command-Line Interface (CLI / Automation)

Execute commands directly within scripts or CI/CD pipelines:

```bash
# List all supported tools:
omni-agents --list-tools

# List tracked workspaces across your system:
omni-agents --list-workspaces

# Synchronize workspace across all active tools:
omni-agents /path/to/project --sync

# Configure for a specific tool:
omni-agents /path/to/project --tool cursor --sync
omni-agents /path/to/project --tool claude --sync
omni-agents /path/to/project --tool copilot --sync

# Configure for all tools simultaneously (Multi-Tool):
omni-agents /path/to/project --tool all --sync

# Remove configuration for a single tool without affecting others:
omni-agents /path/to/project --tool cursor --clean
omni-agents /path/to/project --clean  # Remove all

# Configure specific subagents, rules, skills, and MCP servers:
omni-agents /path/to/project --tools kiro,cursor --agents security-auditor --skills global/appsec-guardrails --mcps appsec-server --sync

# List and install MCP servers from the official catalog:
omni --ext-install mcp/appsec-server
omni --list-mcps

# Install external community package (auto-detects and installs all skills and agents in repo):
omni add https://github.com/morluto/rea
# or shorthand:
omni add morluto/rea

# Install specific skill from a repository:
omni add https://github.com/blader/humanizer --skill humanizer

# Check for extension updates without modifying files (status table):
omni --ext-check

# Update extensions (interactive confirmation or with -y):
omni --ext-update -y

# Force UI language:
omni-agents --lang en
omni-agents --lang pt
```

---

### 3. Strategic Scenarios

#### Multi-Tool Team Workflow

In teams where different developers use different environments (e.g., developer A uses Cursor, developer B uses VS Code with Copilot, and developer C uses Antigravity), use `--tool all`. The script exports native configuration files for each assistant from a single source of truth, guaranteeing project-wide consistency.

#### Fast Synchronization (Sync)

When updating rules or skills in this repository, run `--sync` on any target project to instantly regenerate consolidated files (`CLAUDE.md`, `copilot-instructions.md`, `.cursor/rules/`, etc.).

#### State Persistence

Workspace preferences are saved in `.agents/workspace_state.json` (automatically added to `.gitignore`), allowing you to inspect and modify active targets at any time.

---

## Documentation

For in-depth technical documentation and developer guides, consult:

- [Architecture & Design](docs/architecture.md): Layered component resolution, filesystem linking engine, and target adapter patterns.
- [CLI Reference](docs/cli.md): Complete command-line syntax, flags, interactive TUI navigation, and headless/CI automation.
- [Configuration & Extensions](docs/configuration.md): Schema for `config.json`, personal overrides in `custom/`, remote catalog syncing, and updater.
- [Contributing Standards](docs/contributing.md): Local environment setup, engineering guidelines, adding new target adapters, and localization.

---

## Credits and Acknowledgements

Several skills included in this repository were adapted from:

- [agent-skills](https://github.com/joshuadavidthomas/agent-skills) by Josh Thomas (MIT License).
- [The Grug Brained Developer](https://grugbrain.dev/) by Colin McDonnell.
- [Diátaxis Documentation Framework](https://diataxis.fr/) by Daniele Procida.

See the [NOTICE](NOTICE) file for formal third-party license and copyright declarations.

---

## License

Distributed under the Apache 2.0 License. See [LICENSE](LICENSE) for details.
