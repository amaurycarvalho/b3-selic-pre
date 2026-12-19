# Tasks

## 1. Seletor de testes

- [x] 1.1 Criar `scripts/select_branch_tests.py` com função pura de seleção (`full`/`selected`/`none`), mapa explícito módulo/feature → testes, lista de fallback obrigatório, regra docs-only e resolução da base via `origin/main...HEAD`; verificar com execução local que caminhos desconhecidos e base inválida retornam `full`
- [x] 1.2 Adicionar `tests/test_select_branch_tests.py` cobrindo mapeado com testes de guarda, não mapeado, compartilhados/config, docs-only, docs+código, base ausente/árvore suja e execução sem flags de cobertura; verificar com `python -m pytest tests/test_select_branch_tests.py`
- [x] 1.3 Adicionar o target `make test-ci` no `Makefile` chamando o seletor com `$(PYTHON)` e sem threshold global de cobertura; verificar com `make -n test-ci` e execução local do target

## 2. Workflow de CI

- [x] 2.1 Alterar somente o job `branch-test` em `.github/workflows/ci.yml` para checkout com `fetch-depth: 0` e execução de `make test-ci`, mantendo `branch-lint`, `branch-complexity` e a matrix Python 3.12/3.13; verificar com teste de regressão do workflow
- [x] 2.2 Adicionar a condição de release PR elegível (`b3-selic-pre-release[bot]`, tipo `Bot`, mesmo repositório e branch `release-please--*`) nos steps pesados do job `quality-gate`, mantendo o job, a matrix e os nomes dos checks obrigatórios, com step leve de confirmação de skip; verificar que PRs comuns/fork continuam executando o gate
- [x] 2.3 Adicionar `tests/test_ci_workflow.py` verificando no texto do workflow que `branch-test` usa `make test-ci`, que os checks `quality-gate (3.12)`/`quality-gate (3.13)` permanecem e que a condição de release PR contém todas as cláusulas e não se aplica ao job inteiro; verificar com `python -m pytest tests/test_ci_workflow.py`

## 3. Validação e integração

- [x] 3.1 Executar `make lint`, `make complexity`, `make test` e `openspec validate optimize-ci-selective-tests --strict` e corrigir qualquer falha
- [x] 3.2 Validar comportamento em push de branch: um commit apenas de docs deve pular testes e um commit com caminho desconhecido/compartilhado deve executar a suíte completa nos logs do `branch-test`
- [x] 3.3 Validar em PR comum que `commit-lint` e `quality-gate` executam normalmente; após o merge, confirmar na próxima PR de release que `quality-gate` apenas reporta sucesso sem executar os steps pesados
