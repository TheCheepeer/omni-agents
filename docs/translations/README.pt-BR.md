# omni-agents (Português do Brasil)

> Traduções: [English](../../README.md) | Português (Brasil) | [Español](README.es.md)

Hub centralizado e agnóstico para versionar, gerenciar e distribuir subagentes, regras de desenvolvimento e biblioteca modular de skills para múltiplos ambientes de desenvolvimento assistido por IA.

---

## Ferramentas Suportadas

O sistema unifica a gestão de contexto e exporta automaticamente para os formatos nativos de cada assistente:

| Ferramenta             | Identificador | Escopo             | Arquivos e Destinos Gerados                                           |
| :--------------------- | :------------ | :----------------- | :-------------------------------------------------------------------- |
| **Google Antigravity** | `antigravity` | Workspace          | `.agents/` (`skills/`, `rules/`, `agents/`)                           |
| **Claude Code**        | `claude`      | Workspace          | `CLAUDE.md` na raiz do projeto e `.claude/skills/`                     |
| **Cursor IDE**         | `cursor`      | Workspace          | `.cursor/rules/*.mdc` e `.cursor/skills/`                             |
| **GitHub Copilot**     | `copilot`     | Workspace          | `.github/copilot-instructions.md` e `.github/skills/`                 |
| **Universal**          | `universal`   | Workspace          | `AGENTS.md` na raiz do projeto e `.agents/skills/`                    |
| **Kiro**               | `kiro`        | Workspace          | `AGENTS.md` e `.kiro/` (`skills/`)                                    |
| **OpenCode**           | `opencode`    | Workspace          | `AGENTS.md` e `.opencode/` (`skills/`)                                |
| **Codex (OpenAI)**     | `codex`       | Workspace          | `AGENTS.md` e `.agents/skills/` otimizado para Codex                  |

---

## Estrutura do Repositório

```text
omni-agents/
├── agents/                          # Personas especializadas de subagentes
│   ├── accessibility-reviewer.md
│   ├── code-reviewer.md
│   └── security-auditor.md
├── rules/                           # Perfis modulares de regras (um AGENTS.md por pasta)
│   ├── general/                     # Diretrizes gerais de engenharia (Inglês)
│   │   └── AGENTS.md
│   └── pt-br-dev/                   # Diretrizes para desenvolvimento em Português Brasileiro
│       └── AGENTS.md
├── src/                                 # Pacote de código-fonte (Src Layout)
│   └── omni_agents/                     # Pacote principal da CLI
│       ├── cli.py                       # Ponto de entrada da CLI, parser e dispatch
│       ├── core/                        # Regras de negócio (scanner, linker, config)
│       ├── tui/                         # Menus interativos no terminal
│       ├── commands/                    # Handlers de comandos headless
│       ├── i18n.py                      # Mecanismo desacoplado de internacionalização
│       ├── languages/                   # Catálogos de tradução localizados (en.json, pt.json...)
│       └── targets/                     # Módulos adaptadores por ferramenta
│           ├── __init__.py              # Registro central de adaptadores
│           ├── base.py                  # Contratos e utilitários de filesystem
│           ├── antigravity.py           # Adaptador Google Antigravity
│           ├── claude.py                # Adaptador Claude Code (CLAUDE.md)
│           ├── cursor.py                # Adaptador Cursor (.cursor/rules/*.mdc)
│           ├── copilot.py               # Adaptador GitHub Copilot
│           └── universal.py             # Adaptador Universal, Kiro, OpenCode e Codex
├── mcp/                                 # Servidores MCP opcionais e isolados
│   └── appsec-server/                   # Servidor MCP de AppSec (CVEs OSV, CWE, scanners locais)
├── tests/                               # Suíte de testes unitários automatizados
├── skills/
│   ├── global/                      # CORE GLOBAL - Essenciais para qualquer projeto
│   │   ├── appsec-guardrails/       # Guardrails OWASP Top 10, SAMM, CWE/CVE e gatilhos MCP
│   │   ├── coding-standards/        # Qualidade técnica, Clean Code e padrões de engenharia
│   │   ├── comunicacao-clara/       # Postura didática, clareza e síntese sem enrolação
│   │   ├── grug-brained-dev/        # Anti-overengineering e redução de complexidade
│   │   ├── reducing-entropy/        # Combate a débito técnico e deleção de código morto
│   │   └── researching-codebases/   # Investigação de repositórios usando subagentes
│   ├── planning/                    # BIBLIOTECA: Planejamento, Auditoria e Roadmaps
│   ├── docs/                        # BIBLIOTECA: Redação e Documentação Técnica
│   ├── frontend/                    # BIBLIOTECA: Design, Visualização e Tailwind CSS
│   ├── meta/                        # BIBLIOTECA: Criação de Prompts e Customizações
│   └── stacks/                      # BIBLIOTECA: Linguagens, Frameworks e Infraestrutura
├── docs/
│   └── translations/                # Versões traduzidas da documentação
│       ├── README.pt-BR.md
│       └── README.es.md
└── README.md                        # Documentação principal em inglês
```

