# Design

## Context

Ver `proposal.md` para a motivação. O estado atual relevante:

- `.github/workflows/ci.yml` executa `branch-lint` → `branch-complexity` → `branch-test`; `branch-test` usa `make test` (com `--cov-fail-under=85`) em matrix Python 3.12/3.13 e faz checkout raso.
- O job `quality-gate` roda em todas as PRs e os checks `commit-lint`, `quality-gate (3.12)` e `quality-gate (3.13)` são obrigatórios no ruleset.
- A PR de release real (`#19`) tem autor `b3-selic-pre-release[bot]`, tipo `Bot`, mesmo repositório e branch `release-please--branches--main--components--b3-selic-pre`.
- Não existe pytest de links de documentação; `tests/test_links.py` testa o adapter de abrir links/diretórios. Por isso mudanças apenas de documentação podem resultar em nenhuma execução de teste.

## Goals / Non-Goals

**Goals:**
- Reduzir o custo do `branch-test` em pushes de branch com seleção conservadora e fallback fail-safe.
- Evitar quality gate redundante apenas em PR de release do release-please, sem alterar o ruleset nem os nomes dos checks obrigatórios.
- Manter `make test`, o quality gate de PR comum e a cobertura global intactos.

**Non-Goals:**
- Não alterar o ruleset, `scripts/apply_repository_policy.sh` ou a política de checks obrigatórios.
- Não introduzir dependências novas (YAML, pytest plugins) nem mudar `tests/` de layout.
- Não validar o conteúdo do diff do release PR por allowlist de arquivos nesta mudança.

## Decisions

### 1. Seletor testável em `scripts/select_branch_tests.py`

- Função pura `select_tests(changed_files)` retorna um dos modos: `full`, `selected` (lista de arquivos de teste) ou `none`.
- O modo CLI `run` (usado por `make test-ci`) resolve os arquivos alterados via Git, chama a seleção e executa `pytest --tb=short` sem flags de cobertura:
  - Base: `git fetch --no-tags origin main` (o workflow também usa checkout com `fetch-depth: 0`);
  - Diff: `git diff --name-only origin/main...HEAD`;
  - Se `origin/main` não existir, não houver merge-base, o repositório estiver com alterações não commitadas fora de CI ou o comando Git falhar → `full`.
- Alternativa considerada: usar `github.event.before`. Rejeitada porque exige tratar push inicial/force-push e pode deixar de retestar arquivos alterados em commits anteriores da mesma branch; o diff triplo contra `origin/main` é determinístico e cobre o acumulado da branch.

### 2. Regras de seleção conservadoras

Ordem de precedência:

1. Conjunto vazio de arquivos → `none`.
2. Qualquer arquivo em lista de fallback obrigatório → `full`:
   `pyproject.toml`, `Makefile`, `scripts/**`, `.github/**`, `tests/architecture_allowlist.py`, `tests/btd_fixtures.py`, `**/conftest.py`, `tests/__init__.py`, `src/b3_selic_pre/__init__.py`.
3. Qualquer arquivo não reconhecido pelo mapa → `full`.
4. Apenas documentação (`*.md` ou `docs/**`) → `none`.
5. Mudanças em `tests/**` → os próprios arquivos de teste alterados.
6. Mudanças em `src/**` → testes do mapa explícito módulo/feature → arquivos de teste; se o mapa não cobrir o caminho, regra 3 já retorna `full`.
7. Quando houver mudanças em `src/**` ou `tests/**`, adicionar sempre `tests/test_architecture.py` e `tests/test_ui_test_budget.py`.

O mapa explícito fica no script em estrutura de dados legível (padrão de caminho/módulo → lista de arquivos ou globs de teste) e será preenchido a partir dos grupos de testes existentes (por exemplo `m2`, `market`, `tesouro`, `reserves`, `calendar`, `cli`, `charts`, `about`, `settings`, `view_model`, `logging`). Caminho novo sem entrada no mapa cai em `full`.

Alternativa considerada: heurística automática por nome de arquivo (stem/token). Rejeitada como regra principal porque pode gerar falso negativo quando o teste tem nome diferente do módulo; o mapa explícito com fallback `full` é previsível.

