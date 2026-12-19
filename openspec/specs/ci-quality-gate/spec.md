## Purpose

Definir o workflow de CI do projeto como um quality gate reutilizável, executado nos pushes das branches de desenvolvimento e em pull requests para `main`, com exclusão das branches de automação de release, e com validação de commits convencionais, lint, testes, complexidade, duplicação, cobertura, segurança e mutation check antes de releases.

## Requirements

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

### Requirement: CI executa em pull requests para main e em pushes de branches

O workflow `ci.yml` SHALL ser disparado em toda pull request aberta, reaberta, sincronizada ou atualizada contra `main` e em todo push para branches diferentes de `main` e `release-please--*`. O workflow SHALL ignorar tags, deleções de branch e pushes em `main` ou em branches `release-please--*`.

#### Scenario: Pull request para main

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** o workflow de CI é iniciado
- **THEN** `commit-lint` e `quality-gate` são executados

#### Scenario: Push em branch de desenvolvimento

- **WHEN** um commit é enviado para uma branch diferente de `main` e de `release-please--*`
- **THEN** o workflow de CI é iniciado
- **THEN** os checks leves de branch são executados

#### Scenario: Push em main

- **WHEN** um commit é enviado diretamente para `main`
- **THEN** o workflow de CI não é iniciado

#### Scenario: Push na branch do release-please

- **WHEN** o release-please envia um commit para uma branch `release-please--*`
- **THEN** o workflow de CI não é iniciado por evento de push

#### Scenario: Tags e deleções ignoradas

- **WHEN** uma tag é enviada ou uma branch é deletada
- **THEN** o workflow de CI não é iniciado

### Requirement: Jobs do CI em pull requests

O workflow `ci.yml` SHALL executar no evento `pull_request` para `main` os jobs `commit-lint` → `quality-gate`; o job `quality-gate` SHALL depender de `commit-lint`, usar matrix Python 3.12 e 3.13, cache de `.venv`, executar `make quality-gate` no 3.12 e apenas `make test` no 3.13, e enviar `coverage.xml` e `mutation_report.html`, ressalvada a exceção de PR de release definida em requisito próprio.

#### Scenario: pull request

- **WHEN** uma pull request é aberta ou atualizada contra `main`
- **THEN** executam apenas `commit-lint` e `quality-gate`
- **THEN** `lint` e `test` não são executados como jobs separados, pois já fazem parte de `make quality-gate`

#### Scenario: falha no commit-lint

- **WHEN** o job `commit-lint` falha
- **THEN** `quality-gate` não é executado e a pull request não pode ser integrada

#### Scenario: quality-gate no pull request

- **WHEN** o job `commit-lint` conclui com sucesso em uma pull request comum
- **THEN** o job `quality-gate` instala as ferramentas de qualidade e faz cache de `.venv` com key composta por SO + versão Python + hash de `pyproject.toml`
- **THEN** o job executa `make quality-gate` em Python 3.12 e `make test` em Python 3.13
- **THEN** os artefatos `coverage.xml` e `mutation_report.html` são enviados como artifacts do workflow

#### Scenario: Sem checks estáticos duplicados entre versões

- **WHEN** os jobs da matrix Python 3.12 e 3.13 executam no pull request
- **THEN** lint, complexity, duplication e security rodam apenas no job 3.12 via `make quality-gate`
- **THEN** o job 3.13 executa apenas `make test`

#### Scenario: sem workflow_call

- **WHEN** o workflow `ci.yml` é inspecionado
- **THEN** ele não expõe o trigger `workflow_call` nem exclusões de branches de automação de release

### Requirement: Checks leves em pushes de branches

Em pushes de branches elegiveis, o workflow `ci.yml` SHALL executar `branch-lint` → `branch-complexity` → `branch-test`, usando `make lint`, `make complexity` e `make test-ci`. `branch-lint` e `branch-complexity` SHALL rodar em Python 3.12; `branch-test` SHALL rodar em matrix Python 3.12 e 3.13, sendo os unicos jobs paralelos. O workflow SHALL NOT executar `commit-lint`, `quality-gate`, duplication, security ou mutation-check em eventos de push.

#### Scenario: Lint e complexity em sequencia

- **WHEN** um commit é enviado para uma branch elegível
- **THEN** o job `branch-lint` executa `make lint` em Python 3.12
- **THEN** o job `branch-complexity` executa `make complexity` em Python 3.12 somente após `branch-lint` concluir com sucesso

#### Scenario: Testes em 3.12 e 3.13 após complexity

- **WHEN** o job `branch-complexity` conclui com sucesso
- **THEN** o job `branch-test` executa `make test-ci` em matrix Python 3.12 e 3.13 em paralelo entre as versões

#### Scenario: Falha no lint interrompe o fluxo