---

## Conteúdo

### 1. Subagentes (`agents/`)

- `accessibility-reviewer.md`: Especialista em acessibilidade digital (a11y), diretrizes WCAG 2.1/2.2 (A, AA, AAA) e WAI-ARIA.
- `code-reviewer.md`: Especialista em análise estática de código, Clean Code e legibilidade.
- `security-auditor.md`: Especialista em AppSec cobrindo OWASP Top 10, OWASP SAMM, CWE e verificação de CVEs, integrado à skill `appsec-guardrails` e ao servidor MCP `appsec-server`.

### 2. Perfis de Regras (`rules/`)

Organizados em pastas modulares por perfil, contendo cada uma seu arquivo de contrato `AGENTS.md`:

- `pt-br-dev/AGENTS.md`: Diretrizes de desenvolvimento, segurança, comunicação em português brasileiro, respeito rigoroso a acentuação e pontuação, proibição estrita de emojis e padrão obrigatório de Tailwind CSS.
- `general/AGENTS.md`: Diretrizes universais em inglês para projetos e equipes internacionais, Clean Code, segurança e arquitetura sólida.

### 3. Biblioteca Modular de Skills (`skills/`)

Para manter o consumo de tokens baixo e evitar que o modelo hesite entre dezenas de opções irrelevantes:

1. **Core Global (`skills/global/`):** 6 skills essenciais que moldam o comportamento base do modelo e guardrails de AppSec em qualquer contexto.
2. **Biblioteca Sob Demanda (`skills/{planning,docs,frontend,meta,stacks}/`):** Skills especializadas que você pode ativar pontualmente apenas nos projetos onde fizerem sentido.

### 4. Servidores MCP Isolados (`mcp/`)

- [`mcp/appsec-server/`](../../mcp/appsec-server/README.md): Servidor MCP opcional em Python (`omni-appsec-mcp`) para consulta determinística de CVEs no Google OSV (`lookup_osv_vulnerabilities`, `lookup_osv_batch`), orientação offline-first de CWEs (`get_cwe_guidance`) e execução segura com `shell=False` de scanners locais (`run_local_security_audit` para `trivy`, `pip-audit`, `npm audit` e `semgrep`).

---

## Instalação

A forma oficial e recomendada de instalar e gerenciar o `omni-agents` é através do **`uv`**, o gerenciador moderno e extremamente rápido para ferramentas e pacotes Python escrito em Rust. A instalação via `uv tool` garante um ambiente isolado, execução instantânea e disponibilidade global dos comandos `omni-agents` e `omni` sem interferir no Python do seu sistema operacional.

---

### Método 1: Oficial — Instalação Isolada via `uv`

#### Passo 1: Instale o `uv` no seu Sistema Operacional (caso não possua)

- **Windows (PowerShell):**
  ```powershell
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```
  *(Ou via winget: `winget install astral-sh.uv`)*

- **Linux e macOS:**
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
  *(Ou no macOS via Homebrew: `brew install uv`)*

#### Passo 2: Instale o `omni-agents`

```bash
uv tool install omni-agents-cli
```

Para atualizar para a versão mais recente futuramente:
```bash
uv tool upgrade omni-agents-cli
```

---

### Método 2: Instalação Padrão via `pip`

Caso prefira instalar diretamente no ambiente Python do seu sistema sem o `uv`:

```bash
pip install omni-agents-cli
```

Para atualizar para a versão mais recente:
```bash
pip install --upgrade omni-agents-cli
```

---

### Método 3: Alternativa — Instalação Isolada via `pipx`

Caso utilize o `pipx` em seu fluxo de trabalho:

#### Passo 1: Instale o `pipx` (caso não possua)

- **Windows (PowerShell):**
  ```powershell
  python -m pip install --user pipx
  python -m pipx ensurepath
  ```
  *(Feche e abra novamente a janela do PowerShell/terminal após executar o `ensurepath`).*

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

#### Passo 2: Instale o `omni-agents`

```bash
pipx install omni-agents-cli
```

Para atualizar futuramente:
```bash
pipx upgrade omni-agents-cli
```

---

### Método 4: Instaladores de Comando Único

- **Windows (PowerShell):**
  ```powershell
  irm https://raw.githubusercontent.com/TheCheepeer/omni-agents/main/install.ps1 | iex
  ```
- **Linux / macOS:**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/TheCheepeer/omni-agents/main/install.sh | bash
  ```

---

## Configuração e Automação Multiplataforma

A ferramenta pode ser executada globalmente através do comando **`omni-agents`** (ou pelo atalho `omni`).

Para desenvolvimento local dentro do repositório clonado, instale em modo editável:

```bash
pip install -e .
```

### 1. Modo Interativo (TUI / GUI)

```bash
# Iniciar o menu interativo globalmente:
omni-agents
# ou pelo atalho:
omni

