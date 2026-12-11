## Purpose

Definir o workflow de CI do projeto como um quality gate reutilizável, executado nos pushes das branches de desenvolvimento e em pull requests para `main`, com exclusão das branches de automação de release, e com validação de commits convencionais, lint, testes, complexidade, duplicação, cobertura, segurança e mutation check antes de releases.

## Requirements

### Requirement: CI executa em pushes de branches de desenvolvimento

O workflow `ci.yml` SHALL ser disparado em todo push de branch, exceto `chore/release` e `release/v*`, e em toda pull request direcionada a `main`.

#### Scenario: Push em branch de desenvolvimento

- **WHEN** um commit é enviado para uma branch que não seja `chore/release` ou `release/v*`
- **THEN** o workflow de CI é iniciado

#### Scenario: Push em branch de automação de release

- **WHEN** um commit é enviado para `chore/release` ou `release/v*`
- **THEN** o workflow de CI não é iniciado

#### Scenario: Pull request para main

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** o workflow de CI é iniciado

### Requirement: CI workflow reutilizável via workflow_call

O workflow `ci.yml` SHALL expor o trigger `workflow_call` para ser invocado como gate de qualidade pelo workflow de release.

- A entrada `ref` SHALL permitir validar um commit específico.
- A entrada `run_quality_gate` SHALL selecionar o quality gate completo no lugar dos checks de push.

#### Scenario: workflow_call exposto

- **WHEN** outro workflow define um job que referencia `uses: ./.github/workflows/ci.yml` com `run_quality_gate: true`
- **THEN** o `ci.yml` executa `commit-lint` e `quality-gate` no commit informado
- **THEN** o resultado (sucesso ou falha) é propagado ao workflow chamador

### Requirement: Validação de Conventional Commits e trailers

O workflow SHALL validar o título e o corpo da pull request, os commits da pull request e os commits enviados diretamente às branches.

- O título da PR e o assunto dos commits SHALL seguir Conventional Commits.
- `Co-authored-by:` SHALL ser aceito somente para coautores humanos no formato `Nome <email>`.
- Ferramentas e agentes de IA SHALL ser creditados com `Assisted-by:`, nunca com `Co-authored-by:`.
- Commits de merge SHALL ser ignorados pela validação.
- Quando o SHA anterior do push (`before`) não existe mais no repositório, como em force-push ou rebase, a validação SHALL recair sobre o commit de destino (`after`) em vez de falhar por faixa de revisão inválida.
- Quando o SHA anterior é a referência nula (todos os zeros) em um push inicial de branch, a validação SHALL recair sobre o commit de destino (`after`).
- O commit de destino (`after`) SHALL ser validado nesses casos, sem pular a validação da nova ponta.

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

- **WHEN** um push reescreve a história e o SHA anterior (`before`) não existe mais no repositório
- **THEN** o workflow valida a mensagem do commit de destino (`after`)
- **THEN** o commit-lint não falha por faixa de revisão inválida

#### Scenario: Push inicial de branch

- **WHEN** o SHA anterior é a referência nula (todos os zeros)
- **THEN** o workflow valida a mensagem do commit de destino (`after`)

### Requirement: Jobs do CI por tipo de evento

O workflow `ci.yml` SHALL executar conjuntos distintos de jobs conforme o evento:

- Push em branch: `commit-lint` → `lint` → `test`.
- Pull request para `main`: `commit-lint` → `quality-gate`.
- `workflow_call` com `run_quality_gate: true`: `commit-lint` → `quality-gate`.
- Push em `chore/release` ou `release/v*`: o workflow não é iniciado; a PR de `chore/release` é validada pelo evento de pull request, e `release/v*` é criada a partir de um commit já validado em `main`.

O job `test` SHALL depender de `lint`, e `quality-gate` SHALL depender de `commit-lint`.

#### Scenario: push em branch de desenvolvimento

- **WHEN** um commit é enviado para uma branch de desenvolvimento
- **THEN** executam apenas `commit-lint`, `lint` e `test`
- **THEN** `quality-gate` não é executado

#### Scenario: push nas branches de automação de release

- **WHEN** a automação envia um commit para `chore/release` ou `release/v*`
- **THEN** o workflow de CI não é iniciado
- **THEN** a PR de `chore/release` é validada apenas pelo evento de pull request
- **THEN** não há falha por checkout de uma branch já removida após o merge automático

#### Scenario: pull request

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** executam apenas `commit-lint` e `quality-gate`
- **THEN** `lint` e `test` não são executados como jobs separados, pois já fazem parte de `make quality-gate`

#### Scenario: chamada pelo release

- **WHEN** o workflow de release chama `ci.yml` com `run_quality_gate: true` e um `ref`
- **THEN** executam apenas `commit-lint` e `quality-gate` no commit informado
- **THEN** `lint` e `test` não são executados como jobs separados

#### Scenario: falha no commit-lint

- **WHEN** o job `commit-lint` falha
- **THEN** `quality-gate` não é executado e a pull request não pode ser integrada

#### Scenario: quality-gate no pull request

- **WHEN** o job `commit-lint` conclui com sucesso em uma pull request
- **THEN** o job `quality-gate` executa `make install-quality-tools` e `make quality-gate` em matrix Python 3.12 e 3.13
- **THEN** o job faz cache de `.venv` com key composta por SO + versão Python + hash de `pyproject.toml`
- **THEN** os artefatos `coverage.xml` e `mutation_report.html` são enviados como artifacts do workflow

### Requirement: Quality gate abrange todas as verificações

O target `make quality-gate` SHALL executar sequencialmente: lint, complexidade (radon + xenon + lizard + complexity_metrics.py), duplicação (jscpd), testes com cobertura (pytest-cov >= 85%), segurança (semgrep ERROR blocking, WARNING reportado) e mutation check (score >= 80%).

#### Scenario: quality-gate passa

- **WHEN** todas as verificações individuais passam
- **THEN** `make quality-gate` retorna exit code 0

#### Scenario: quality-gate falha

- **WHEN** qualquer verificação bloqueante falha (lint, complexidade < 30 MI, duplicação > 10%, cobertura < 85%, semgrep ERROR > 0, mutation score < 80%)
- **THEN** `make quality-gate` retorna exit code != 0

### Requirement: Mutation check sem execução de mutmut

O job `quality-gate` SHALL executar apenas `make mutation-check` (que lê `mutants/mutmut-cicd-stats.json` pré-existente), nunca `make mutation-run` (que executaria `mutmut run` e geraria os stats).

#### Scenario: mutation-check no CI

- **WHEN** o job `quality-gate` executa `make quality-gate`
- **THEN** o target `mutation-check` lê `mutants/mutmut-cicd-stats.json`
- **THEN** se o arquivo não existe ou o score é < 80%, o gate falha

#### Scenario: mutation-run é manual

- **WHEN** um desenvolvedor deseja gerar stats de mutação
- **THEN** ele executa `make mutation-run` localmente (nunca no CI)
- **THEN** o resultado é commitado como `mutants/mutmut-cicd-stats.json`