- **WHEN** o job `branch-lint` falha
- **THEN** `branch-complexity` e `branch-test` não são executados

#### Scenario: Sem gate completo no push

- **WHEN** o workflow é iniciado por evento de push em branch elegível
- **THEN** `commit-lint`, `quality-gate`, duplication, security e mutation-check não são executados

#### Scenario: Eventos de pull request não executam checks de push

- **WHEN** o workflow é iniciado por evento de pull request
- **THEN** `branch-lint`, `branch-complexity` e `branch-test` não são executados

### Requirement: Seleção de testes por arquivos alterados no push

O target `make test-ci` SHALL executar apenas os testes relacionados aos arquivos alterados na branch em relação a `origin/main`, sem aplicar o threshold global de cobertura usado por `make test`. Quando a base Git não puder ser determinada ou existir qualquer arquivo sem mapeamento seguro, o target SHALL executar a suíte completa como fallback fail-safe.

#### Scenario: Alteração mapeada em src executa testes relacionados

- **WHEN** um push de branch altera um módulo de `src/` com mapeamento explícito para testes
- **THEN** `make test-ci` executa os testes mapeados para esse módulo
- **THEN** os testes de guarda `tests/test_architecture.py` e `tests/test_ui_test_budget.py` também são executados

#### Scenario: Arquivo sem mapeamento executa a suíte completa

- **WHEN** um push de branch altera um arquivo cujo mapeamento de testes não existe ou não é seguro
- **THEN** `make test-ci` executa a suíte completa de testes

#### Scenario: Arquivos compartilhados executam a suíte completa

- **WHEN** um push altera `pyproject.toml`, `Makefile`, `scripts/**`, `.github/**`, `tests/architecture_allowlist.py`, `tests/btd_fixtures.py` ou `conftest.py`
- **THEN** `make test-ci` executa a suíte completa de testes

#### Scenario: Base Git indisponível executa a suíte completa

- **WHEN** a branch não possui ancestral comum determinável com `origin/main`, como em push inicial sem base válida
- **THEN** `make test-ci` executa a suíte completa de testes

#### Scenario: test-ci não aplica cobertura global

- **WHEN** `make test-ci` executa um subconjunto de testes
- **THEN** o threshold global de cobertura de 85% não é aplicado
- **THEN** a verificação de cobertura continua sendo exigida no quality gate de pull request

### Requirement: Mudanças apenas de documentação não executam testes no push

Em pushes cujos arquivos alterados sejam apenas documentação (`*.md` e `docs/**`), o `make test-ci` SHALL não executar testes e SHALL concluir com sucesso, mantendo `branch-lint` e `branch-complexity` inalterados.

#### Scenario: Push apenas de documentação

- **WHEN** um push de branch altera apenas arquivos de documentação
- **THEN** `make test-ci` não executa pytest e conclui com sucesso
- **THEN** `branch-lint` e `branch-complexity` continuam executando normalmente

#### Scenario: Documentação misturada com código

- **WHEN** um push altera documentação e também arquivos de código ou testes
- **THEN** `make test-ci` aplica a seleção de testes aos arquivos de código e testes alterados

### Requirement: Exceção de quality gate em PR de release do release-please

A PR de release do release-please SHALL executar apenas `commit-lint` como verificação real; o job `quality-gate` SHALL permanecer criado com a matrix `3.12`/`3.13`, pular etapas pesadas e concluir com sucesso para que os checks obrigatórios sejam reportados. A exceção SHALL valer somente para PR aberta pelo bot `b3-selic-pre-release[bot]`, tipo `Bot`, do próprio repositório, com branch `release-please--*`.

#### Scenario: PR de release elegível pula etapas pesadas

- **WHEN** uma PR de release nas condições elegíveis é aberta ou atualizada contra `main`
- **THEN** `commit-lint` executa a validação de título, corpo e commits
- **THEN** o job `quality-gate` existe nas matrixes Python 3.12 e 3.13 e pula instalação, execução de gate/testes e upload de artefatos
- **THEN** os jobs `quality-gate (3.12)` e `quality-gate (3.13)` concluem com sucesso

#### Scenario: PR comum não usa a exceção

- **WHEN** uma PR comum de humano é aberta ou atualizada contra `main`
- **THEN** a exceção não se aplica
- **THEN** o job `quality-gate` executa `make quality-gate` em Python 3.12 e `make test` em Python 3.13 normalmente

#### Scenario: Fork ou identidade diferente não usa a exceção

- **WHEN** uma PR vem de fork, de outro bot ou de branch fora do prefixo `release-please--`
- **THEN** a exceção não se aplica
- **THEN** o quality gate completo é executado

#### Scenario: Falha no commit-lint bloqueia PR de release

- **WHEN** o `commit-lint` falha em uma PR de release elegível
- **THEN** o job `quality-gate` não é executado e a PR não pode ser integrada
