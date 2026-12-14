## REMOVED Requirements

### Requirement: CI executa em pushes de branches de desenvolvimento

**Reason**: O fluxo de release-please substitui a automação antiga e o CI deixa de precisar rodar em todo push, eliminando execuções duplicadas em `main` e branches de automação.

**Migration**: O feedback de qualidade passa a ser executado na pull request contra `main` pelo novo requisito de CI em pull requests.

### Requirement: CI workflow reutilizável via workflow_call

**Reason**: O workflow antigo de release era o único chamador de `ci.yml` via `workflow_call`; o release-please não reutiliza esse workflow.

**Migration**: O quality gate continua sendo executado diretamente no evento `pull_request`; o workflow de build/upload não chama `ci.yml`.

### Requirement: Jobs do CI por tipo de evento

**Reason**: O CI deixa de ter eventos de push e `workflow_call`; os jobs passam a existir apenas no evento de pull request.

**Migration**: O novo requisito `Jobs do CI em pull requests` define os jobs `commit-lint` e `quality-gate` executados exclusivamente no evento `pull_request`.

## ADDED Requirements

### Requirement: CI executa em pull requests para main

O workflow `ci.yml` SHALL ser disparado em toda pull request aberta, reaberta, sincronizada ou atualizada contra `main`. O workflow SHALL NOT ser disparado por eventos `push`.

#### Scenario: Pull request para main

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** o workflow de CI é iniciado
- **THEN** `commit-lint` e `quality-gate` são executados

#### Scenario: Push em branch

- **WHEN** um commit é enviado para uma branch de desenvolvimento ou para `main`
- **THEN** o workflow de CI não é iniciado por evento de push

### Requirement: Jobs do CI em pull requests

O workflow `ci.yml` SHALL executar somente no evento `pull_request` para `main`, com os jobs `commit-lint` → `quality-gate`; o job `quality-gate` SHALL depender de `commit-lint` e executar `make install-quality-tools` e `make quality-gate` em matrix Python 3.12 e 3.13, com cache de `.venv` e upload dos artefatos `coverage.xml` e `mutation_report.html`.

#### Scenario: pull request

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** executam apenas `commit-lint` e `quality-gate`
- **THEN** `lint` e `test` não são executados como jobs separados, pois já fazem parte de `make quality-gate`

#### Scenario: falha no commit-lint

- **WHEN** o job `commit-lint` falha
- **THEN** `quality-gate` não é executado e a pull request não pode ser integrada

#### Scenario: quality-gate no pull request

- **WHEN** o job `commit-lint` conclui com sucesso em uma pull request
- **THEN** o job `quality-gate` executa `make install-quality-tools` e `make quality-gate` em matrix Python 3.12 e 3.13
- **THEN** o job faz cache de `.venv` com key composta por SO + versão Python + hash de `pyproject.toml`
- **THEN** os artefatos `coverage.xml` e `mutation_report.html` são enviados como artifacts do workflow

#### Scenario: evento de push não dispara CI

- **WHEN** um push ocorre em uma branch de desenvolvimento ou em `main`
- **THEN** o workflow `ci.yml` não é iniciado

#### Scenario: sem workflow_call

- **WHEN** o workflow `ci.yml` é inspecionado
- **THEN** ele não expõe o trigger `workflow_call`, jobs de push ou exclusões para branches de automação de release

## MODIFIED Requirements

### Requirement: Validação de Conventional Commits e trailers

O workflow SHALL validar o título e o corpo da pull request e os commits que compõem a pull request contra `main`.

- O título da PR e o assunto dos commits SHALL seguir Conventional Commits.
- `Co-authored-by:` SHALL ser aceito somente para coautores humanos no formato `Nome <email>`.
- Ferramentas e agentes de IA SHALL ser creditados com `Assisted-by:`, nunca com `Co-authored-by:`.
- Commits de merge SHALL ser ignorados pela validação.
- O título e o corpo gerados pelo release-please SHALL ser aceitos, incluindo o rodapé `Assisted-by: release-please`.

#### Scenario: Commit convencional aceito

- **WHEN** o commit usa `feat(ui): adiciona aba` e não possui trailers inválidos
- **THEN** a validação passa

#### Scenario: Ferramenta em Co-authored-by rejeitada

- **WHEN** um commit contém `Co-authored-by: Claude <noreply@anthropic.com>`
- **THEN** a validação falha com orientação para usar `Assisted-by:`

#### Scenario: Ferramenta em Assisted-by aceita

- **WHEN** um commit contém `Assisted-by: opencode`
- **THEN** a validação passa

#### Scenario: Force-push ou rebase

- **WHEN** uma branch de pull request é reescrita e a validação é executada na pull request
- **THEN** o workflow valida a mensagem dos commits da pull request
- **THEN** o commit-lint não falha por faixa de revisão inválida

#### Scenario: Push inicial de branch

- **WHEN** uma pull request é aberta a partir de uma branch nova sem ancestral comum anterior na base
- **THEN** o workflow valida os commits da pull request contra `main`

#### Scenario: PR de release do release-please aceita

- **WHEN** a PR de release tem título no padrão do release-please e corpo com `Assisted-by: release-please`
- **THEN** a validação de título, commits e trailers passa