### 3. `make test-ci` sem threshold global de cobertura

- Adicionar target `test-ci: $(ACTIVATE)` que chama o seletor via `$(PYTHON)`.
- `make test-ci` não passa `--cov`/`--cov-fail-under=85`: um subconjunto falharia no threshold global de forma artificial.
- `make test` permanece inalterado e continua sendo usado no quality gate de PRs comuns e na matrix 3.13.

### 4. `branch-test` usa `make test-ci`

- Manter nomes, necessidades e matrix: `branch-lint` → `branch-complexity` → `branch-test` em Python 3.12/3.13.
- Alterar apenas o checkout de `branch-test` para `fetch-depth: 0` e o passo de teste para `make test-ci`.
- `branch-lint` e `branch-complexity` continuam usando `make lint` e `make complexity`.

### 5. Exceção no `quality-gate` sem mudar check names

- Manter o job `quality-gate`, sua matrix `3.12`/`3.13`, `needs: commit-lint` e os nomes dos checks.
- Calcular a condição elegível de release PR nos steps (ou em expressão reutilizada), sem job-level `if`:
  ```
  github.event_name == 'pull_request' &&
  github.event.pull_request.user.login == 'b3-selic-pre-release[bot]' &&
  github.event.pull_request.user.type == 'Bot' &&
  github.event.pull_request.head.repo.full_name == github.repository &&
  startsWith(github.event.pull_request.head.ref, 'release-please--')
  ```
- Com `if: ${{ !(<condição>) }}` nos steps de cache/instalação/execução/upload e um step leve de confirmação de skip, os jobs `quality-gate (3.12)` e `quality-gate (3.13)` continuam sendo reportados e concluem verdes; `commit-lint` continua executando a validação real.
- Alternativas rejeitadas:
  - Pular o job inteiro: os checks obrigatórios ficariam pendentes e bloqueariam o merge.
  - Remover checks obrigatórios ou criar bypass no ruleset: aumenta a superfície de risco e exige alteração de política fora deste escopo.
  - Usar `pull_request_target`: desnecessário e perigoso para código de PR.

### 6. Testes automatizados

- `tests/test_select_branch_tests.py`: cobre função pura (mapeado, guarda, sem mapeamento, compartilhados, docs-only, docs+código, base inválida/árvore suja) e o comando de execução sem flags de cobertura.
- `tests/test_ci_workflow.py`: teste leve baseado em leitura do texto do workflow (sem PyYAML) verificando que `branch-test` chama `make test-ci`, que os nomes/matrix de `quality-gate` permanecem e que a condição de release PR contém todas as cláusulas e é aplicada apenas aos steps pesados.

## Risks / Trade-offs

- [Mapa de testes defasado gera falso negativo] → qualquer caminho desconhecido cai em `full`; testes de guarda sempre rodam em mudanças de código; mapa explícito é pequeno e fácil de revisar.
- [Mudança de documentação não executa testes] → `branch-lint`/`branch-complexity` continuam; não há testes de documentação no repositório; se surgirem, devem entrar no mapa/fallback.
- [Seletor depende do diff acumulado da branch contra `origin/main`] → force-push/rebase continuam comparando com a base atual; base ausente cai em `full`.
- [Confiança na identidade do App de release] → condição restringe login, tipo, mesmo repositório e prefixo da branch; credenciais do App já são restritas ao environment `release-automation`.
- [Jobs `quality-gate` verdes sem executar gate em release PR] → intencional para PRs geradas pelo App; `commit-lint` permanece obrigatório e falhas nele bloqueiam o gate.

## Migration Plan

1. Implementar script, target e testes; rodar `make lint`, `make complexity` e os testes novos.
2. Atualizar `ci.yml` e validar em push de branch (logs mostram seleção/fallback) e em PR comum (quality gate completo).
3. Após merge, validar na próxima PR de release que apenas `commit-lint` executou verificação real e que os três checks obrigatórios ficaram verdes.
4. Rollback: reverter os arquivos da change restaura `make test` no `branch-test` e a execução integral do `quality-gate`; nenhum estado externo/ruleset é alterado.
