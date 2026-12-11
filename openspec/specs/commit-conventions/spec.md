## Purpose

Definir o contrato de mensagens de commit e de autoria usado pelo repositório para permitir versionamento semântico, changelog automático e crédito correto de colaboradores humanos, ferramentas e agentes de IA.

## Requirements

### Requirement: Conventional Commits

Todo assunto de commit e todo título de pull request SHALL seguir o formato Conventional Commits.

- Formato: `<tipo>(<escopo opcional>)!: <descrição>`.
- Tipos permitidos: `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style`, `test`.
- `!` ou um rodapé `BREAKING CHANGE:` SHALL indicar mudança incompatível.
- O assunto SHALL ter no máximo 72 caracteres.

#### Scenario: Feature válida

- **WHEN** o título da PR é `feat(ui): adiciona aba de feriados`
- **THEN** a validação de commit passa

#### Scenario: Tipo inválido

- **WHEN** o título da PR é `feature: adiciona aba`
- **THEN** a validação de commit falha

#### Scenario: Breaking change

- **WHEN** o título da PR é `feat(api)!: remove parâmetro legado`
- **THEN** a mudança é classificada como breaking change

### Requirement: Coautoria humana

`Co-authored-by:` SHALL ser usado exclusivamente para coautores humanos.

- O valor SHALL seguir `Nome <email>`.
- Identidades de ferramentas, bots e agentes de IA SHALL ser rejeitadas nesse trailer.

#### Scenario: Coautor humano aceito

- **WHEN** o commit contém `Co-authored-by: Maria Silva <maria@example.com>`
- **THEN** a validação de trailers passa

#### Scenario: Agente rejeitado como coautor

- **WHEN** o commit contém `Co-authored-by: OpenCode <noreply@opencode.ai>`
- **THEN** a validação falha e orienta o uso de `Assisted-by:`

### Requirement: Crédito a ferramentas e agentes

Ferramentas e agentes de IA que auxiliaram o trabalho SHALL ser creditados com o trailer `Assisted-by:`.

- O valor SHALL identificar a ferramenta ou o agente.
- `Assisted-by:` SHALL NOT ser usado para substituir a coautoria humana.

#### Scenario: Ferramenta creditada

- **WHEN** o commit contém `Assisted-by: opencode`
- **THEN** a validação de trailers passa

### Requirement: Integração somente por Squash and Merge

Alterações em `main` SHALL ser integradas por pull request com Squash and Merge, preservando histórico linear.

- O título da PR SHALL se tornar o assunto do commit squash.
- Merge commits, rebase merge e push direto em `main` SHALL ser bloqueados.

#### Scenario: Commit squash convencional

- **WHEN** uma PR com título `fix(tesouro): corrige status` é integrada
- **THEN** `main` recebe um único commit `fix(tesouro): corrige status`

#### Scenario: Push direto rejeitado

- **WHEN** alguém tenta enviar um commit diretamente para `main`
- **THEN** o repositório rejeita o push
