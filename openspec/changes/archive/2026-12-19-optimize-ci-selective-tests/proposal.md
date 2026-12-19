# Proposal

## Why

O CI de push em branches executa a suíte completa de testes em Python 3.12 e 3.13 a cada commit, mesmo quando a alteração é localizada, gerando custo e tempo desnecessários. Além disso, a PR automática de release do release-please repete o quality gate completo já validado na PR de origem, atrasando o merge manual sem agregar verificação de código nova.

## What Changes

- Adicionar o target `make test-ci` e o seletor `scripts/select_branch_tests.py` para executar, em pushes de branches, apenas os testes relacionados aos arquivos alterados, com fallback fail-safe para a suíte completa e execução sem o threshold global de cobertura.
- Alterar somente o job `branch-test` do `ci.yml` para executar `make test-ci`; manter `branch-lint`, `branch-complexity` e o fluxo de PRs comuns inalterados.
- Na PR de release do release-please, pular as etapas pesadas do job `quality-gate`, mantendo o job e a matrix `3.12`/`3.13` ativos para que os checks obrigatórios continuem reportando sucesso; apenas `commit-lint` executa verificação real.
- Restringir a dispensa do quality gate a PRs abertas pelo GitHub App de release (`b3-selic-pre-release[bot]`, tipo `Bot`), no próprio repositório, com branch `release-please--*`.
- Atualizar a especificação `ci-quality-gate` para refletir a seleção de testes no push e a exceção do release PR.

## Capabilities

### New Capabilities

### Modified Capabilities

- `ci-quality-gate`: o job `branch-test` passa a executar `make test-ci` com seleção de testes e fallback para suíte completa; o job `quality-gate` continua reportando sucesso em PRs de release do release-please, mas pula as verificações pesadas.

## Impact

- `.github/workflows/ci.yml`
- `Makefile`
- Novo `scripts/select_branch_tests.py`
- Novo `tests/test_select_branch_tests.py`
- `openspec/specs/ci-quality-gate/spec.md` (via delta)
- Sem alteração de API pública, dependências externas ou ruleset obrigatório.