# Ou informando a pasta do projeto alvo diretamente:
omni-agents /caminho/do/projeto
omni-agents .
```

#### Estrutura do Menu Interativo:

```text
=================================================================
  CONFIGURADOR MULTI-TOOL DE AGENTES, REGRAS E SKILLS
=================================================================
  Workspace Alvo:     [Caminho do Projeto]
  Ferramentas Ativas: antigravity, cursor, claude
-----------------------------------------------------------------
  [t] Selecionar Ferramentas Alvo (Antigravity, Cursor, Claude...)
  [1] Subagentes para o Workspace
  [2] Regras para o Workspace
  [3] Skills Modulares para o Workspace
  [e] Extensões Remotas (Catálogo e Pacotes da Comunidade)
  [w] Definir / Alterar Workspace Alvo (Projetos Recentes)
  [s] Sincronizar Tudo (Sync em todas as ferramentas ativas)
  [c] Limpeza / Desinstalação por Ferramenta
  [l] Idioma / Language: [PT-BR | EN | ES]
  [q] Sair
=================================================================
```

---

### 2. Modo Linha de Comando (CLI / Automação)

O configurador pode ser executado diretamente em scripts ou rotinas de CI/CD:

```bash
# Listar todas as ferramentas suportadas:
omni-agents --list-tools

# Listar projetos gerenciados no computador:
omni-agents --list-workspaces

# Sincronizar workspace para todas as ferramentas ativas salvas:
omni-agents /caminho/do/projeto --sync

# Configurar para uma ferramenta específica:
omni-agents /caminho/do/projeto --tool cursor --sync
omni-agents /caminho/do/projeto --tool claude --sync
omni-agents /caminho/do/projeto --tool copilot --sync

# Configurar todas as ferramentas simultaneamente (Multi-Tool):
omni-agents /caminho/do/projeto --tool all --sync

# Limpar/desinstalar configurações de uma ferramenta sem afetar as outras:
omni-agents /caminho/do/projeto --tool cursor --clean
omni-agents /caminho/do/projeto --clean  # Remove todas

# Configurar subagentes, regras e skills específicos:
omni-agents /caminho/do/projeto --tools antigravity,claude --agents code-reviewer --sync

# Instalar pacote externo da comunidade (auto-detecta e instala todas as skills e agentes do repositório):
omni add https://github.com/morluto/rea
# ou shorthand:
omni add morluto/rea

# Instalar skill específica de um repositório:
omni add https://github.com/blader/humanizer --skill humanizer

# Verificar atualizações de extensões sem alterar arquivos (tabela de status):
omni --ext-check

# Atualizar extensões (com confirmação interativa ou -y em CI/scripts):
omni --ext-update -y

# Forçar idioma da interface:
omni-agents --lang pt
omni-agents --lang en
```

---

### 3. Cenários Estratégicos

#### Trabalho em Equipe (Multi-Tool no mesmo repositório)

Em equipes onde desenvolvedores usam ambientes diferentes (por exemplo, um desenvolvedor no Cursor, outro no VS Code com Copilot e outro no Antigravity), utilize a opção `[all]` ou `--tool all`. O script cria os arquivos de configuração para cada assistente a partir da mesma fonte de regras, garantindo consistência sem atrito.

#### Sincronização Rápida (Sync)

Ao atualizar regras ou skills no repositório central, execute `--sync` no projeto para atualizar os arquivos consolidados (como `CLAUDE.md`, `copilot-instructions.md` e `.cursor/rules/`) instantaneamente.

#### Persistência de Estado

As preferências de cada workspace são salvas em `.agents/workspace_state.json` (adicionado automaticamente ao `.gitignore`), permitindo rastrear quais ferramentas estão ativas no projeto.

---

## Documentação Técnica

Para guias detalhados e referências de engenharia (em inglês), consulte:

- [Arquitetura e Design](../architecture.md): Resolução de componentes em camadas, vinculação de sistemas de arquivos e padrões de adaptadores.
- [Referência de Linha de Comando (CLI)](../cli.md): Sintaxe completa, parâmetros, navegação interativa (TUI) e automação CI/CD sem interface.
- [Configuração e Extensões](../configuration.md): Esquema do `config.json`, personalizações em `custom/`, catálogo remoto e atualizações.
- [Guia de Contribuição e Padrões](../contributing.md): Configuração do ambiente local, diretrizes de código, novos adaptadores e internacionalização.

---

## Créditos e Agradecimentos

Diversas skills presentes neste repositório foram adaptadas a partir de:

- [agent-skills](https://github.com/joshuadavidthomas/agent-skills) por Josh Thomas (Licença MIT).
- [The Grug Brained Developer](https://grugbrain.dev/) por Colin McDonnell.
- [Framework Diátaxis](https://diataxis.fr/) por Daniele Procida.

Consulte o arquivo [NOTICE](../../NOTICE) para as declarações formais de direitos autorais e licenças de terceiros.

---

## Licença

Distribuído sob a licença Apache 2.0. Consulte o arquivo [LICENSE](../../LICENSE) para mais detalhes.
